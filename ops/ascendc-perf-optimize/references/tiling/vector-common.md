# Vector 类通用 Tiling 建模

> 适用于 UB 内完成计算的 Vector 类算子，包括 Elementwise、Broadcast、Reduction 的非 Cube 分支，以及部分 Conversion 算子。
>
> 核心目标：在 GM -> UB -> Vector -> GM 的流水中，选择多核切分、UB tile、repeat/block、DoubleBuffer 和 tail 策略，使搬运粒度连续、UB 不溢出、Vector 指令利用率稳定。

---

## 1. 输入参数

| 字段 | 含义 |
|------|------|
| `shape` | 输出 shape，所有多核切分以输出元素空间为准 |
| `input_shapes` | 输入 shape，用于判断 broadcast、concat/split 等映射关系 |
| `dtype_in/dtype_out` | 输入/输出 dtype，决定元素字节数和 Cast 临时 buffer |
| `op_type` | elementwise / broadcast / reduction / conversion |
| `need_temp` | 是否需要临时 buffer，如 cast、exp、sum、workspace |
| `ub_size` | 可用 UB 容量，需扣除 TPipe/Queue/对齐保留空间 |
| `core_num` | 可用 AIV 核数 |
| `align_bytes` | GM 搬运对齐粒度，常用 32B |
| `repeat_elems` | 单条 Vector repeat 可处理元素数，按 dtype 和 API 能力确定 |

---

## 2. 建模流程

```
Step 1 — 输出元素线性化
  total_elems = Prod(output_shape)

Step 2 — 多核切分
  used_core = min(core_num, CeilDiv(total_elems, min_core_elems))
  core_elems = CeilDiv(total_elems, used_core)
  每核处理 [core_start, core_end)，末核处理 tail

Step 3 — UB buffer 预算
  bytes_per_tile = Sum(buffer_i_elems * sizeof(dtype_i)) + temp_bytes
  若开启 DoubleBuffer，bytes_per_tile * 2 <= usable_ub

Step 4 — 选择 tile_elems
  tile_elems <= floor(usable_ub / buffer_bytes_per_elem)
  tile_elems 按 align_elems / repeat_elems 向下对齐
  若对齐后为 0，回退到最小可执行 tile

Step 5 — repeat/block 生成
  repeat = floor(tile_elems / repeat_elems)
  tail_elems = tile_elems % repeat_elems
  主体走 Vector repeat，tail 走 mask 或 DataCopyPad

Step 6 — 分支覆盖
  记录 dtype、对齐、small case、tail、broadcast/reduction 轴等分支
```

---

## 3. 多核切分规则

### 3.1 连续输出空间优先

Vector 类算子优先沿输出 tensor 的线性连续空间切分：

```
core_start = core_idx * core_elems
core_end   = min(total_elems, core_start + core_elems)
```

适用场景：
- Elementwise
- 同 shape Broadcast
- Cast / Unary Conversion
- Reduction 后处理阶段

优点是 GM 搬运连续，DataCopy 粒度大，tail 只集中在末核或每核末 tile。

### 3.2 按外轴切分

当算子有结构化轴语义时，优先沿非内轴切分：

| 算子类型 | 优先切分轴 | 原因 |
|----------|------------|------|
| Reduction | 非归约轴 `outer` | 避免跨核归约同步 |
| Softmax/LayerNorm | 行维 `outer` | 每核独立处理若干行 |
| Broadcast | 最大连续输出轴 | 保持大输入连续读取 |
| Transpose | 输出连续块或矩阵 tile | 减少 stride 读写 |
| Concat/Split | 输出段或输入段 | 避免跨段复杂映射 |

---

## 4. UB 预算模型

### 4.1 通用公式

```
usable_ub = ub_size - reserved_ub
buffer_bytes_per_elem = Sum(input_slots_i * sizeof(dtype_i))
                      + Sum(output_slots_j * sizeof(dtype_j))
                      + Sum(temp_slots_k * sizeof(dtype_k))

tile_elems_raw = floor(usable_ub / buffer_bytes_per_elem)
if double_buffer:
  tile_elems_raw = floor(tile_elems_raw / 2)
```

`reserved_ub` 用于 TPipe、Queue、对齐、mask、标量临时数据等保留空间。若具体工程没有精确值，建模时需保守扣除 8KB 到 16KB。

### 4.2 常见 buffer 槽位

| 范式 | 输入槽 | 输出槽 | 临时槽 |
|------|--------|--------|--------|
| Unary Elementwise | 1 | 1 | 0 到 2 |
| Binary Elementwise | 2 | 1 | 0 到 2 |
| Broadcast Binary | 1 个大输入 + 1 个广播输入 | 1 | 0 到 2 |
| Cast | 1 | 1 | 0 或 1 |
| Reduction | 1 | 1 | partial sum / max / mask |
| Transpose | 1 | 1 | tile reorder buffer |
| Packed mask | 1 | bit-packed 输出 | mask temp / random temp |
| RegBase | 与标准 Vector 相同 | 与标准 Vector 相同 | VF staging / reduce temp |

### 4.3 Packed 输出与 bit mask

当输出不是按元素等宽写回，而是 bit-packed 或 byte-packed 时，UB 预算不能只用 `tile_elems * sizeof(dtype_out)`：

```
packed_output_bytes = CeilDiv(tile_elems * bits_per_output, 8)
bytes_per_tile = input_bytes + packed_output_bytes + temp_bytes
```

典型场景：
- Dropout mask：输入按 dtype 搬入，mask 按 `tile_elems / 8` 字节写回。
- SignBitsPack / population mask：多个 bool 或 sign bit 压成 uint8/uint32。
- Compare + mask：中间 compare 结果可能是 element-wise bool，但最终输出是 packed mask。

切分规则：
- `tile_elems` 优先对齐到 `lcm(align_elems, repeat_elems, pack_group_elems)`。
- `pack_group_elems = 8 / bits_per_output`，如 1bit mask 时为 8。
- 若开启 DoubleBuffer，input、packed output、temp 均按双缓冲预算；只读常驻参数不乘 DoubleBuffer。

输出字段建议：

```yaml
packed:
  enabled: true
  bits_per_output: 1
  pack_group_elems: 8
  output_bytes_formula: "CeilDiv(tile_elems, 8)"
```

### 4.4 RegBase 约束

RegBase 算子仍适用本 Vector UB tiling 建模：多核切分、UB tile、buffer 预算、tail 和 workspace 仍由 tiling 决定。RegBase 只是在 UB 到 VF/寄存器计算链路上增加一层，不改变上层 UB 切分模型。

建模时需额外记录以下约束：

| 约束 | 对 tiling 的影响 |
|------|------------------|
| VF 对齐粒度 | `tile_elems/baseN` 需按 VF block 或 vecLength 对齐 |
| VF staging buffer | UB 预算增加 staging/temp 槽位 |
| RegBase reduce temp | 行归约需额外 partial/powerSplit/binAdd buffer |
| full load / recompute | 影响是否保留整行输入、是否二次 GM 读取 |
| split reduce | 影响 `baseN/chunk_elems/workspace` |

RegBase 文档边界：
- 覆盖：多核、UB、baseM/baseN、workspace、full-load/recompute/split-reduce 的 tiling 决策。
- 不覆盖：VF 指令排布、寄存器内数据流、RVECEX/RVECLD/RVECST 指令级调度。

### 4.5 对齐与最小粒度

```
align_elems = align_bytes / sizeof(dtype)
tile_elems = FloorAlign(tile_elems_raw, lcm(align_elems, repeat_elems))
```

若 `tile_elems == 0`，使用 `min(repeat_elems, tile_elems_raw)` 并走 mask tail 分支。小 shape 场景可关闭 DoubleBuffer，优先减少 UB 占用和流水启动开销。

---

## 5. DoubleBuffer 决策

开启条件：

```
tile_elems_db >= repeat_elems
且 core_elems >= 2 * tile_elems_db
且 MTE2/MTE3 可与 Vector 计算形成 overlap
```

关闭条件：
- 小 case，单核只有 1 到 2 个 tile
- UB 紧张，开启后 tile 太小导致 repeat 数下降明显
- Vector bound 很深，搬运不是瓶颈，DoubleBuffer 收益低

输出字段建议：

```yaml
pipeline:
  double_buffer: true
  buffer_num: 2
  reason: "MTE2 and Vector overlap; per-core tiles >= 2"
```

---

## 6. Tail 策略

| Tail 类型 | 处理策略 |
|-----------|----------|
| GM 搬入不对齐 | DataCopyPad 或向下对齐主体 + mask tail |
| Vector repeat tail | 使用 mask 处理剩余元素 |
| 每核任务 tail | 末 tile 单独记录 `last_tile_elems` |
| Broadcast 轴 tail | 将 index 映射限制在输出有效区间 |
| Reduction 轴 tail | 使用 neutral value padding，如 sum=0、max=-inf |

---

## 7. 输出格式

```yaml
tiling_data:
  multicore:
    split_dim: "linear_output"
    total_elems: 1048576
    used_core: 40
    core_elems: 26215
    tail_core_elems: 26201
  ub_split:
    tile_elems: 8192
    align_elems: 16
    repeat_elems: 128
    repeat: 64
    tail_mode: "mask"
  buffers:
    - name: in0_ub
      role: input
      size_formula: "tile_elems * sizeof(dtype_in)"
    - name: out_ub
      role: output
      size_formula: "tile_elems * sizeof(dtype_out)"
  pipeline:
    double_buffer: true
    buffer_num: 2
  branches:
    - dim: dtype
      conditions: ["fp16", "bf16", "fp32", "int32"]
    - dim: alignment
      conditions: ["aligned", "unaligned"]
    - dim: shape_size
      conditions: ["small", "normal"]
    - dim: tail
      conditions: ["no_tail", "tile_tail", "core_tail"]
```

---

## 8. 回修 Tiling 的性能信号

| Profiling / 仿真信号 | Tiling 回修方向 |
|----------------------|-----------------|
| MTE2 利用率高，Vector 等数据 | 增大 tile、开启 DoubleBuffer、合并小搬运 |
| Vector 占比高，MTE 空闲 | 增大融合窗口，减少 Cast，适当增大 tile 降低循环开销 |
| Scalar 占比高 | 增大 tile，减少循环轴和分支，合并 tail 分支 |
| 各单元利用率低 | 检查 DoubleBuffer、Preload、tile 过小和同步气泡 |
| L2 命中低 | 调整多核连续切分，使相邻核访问相邻地址 |

---

## 9. 适用边界

| 实现范式 | 本模型适用性 | 说明 |
|----------|--------------|------|
| 标准 Vector API | 直接适用 | 默认场景 |
| RegBase | 适用 | 只需增加 VF 对齐、staging、RegBase reduce temp 等 UB 约束 |
| NDDMA / 多维 DataCopy | 部分适用 | 多核与 UB 预算适用，tile 需扩展为多维搬运参数 |
| SIMT | 部分适用 | 多核与 UB 预算适用，线程映射和 SIMT local memory 需单独建模 |
| Cube / MatMul | 不适用 | 路由到 MatMul/Convolution/Fusion 建模 |

当实现包含 NDDMA 或 SIMT 时，不能只输出一维 `tile_elems`。Tiling data 需额外包含多维 shape、stride、segment、thread/task 映射等字段。

---

## 10. Random / Mask 类算子

Random 类算子仍按 Vector UB tiling 建模，但需要把随机数状态、mask 压缩、系统 workspace 纳入 tiling。

适用算子：
- Dropout / DropOutDoMask / DropOutGenMask
- StatelessBernoulli / StatelessRandomUniform / RandomNormal
- RandomChoiceWithMask / Randperm 等含随机状态或 mask 输出的算子

### 10.1 UB 预算

Dropout mask 这类典型预算：

```
input_bytes = tile_elems * sizeof(dtype)
output_bytes = tile_elems * sizeof(dtype)
mask_bytes = CeilDiv(tile_elems, 8)
random_temp_bytes = random_slots * tile_elems * sizeof(random_dtype)
tile_bytes = input_bytes + output_bytes + mask_bytes + random_temp_bytes
if double_buffer:
  tile_bytes *= 2
```

若 mask dtype 是 `uint1/uint8`，tiling 需记录最终输出是 bit-packed 还是 byte mask：

```yaml
random:
  mask_dtype: "uint1"
  bits_per_mask: 1
  pack_group_elems: 8
```

### 10.2 多核切分

```
norm_block_data = CeilAlign(CeilDiv(total_elems, total_core_num), align_elems)
norm_block_data = max(norm_block_data, min_core_elems)
used_core = CeilDiv(total_elems, norm_block_data)
tail_block_data = total_elems - (used_core - 1) * norm_block_data
```

Random/SIMT 类小粒度场景需要 `min_core_elems`，避免为很小 shape 开太多核。Dropout/mask 类常见对齐粒度为 128/256 元素。

### 10.3 Loop 与 Tail

```yaml
random:
  used_core: 40
  norm_block_data: 8192
  tail_block_data: 4096
  ub_factor: 4096
  norm_block_loop: 2
  norm_block_tail: 0
  tail_block_loop: 1
  tail_block_tail: 4096
  workspace_bytes: 16777216
```

需要额外记录：
- seed/offset 是否为输入依赖。
- 是否需要系统 workspace 或随机库 workspace。
- probability/keep_prob 是否 scalar；非 scalar 时按有效输出和 prob tensor 较小者决定实际并行规模。

---

## 11. Quant / Dequant 类算子

Quant 类算子通常是二维 block tiling，不应只按线性 `tile_elems` 建模。核心是把 shape 归一为 row/col/block 三层：

```
row_block_num = CeilDiv(row_size, block_size_row)
col_block_num = CeilDiv(col_size, block_size_col)
```

适用算子：
- DynamicQuant / GroupQuant / AscendQuant
- MXFP / block quant / dual-level quant
- Norm + Quant 融合算子

### 11.1 二维多核切分

枚举 `row_tile_num * col_tile_num <= total_core_num`，选择尾块浪费最小的组合：

```
used_core = min(total_core_num, row_block_num * col_block_num)
for col_cut in factor_candidates(used_core):
  row_cut = used_core / col_cut
  normal_row_block = CeilDiv(row_block_num, row_cut)
  normal_col_block = CeilDiv(col_block_num, col_cut)
  delta = wasted_tail_blocks(normal_row_block, normal_col_block)
choose min(delta, row_cut_preference)
```

输出字段：

```yaml
quant:
  row_block_num: 128
  col_block_num: 64
  row_tile_num: 8
  col_tile_num: 5
  normal_tile_row_block_num: 16
  normal_tile_col_block_num: 13
  tail_tile_row_block_num: 8
  tail_tile_col_block_num: 12
```

### 11.2 UB 预算

Quant 的 UB 槽位由数据、输出、临时、scale/zero-point 共同决定：

```
x_ub = block_size * sizeof(input_dtype) * input_buffer_num
y_ub = quant_output_bytes_per_block * output_buffer_num
temp_ub = temp_slots * block_size * sizeof(temp_dtype)
scale_ub = scale_slots * Align(scale_elems, 32)
smooth_scale_ub = need_smooth_scale ? smooth_slots : 0

ub_factor = floor((ub_size - reserved_ub) /
                  (x_ub + y_ub + temp_ub + scale_ub + smooth_scale_ub))
```

`ub_factor` 表示一次 UB 能处理多少个基本 block，而不是多少个元素。

### 11.3 Copy Method

根据 `normal_tile_row_block_num` 与 `ub_factor` 的关系选择核内循环：

| 条件 | 策略 |
|------|------|
| `normal_tile_row_block_num < ub_factor` | 一次处理多行，`COPY_MULTIPLE_ROW` |
| `normal_tile_row_block_num >= ub_factor` | 单行多轮处理，`COPY_SINGLE_ROW` |

需要记录：
- `normal_tile_row_loop_num`
- `normal_tile_col_loop_num`
- `tail_tile_row_loop_num`
- `tail_tile_col_loop_num`
- `tail_align_num`
- `round_mode`
- `need_smooth_scale`

### 11.4 Tiling Key

Quant 分支常由 dtype、round mode、scale 层级、block size、是否 smooth scale 决定：

```yaml
tiling_key:
  round_mode: "round|floor|rint"
  scale_mode: "per_tensor|per_channel|per_group|dual_level"
  block_size_row: 512
  block_size_col: 1
  need_smooth_scale: false
```
