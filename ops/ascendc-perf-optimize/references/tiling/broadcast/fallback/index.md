# Broadcast 广播类 — 兜底算法

> 适用于带 broadcast 语义的二元或多元 Vector 算子。通用规则见 [../../vector-common.md](../../vector-common.md)，本文补充广播输入复用与轴切分规则。

---

## 1. 适用算子

Add、Mul、Sub、Div、Maximum、Minimum 等含广播语义的逐元素算子。

约束：
- 输出 shape 由输入 shape 按 broadcast 规则推导得到。
- 输出元素互相独立。
- 广播输入可以是 scalar、某一轴为 1 的 tensor，或低维 tensor。

---

## 2. Broadcast 模式分类

| 模式 | 示例 | Tiling 策略 |
|------|------|-------------|
| Scalar broadcast | `x[N] + y[1]` | 小输入常驻 UB 或标量寄存器 |
| Last-axis broadcast | `x[M,N] + y[M,1]` | 按行切分，广播值复用整行 |
| Leading-axis broadcast | `x[M,N] + y[1,N]` | 沿连续 N 轴切分，大输入连续搬运 |
| General broadcast | 多个轴为 1 | 输出线性切分 + index 映射 |

优先选择能保持大输入和输出连续搬运的切分方式。

---

## 3. 多核切分

### 3.1 连续输出切分

当广播轴不破坏连续读取时，沿输出线性空间切分：

```
total_elems = Prod(output_shape)
used_core = min(core_num, CeilDiv(total_elems, min_core_elems))
core_elems = CeilDiv(total_elems, used_core)
```

适用于 scalar broadcast、leading-axis broadcast、输入 shape 相近的 general broadcast。

### 3.2 按行切分

当某个输入沿 last axis 广播时，优先按外层行切分：

```
outer = Prod(output_shape[:-1])
inner = output_shape[-1]
rows_per_core = CeilDiv(outer, used_core)
```

每个 tile 内复用一行或多行广播输入，避免为每个输出元素重复搬入广播值。

---

## 4. UB 切分

### 4.1 Buffer 槽位

```
large_input_bytes = tile_elems * sizeof(dtype)
output_bytes = tile_elems * sizeof(dtype_out)
broadcast_bytes = broadcast_tile_elems * sizeof(dtype)
temp_bytes = temp_slots * tile_elems * sizeof(temp_dtype)
```

`broadcast_tile_elems` 按广播模式确定：

| 模式 | `broadcast_tile_elems` |
|------|------------------------|
| Scalar | 1 |
| Last-axis broadcast | tile 行数 |
| Leading-axis broadcast | tile 内连续 inner 元素数 |
| General broadcast | tile 覆盖到的唯一输入元素数 |

### 4.2 Tile 选择

```
tile_elems_raw = floor((usable_ub - broadcast_bytes) /
                       (large_input_slots * sizeof(dtype)
                        + output_slots * sizeof(dtype_out)
                        + temp_slots * sizeof(temp_dtype)))
```

若 `broadcast_bytes` 随 tile 增大，需要迭代收敛：
1. 先按 Elementwise 规则估算 `tile_elems`。
2. 根据 tile 覆盖范围计算 `broadcast_tile_elems`。
3. 重算 UB 占用，若超限则缩小 tile。

---

## 5. Index 映射

对输出线性 index `out_idx`，计算多维坐标后映射到输入：

```
coord[d] = out_idx / output_stride[d] % output_shape[d]
in_coord[d] = 0 if input_shape[d] == 1 else coord[d]
in_idx = Sum(in_coord[d] * input_stride[d])
```

性能注意：
- 若每元素都做完整 index 映射，Scalar 占比会升高。
- 对 last-axis / leading-axis 常见模式应生成专门分支，减少除法和取模。

---

## 6. 输出格式

```yaml
tiling_data:
  pattern: "broadcast"
  broadcast:
    mode: "last_axis"
    large_input: "x"
    reuse_input: "y"
    reuse_elems_per_tile: 128
  multicore:
    split_dim: "outer_rows"
    used_core: 40
    rows_per_core: 64
  ub_split:
    tile_elems: 8192
    broadcast_tile_elems: 128
    repeat_elems: 128
    tail_mode: "mask"
  buffers:
    - name: x_ub
      role: input
      size_formula: "tile_elems * sizeof(dtype)"
    - name: y_ub
      role: broadcast_input
      size_formula: "broadcast_tile_elems * sizeof(dtype)"
    - name: out_ub
      role: output
      size_formula: "tile_elems * sizeof(dtype_out)"
  branches:
    - dim: broadcast_mode
      conditions: ["scalar", "last_axis", "leading_axis", "general"]
    - dim: tail
      conditions: ["no_tail", "tile_tail", "core_tail"]
```
