# Elementwise 逐元素类 — 兜底算法

> 适用于 Unary/Binary/N-ary 逐元素算子。通用规则见 [../../vector-common.md](../../vector-common.md)，本文补充 Elementwise 专属建模。

---

## 1. 适用算子

Sin、Cos、Abs、Exp、Relu、Gelu、Add、Mul、Sub、Maximum 等逐元素算子。

约束：
- 所有输入与输出 shape 相同；若存在广播语义，路由到 Broadcast。
- 输出元素之间无数据依赖。
- 计算在 UB 上完成，不涉及 L1/L0/Cube。

---

## 2. 多核切分

沿输出线性空间均匀切分：

```
total_elems = Prod(output_shape)
used_core = min(core_num, CeilDiv(total_elems, min_core_elems))
core_elems = CeilDiv(total_elems, used_core)
```

`min_core_elems` 用于避免小 case 过度开核。建议值：

| 场景 | `min_core_elems` |
|------|------------------|
| fp16/bf16 简单 Unary | 2048 到 4096 |
| fp32 或含 Cast | 1024 到 2048 |
| Exp/Log/Rec 等高延迟函数 | 1024 |

小 case：
- `total_elems < min_core_elems` 时使用 1 核。
- 若每核不足 2 个 tile，优先关闭 DoubleBuffer。

---

## 3. UB 切分

### 3.1 Buffer 槽位

| 算子 | 输入槽 | 输出槽 | 临时槽 |
|------|--------|--------|--------|
| Unary, 如 Abs/Relu | 1 | 1 | 0 |
| Binary, 如 Add/Mul | 2 | 1 | 0 |
| Exp/Log/Gelu | 1 | 1 | 1 到 2 |
| fp16 -> fp32 -> fp16 | 1 | 1 | 1 个 fp32 temp |
| N-ary 融合 | N | 1 | 按融合表达式估算 |

### 3.2 Tile 元素数

```
usable_ub = ub_size - reserved_ub
bytes_per_elem = input_num * sizeof(dtype_in)
               + output_num * sizeof(dtype_out)
               + temp_num * sizeof(temp_dtype)

tile_elems_raw = floor(usable_ub / bytes_per_elem)
if double_buffer:
  tile_elems_raw = floor(tile_elems_raw / 2)

tile_elems = FloorAlign(tile_elems_raw, lcm(align_elems, repeat_elems))
```

当 `tile_elems < repeat_elems` 时，关闭 DoubleBuffer 后重新计算；仍不足时走 small-case mask 分支。

---

## 4. Repeat 与 Tail

```
repeat = tile_elems / repeat_elems
last_tile_elems = core_elems % tile_elems
last_repeat = last_tile_elems / repeat_elems
last_mask = last_tile_elems % repeat_elems
```

主体 tile 使用满 repeat；末 tile 使用 mask 处理 tail。GM 搬运不对齐时，优先 DataCopyPad；若 API 不支持 pad，则主体按 32B 对齐搬运，尾部用 mask 保护写回。

---

## 5. DoubleBuffer 决策

开启：
- 每核至少 2 个完整 tile。
- `tile_elems_db >= repeat_elems`。
- profiling 显示 MTE2/MTE3 与 Vector 有串行段。

关闭：
- Exp/Log/Gelu 等深度 Vector bound 且 UB 紧张。
- 小 case 或 Scalar 占比高。
- 开启后 tile 过小导致循环次数显著上升。

---

## 6. 输出格式

```yaml
tiling_data:
  pattern: "elementwise"
  multicore:
    split_dim: "linear_output"
    total_elems: 1048576
    used_core: 40
    core_elems: 26215
  ub_split:
    tile_elems: 8192
    repeat_elems: 128
    repeat: 64
    tail_mode: "mask_or_datacopypad"
  buffers:
    - name: in0_ub
      role: input
      size_formula: "tile_elems * sizeof(dtype_in)"
    - name: out_ub
      role: output
      size_formula: "tile_elems * sizeof(dtype_out)"
  pipeline:
    double_buffer: true
  branches:
    - dim: arity
      conditions: ["unary", "binary", "nary"]
    - dim: dtype
      conditions: ["fp16", "bf16", "fp32", "int32"]
    - dim: tail
      conditions: ["no_tail", "tile_tail", "core_tail"]
```
