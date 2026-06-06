# Conversion 数据转换类 — 兜底算法

> 适用于 Cast、Transpose、Concat、Split 等数据转换类 Vector 算子。通用规则见 [../../vector-common.md](../../vector-common.md)，本文补充搬运映射和 stride 场景建模。

---

## 1. 适用算子

Cast、Transpose、Concat、Split、Reshape-like Copy、Layout Convert。

约束：
- Cast/Copy 类优先按连续线性空间处理。
- Transpose/Layout Convert 需要按 2D tile 或更高维 tile 处理。
- Concat/Split 需要按输入段/输出段切分，避免 tile 跨太多段。

---

## 2. 模式分类

| 模式 | 示例 | Tiling 策略 |
|------|------|-------------|
| Cast/Copy | `fp16 -> fp32` | 线性连续切分 |
| Reshape-like | shape 变但物理连续 | 线性连续切分 |
| Transpose 2D | `[M,N] -> [N,M]` | 2D tile，读写至少一侧连续 |
| Concat | 多输入拼接 | 按输出段切分 |
| Split | 单输入拆多输出 | 按输入段切分 |
| Slice/StridedSlice | 带 offset/stride 的子张量 | 连续内轴优先，必要时 NDDMA |
| Gather/Scatter | index 映射读写 | 按 index 段或输出段切分 |
| Pad/Mirror/Roll | 规则化重映射 | 按连续有效区和边界区分支 |
| AsStrided/ViewCopy | 任意 stride view | 识别 contiguous/zero-stride/general stride |

---

## 3. Cast / Copy 建模

沿输出线性空间切分：

```
total_elems = Prod(output_shape)
bytes_per_elem = sizeof(dtype_in) + sizeof(dtype_out) + temp_bytes_per_elem
tile_elems = FloorAlign(usable_ub / bytes_per_elem, lcm(align_elems, repeat_elems))
```

Cast 场景注意：
- fp16/bf16 到 fp32 输出时，输出 buffer 字节数翻倍，tile 需随之缩小。
- 若 cast 后还有融合计算，临时 buffer 应纳入当前 tiling，而不是按纯 Cast 估算。

---

## 4. Transpose 建模

### 4.1 2D 归一化

将 transpose 归一为：

```
src_shape = [outer, M, N, inner]
dst_shape = [outer, N, M, inner]
```

优先处理 `inner == 1` 或 `inner` 很小的常见场景。若 `inner` 较大，应把 `N * inner` 视为连续内轴。

### 4.2 Tile 选择

```
tile_m * tile_n * sizeof(dtype) * input_output_slots <= usable_ub
tile_m, tile_n 按 16/32 元素粒度对齐
```

选择原则：
- GM 读连续优先：`tile_n` 覆盖连续内轴。
- GM 写连续优先：必要时选择小矩阵 tile，在 UB 内重排后连续写。
- 避免过小 tile 导致 Scalar index 开销主导。

### 4.3 Buffer

Transpose 至少需要：
- `input_ub`: 原始 tile。
- `output_ub`: UB 内重排后的 tile。

若 API 支持原地重排或专用 transpose 指令，可减少 temp slot，但 tiling 仍需保守记录。

---

## 5. Concat / Split 建模

### 5.1 Concat

沿 concat axis 将输出划分为多个段：

```
segment_i = [offset_i, offset_i + input_i_axis_len)
```

Tiling 优先让单个 tile 落在一个 segment 内；跨 segment tile 需要拆成多个 DataCopy 任务。

输出字段：

```yaml
segments:
  concat_axis: 1
  offsets: [0, 64, 128]
  prefer_single_segment_tile: true
```

### 5.2 Split

Split 是 Concat 的反向映射。沿输入连续空间切分时，优先让 tile 落在一个输出段内；跨输出段时拆分写回。

---

## 6. Slice / Strided / Gather / Scatter

### 6.1 连续内轴识别

对任意 conversion 先归一为多维映射：

```
dst_coord -> src_coord
src_offset = base_offset + Sum(src_coord[d] * src_stride[d])
dst_offset = Sum(dst_coord[d] * dst_stride[d])
```

优先找最大连续内轴：

```
contiguous_inner = max suffix where src_stride[d] == dst_stride[d] == product(inner dims)
```

若存在足够长的连续内轴，按外轴切核、内轴成块搬运；若不存在，进入 gather/scatter 或 SIMT 分支。

### 6.2 StridedSlice / Slice

| 场景 | 策略 |
|------|------|
| last dim contiguous | 每个 tile 覆盖多行，每行一次或少数几次 DataCopy |
| middle dim slice | 外轴切分 + 内轴连续搬运 |
| negative stride | 输出方向连续优先，输入反向索引；必要时 UB 内 reverse |
| small shape | 合并多行，减少 scalar 循环 |

输出字段建议：

```yaml
strided:
  offsets: [0, 0, 16]
  strides: [1, 2, 1]
  contiguous_inner: 128
  rows_per_tile: 16
  negative_stride: false
```

### 6.3 Gather / Scatter

Gather/Scatter 的 tile 不能只看元素数，还要考虑 index buffer 和去重/冲突：

```
bytes_per_tile = data_bytes + index_bytes + output_bytes + temp_bytes
```

切分策略：
- Gather：按输出连续空间切分，index 随 tile 搬入。
- Scatter：按输入或 index 段切分；若可能写同一位置，需要原子、去重或串行化策略。
- MatrixSetDiag / DynamicStitch：按结构化 segment 切分，避免一个 tile 跨过太多不连续写段。

输出字段建议：

```yaml
indexed:
  mode: "scatter"
  index_dtype: "int32"
  index_elems_per_tile: 4096
  conflict_policy: "deduplicate_or_atomic"
  segment_count_per_tile: 1
```

---

## 7. NDDMA / 多维 DataCopy

NDDMA 适用于非连续但规则的多维搬运。多核和 UB 预算仍沿本模型计算，但 UB split 需输出多维搬运参数，而不是单个 `tile_elems`。

选择 NDDMA 的条件：
- 每个 tile 由多个等长连续 block 组成。
- block 间 stride 规则稳定。
- 用循环 DataCopy 会产生大量 scalar/MTE 指令。
- 硬件和目标 SoC 支持对应多维搬运 API。

### 7.1 一维/二维 DataCopy 参数

规则化二维搬运先尝试用 `DataCopyPad` / `DataCopyExtParams` 表达：

| 参数 | 含义 | 典型公式 |
|------|------|----------|
| `blockCount` | 一次搬运的连续 block 数，通常是 tile 行数 | `tile_m` |
| `blockLen` | 每个 block 连续搬运字节数 | `tile_n * sizeof(dtype)` |
| `srcStride` | 源端相邻 block 之间跳过的字节数 | `(src_row_width - tile_n) * sizeof(dtype)` |
| `dstStride` | 目标端相邻 block 之间跳过的字节数 | UB 连续放置时为 0 |

对 `Slice/StridedSlice`，当最后一维连续时：

```
blockCount = rows_per_tile
blockLen = contiguous_inner * sizeof(dtype)
srcStride = (input_last_dim - contiguous_inner) * sizeof(dtype)
dstStride = 0
tile_bytes = blockCount * blockLen
```

若 `blockLen` 或总搬运量不是 32B 对齐，优先使用 `DataCopyPad`；支持 compact 的平台可用 `PaddingMode::Compact` 减少无效搬运。注意部分实现中 `DataCopyPad` 的 `srcStride` 需要传“相邻 block 的尾到头间隔”，而不是完整行距；tiling 字段应明确单位和语义，避免 kernel 端再猜。

### 7.2 NDDMA 多维参数

当二维 `blockCount/blockLen/srcStride/dstStride` 不足以表达多层规则 stride 时，使用 NDDMA。参考 slice 实现，tiling data 至少包含：

```yaml
nddma:
  enabled: true
  max_dims: 5
  ub_index: 2
  ub_factor: 16
  ub_tail_factor: 5
  ub_tail_tail_factor: 3
  ub_in_loop_steps: 4096
  ub_out_loop_steps: 2048
  nddma_total_num: 8192
  loop_size: [1, 1, 4, 8, 16]
  loop_src_stride: [0, 0, 8192, 1024, 128]
  loop_dst_stride: [0, 0, 4096, 512, 128]
```

字段说明：

| 字段 | 含义 |
|------|------|
| `ub_index` | UB 切分从哪个轴开始，`inputDims - ubIndex` 是本次多维搬运维数 |
| `ub_factor` | UB 主块在切分轴上的长度 |
| `ub_tail_factor` | 主核或普通块的 UB tail |
| `ub_tail_tail_factor` | 尾核上的 UB tail |
| `ub_in_loop_steps` | 同一外循环下相邻 UB chunk 的输入 GM 偏移 |
| `ub_out_loop_steps` | 同一外循环下相邻 UB chunk 的输出 GM 偏移 |
| `nddma_total_num` | 单次 NDDMA 主块搬入元素数，等于各有效 `loop_size` 乘积 |
| `loop_size[i]` | 第 i 维循环次数 |
| `loop_src_stride[i]` | 第 i 维源地址跨度 |
| `loop_dst_stride[i]` | 第 i 维目的地址跨度 |

UB 预算：

```
nddma_total_num = Product(loop_size over active dims)
tile_bytes = nddma_total_num * sizeof(dtype)
input_ub_bytes = Align(tile_bytes, align_bytes)
output_ub_bytes = Align(tile_bytes, align_bytes)
```

DoubleBuffer 时：

```
input_ub_bytes * buffer_num <= usable_ub
```

若 NDDMA 只是搬入后直接搬出，使用 VECIN/VECOUT 绑定队列时可按一份 UB 复用预算；若中间还有计算或重排，需要 input/output/temp 分别计入。

### 7.3 推导流程

```
Step 1 — 归一化 shape/stride
  output_shape[d]
  input_stride[d]
  output_stride[d]
  begin[d], stride[d]

Step 2 — 选择多核切分轴 blkIndex
  优先沿 ubIndex 之外的外轴切分，使每核处理完整规则搬运块。

Step 3 — 选择 UB 切分轴 ubIndex
  从尾轴向前找最大规则连续区域：
    - last dim contiguous → move_align_last_dim
    - last 2/3 dims regular stride → move_align / nddma
    - general irregular → gather 或 SIMT

Step 4 — 生成主块 NDDMA loop
  active_dims = inputDims - ubIndex
  loop_size = output_shape[ubIndex:]
  loop_size[0] = ub_factor
  loop_src_stride / loop_dst_stride 由 inputSteps/outputSteps 推导

Step 5 — 生成 tail loop
  tail 只改 UB 切分轴对应的 loop_size：
    loop_size_tail[split_axis] = ub_tail_factor 或 ub_tail_tail_factor

Step 6 — 计算搬出参数
  若 UB 中输出连续：
    copyOut.blockCount = 1
    copyOut.blockLen = nddma_total_num * sizeof(dtype)
  若 blockLen 对齐且多 loop 可合并：
    合并成单次 copyOut
  否则：
    copyOut.blockCount = loop1Size * loop2Size
    copyOut.blockLen = inner_block_bytes
```

### 7.4 选择 NDDMA / MoveAlign / Gather 的门禁

| 分支 | 条件 | 输出字段 |
|------|------|----------|
| `move_align_last_dim` | 仅最后一维切片，输入/输出都可连续 | `ubFactor`, `ubInLoopSteps` |
| `move_align_2d` | 两维规则搬运，二维参数可表达 | `blockCount/blockLen/srcStride/dstStride` |
| `move_align_loop` | 3 到 5 维规则搬运，LoopMode 可表达 | `loop1/loop2Size`, `loop1/2SrcStride`, `loop1/2DstStride` |
| `nddma` | 多维规则 stride，需要 `MultiCopyParams` | `nddmaLoopSize/SrcStride/DstStride` |
| `gather` | stride 不规则但可用 index/gather | index buffer + gather 参数 |
| `simt` | 每元素映射复杂或分支复杂 | SIMT task/thread 参数 |

NDDMA 不适合：
- 每个元素的源地址无规则，无法写成多维 loop。
- 写回有冲突，需要 scatter atomic 或去重。
- tile 太小，NDDMA 参数配置开销高于普通 DataCopy 循环。

### 7.5 参数合法性与性能检查

Tiling 生成后至少检查：

| 检查项 | 规则 |
|--------|------|
| UB 容量 | `Align(nddma_total_num * sizeof(dtype), 32) * buffer_num <= usable_ub` |
| active dims | `inputDims - ubIndex <= NDDMA_MAX_DIMS`，仓内常见上限为 5 |
| loop size | active 维为 0 时补 1；tail 维不能为 0 |
| stride 单位 | 明确元素单位或字节单位，kernel 端与 tiling 端一致 |
| blockLen | 主搬运尽量 32B/128B/512B 对齐，tail 单独处理 |
| blockCount | 使用 `uint16_t` 字段时不能超过 65535，常见 DataCopyParams 为 `uint16_t` |
| 输出连续性 | 若搬出可连续，优先 `blockCount=1` 合并写回 |
| 非对齐 | tail `blockLen` 变小；A2/A3 上非对齐影响更明显，应优先让主搬运维度对齐 |

性能倾向：
- 在片上空间允许时优先增大 `tile_m/tile_n` 或 `nddma_total_num`，减少搬运指令发射和循环控制。
- 对 GM->UB 的二维搬运，大块如 `tileM=64,tileN=1024` 明显优于 `tileM=1,tileN=64` 这类小块。
- 主搬运维度建议对齐：A2/A3 优先 512B，Ascend 950 系列优先 128B；tail 另走小分支。

Tail 处理：
- block tail：缩短最后一个 `block_len_bytes` 或使用 pad/compact。
- row tail：减少最后一轮 `block_count`。
- loop tail：减少最后一轮 `loop_count`。

---

## 8. SIMT 分支

SIMT 适用于标准 Vector API 难以高效表达的复杂 index、scatter/gather、边界填充或高度不连续搬运。多核切分和 UB 容量仍需建模，但 tile 还要给出 SIMT task/thread 映射。

选择 SIMT 的条件：
- 地址映射每元素不同，无法合并为大块 DataCopy 或 NDDMA。
- 分支复杂，如 mirror/pad/roll/as_strided general case。
- 需要线程级处理小粒度 scatter/gather。

Tiling 输出建议：

```yaml
simt:
  enabled: true
  task_dim: "output_linear"
  elems_per_task: 1
  tasks_per_core: 4096
  local_mem_bytes: 8192
  index_calc_mode: "general_stride"
```

注意：
- SIMT local memory 或 dcache 占用要从可用 UB/local memory 中扣除。
- 若一个 SIMT task 对应多个输出元素，`tile_elems` 应按 `tasks_per_core * elems_per_task` 反推。
- SIMT 分支仍需记录标准 fallback，当 shape 变成连续或规则 stride 时优先回到 Vector/NDDMA。

### 8.1 SIMT 多核切分

SIMT 分支仍需先定义有效任务数：

```
effective_elems = output_elems
main_block_factor = CeilAlign(CeilDiv(effective_elems, core_num), min_task_granularity)
used_core = CeilDiv(effective_elems, main_block_factor)
tail_block_factor = effective_elems - (used_core - 1) * main_block_factor
```

若输入映射只覆盖部分 tensor，例如 probability tensor 小于 output tensor，则 `effective_elems = min(output_elems, prob_elems)` 或按算子语义选较小有效域。

SIMT 输出字段：

```yaml
simt:
  enabled: true
  block_num: 40
  main_block_factor: 4096
  tail_block_factor: 1024
  out_dim_num: 5
  storage_offset: 0
  size_arr: [2, 3, 4, 5, 6]
  stride_arr: [360, 120, 30, 6, 1]
  out_size_stride: [360, 120, 30, 6, 1]
  dcache_bytes: 8192
```

### 8.2 SIMT 门禁

| 场景 | 门禁 |
|------|------|
| 小 shape | 输出规模小于阈值，SIMT 启动成本可接受 |
| zero stride | 输入重复读，标准 DataCopy 无法表达 |
| general stride | stride 组合无法合并为 NDDMA loop |
| scatter/gather | 每元素地址不同，且冲突可控 |
| pad/mirror/roll 边界区 | 分支复杂但数据量相对小 |

若 shape 可合并成连续搬运，或可由 NDDMA 表达，应优先选择 Vector/NDDMA，SIMT 作为 general fallback。

---

## 8.3 复杂 Conversion 专项

### AsStrided / ViewCopy

AsStrided 先按 stride 结构路由：

| 分支 | 条件 | Tiling 字段 |
|------|------|-------------|
| move_align | 可合轴成规则连续/规则 stride | `axisOutTotalFactor/outerAxisFactor/innerAxisFactor` |
| dual_cut | 单轴切分不满足 UB 或核利用率 | `outerAxisFactor + innerAxisFactor` 双切 |
| all_strides_zero | 所有输出读同一输入位置 | `mainBlockFactor/tailBlockFactor`，输入可常驻 |
| simt | general stride | `sizeArr/strideArr/outSizeStride` |
| gather | 少数轴 gather，且 gather 轴数受限 | `preSize/inDataLen/inUbSize/blockAxisIdx` |

输出建议：

```yaml
as_strided:
  mode: "move_align|dual_cut|zero_stride|simt|gather"
  tiling_axis_idx: 2
  outer_axis_factor: 16
  inner_axis_factor: 128
  ub_factor: 8
  en_32b_aligned: true
```

### MatrixDiag / MatrixSetDiag / FillDiagonal

这类结构化 scatter/gather 不能只按线性元素数切分，需要显式记录对角线和尾轴：

```yaml
diag:
  mode: "cut_w|no_cut_w|simt"
  merge_dim_size: 1024
  x_row_num: 256
  x_col_num: 256
  diag_len: 256
  tail_axis_data_size: 256
  diag_stride: "x_col_num + 1"
  ub_factor: 128
  ub_total_count: 8192
  ub_per_core: 205
  ub_per_tail: 2
```

门禁：
- 小 shape 可走 SIMT。
- `totalTailSize >= bufferSize` 或 dtype 较小且尾轴过长时走 `cut_w`。
- 非 cutW 时以 `mergeDimSize` 为切分单位；cutW 时以 `mergeDimSize * ubPerTail` 为任务数。
- 若 dtype size <= 2，需限制 scatter 元素数不超过底层接口可表达上限。

核数优化：
- 若 `realCoreNum / coreNum` 过低且单次 UB 占用仍大于最小有效搬运量，可减小 `ub_factor` 提升核利用率。
- 若 `ub_factor == 1` 且仍核利用不足，尝试切换切分轴。

---

## 9. 输出格式

```yaml
tiling_data:
  pattern: "conversion"
  conversion:
    mode: "transpose_2d"
    src_shape: [1024, 256]
    dst_shape: [256, 1024]
  multicore:
    split_dim: "outer_or_output_tile"
    used_core: 40
  ub_split:
    tile_m: 32
    tile_n: 64
    tile_elems: 2048
    repeat_elems: 128
    tail_mode: "mask_or_segment_split"
  buffers:
    - name: input_ub
      role: input
      size_formula: "tile_elems * sizeof(dtype_in)"
    - name: output_ub
      role: output
      size_formula: "tile_elems * sizeof(dtype_out)"
  branches:
    - dim: conversion_mode
      conditions: ["cast", "copy", "transpose", "concat", "split", "slice", "gather", "scatter", "pad", "as_strided"]
    - dim: memory_pattern
      conditions: ["contiguous", "strided", "segment_crossing", "indexed", "nddma", "simt"]
    - dim: tail
      conditions: ["no_tail", "tile_tail", "segment_tail"]
```
