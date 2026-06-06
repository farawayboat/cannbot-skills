# Reduction 归约类 — 兜底算法

> 适用于 ReduceSum/ReduceMax/ReduceMin/ArgMax 以及 Softmax、LayerNorm 等以行归约为核心的 Vector 算子。通用规则见 [../../vector-common.md](../../vector-common.md)，本文补充归约轴建模。

---

## 1. 适用算子

ReduceSum、ReduceMax、ReduceMin、ReduceMean、ArgMax、Softmax、LayerNorm。

约束：
- 优先处理每个输出元素可由单核独立完成的场景。
- 默认不做跨核归约；当归约轴过大必须跨核时，需要 workspace 二阶段归约。
- Softmax/LayerNorm 按 `outer x reduce_len` 的行模型处理。

---

## 2. Shape 归一化

将输入 reshape 为：

```
outer = Prod(shape before reduce axes)
reduce_len = Prod(reduce axes)
inner = Prod(shape after reduce axes)
```

优先支持 `inner == 1` 的连续归约。若 `inner > 1`，需要 stride 访问或 transpose-like 分块，按 Conversion/General Reduction 分支处理。

---

## 3. 多核切分

### 3.1 非跨核归约

沿 `outer` 切分，每核处理若干完整行：

```
used_core = min(core_num, outer)
rows_per_core = CeilDiv(outer, used_core)
```

优点：
- 每行归约完全在单核内完成。
- 不需要核间同步和 workspace。
- 输出写回连续或近似连续。

### 3.2 超长归约轴

当 `reduce_len * sizeof(dtype)` 超过 UB 可容纳的单行处理能力时，沿 reduce 轴分 chunk：

```
chunk_elems = FloorAlign(tile_elems_for_input, repeat_elems)
chunk_num = CeilDiv(reduce_len, chunk_elems)
```

若单核按 chunk 串行完成，输出为单阶段归约；若需要多核并行切 reduce 轴，则输出：

```yaml
workspace:
  need_workspace: true
  stage: 2
  partial_shape: [outer, reduce_core_num]
```

---

## 4. UB 切分

### 4.1 ReduceSum/ReduceMax

```
input_bytes = chunk_elems * sizeof(dtype_in)
partial_bytes = partial_elems * sizeof(acc_dtype)
output_bytes = output_elems * sizeof(dtype_out)
```

`acc_dtype` 建议：
- fp16/bf16 输入：使用 fp32 累加，除非精度标准允许低精度。
- int 输入：按 API 能力选择 int32 或 fp32。

### 4.2 Softmax

每行至少包含以下逻辑 buffer：

| Buffer | 用途 |
|--------|------|
| x_ub | 输入 |
| max_ub | 行最大值或中间归约 |
| exp_ub | exp 后结果，可与输出复用 |
| sum_ub | 行 sum |
| out_ub | 输出 |

若 `reduce_len` 可整行放入 UB，优先整行处理，减少多 pass。若不能整行放入，使用 online softmax 或分块 max/sum 两阶段策略。

Softmax tiling 分支：

| 分支 | 条件 | Tiling 策略 |
|------|------|-------------|
| small_r | `reduce_len` 小，单行计算量不足以摊薄固定成本 | 多行合批，增大 `base_m/rows_per_tile` |
| full_load | `base_m * reduce_len` 的输入、输出、exp/sum/max 中间结果可放入 UB | `base_n = reduce_len`，单 pass 或少 pass |
| recompute | 保留整行输入会挤爆 UB，但二次读输入成本可接受 | max/sum 后二次读输入，减少 UB 常驻 |
| split_r | `reduce_len` 超出单行 UB 能力 | 沿 reduce 轴切 chunk，必要时 workspace 二阶段 |
| ara/ar | forward/backward 行归约变体 | 按输出依赖选择 `outer` 或 `outer + reduce` 切分 |

分支选择顺序建议：

```
if reduce_len <= small_r_threshold:
  small_r
elif full_load_ub_bytes(base_m=1, base_n=reduce_len) <= usable_ub:
  full_load
elif chunk_ub_bytes(base_n=aligned_chunk) <= usable_ub:
  recompute or split_r
else:
  cross_core / workspace fallback
```

Softmax 输出字段建议：

```yaml
softmax:
  tiling_type: "full_load"      # small_r/full_load/recompute/split_r
  base_m: 4                     # rows_per_tile
  base_n: 1024                  # reduce_len chunk
  need_recompute: false
  workspace_for_partial: false
```

### 4.3 LayerNorm

需要 mean 和 variance 两次归约，推荐：
1. 分 chunk 计算 sum/square_sum。
2. 计算 mean/variance。
3. 第二次读取或复用输入计算归一化输出。

若 UB 无法保留整行输入，需要二次 GM 读取，tiling 输出需显式标记。

### 4.4 Norm / RMSNorm / BatchNorm

Norm 类算子通常仍归一为 `M x N`：

```
M = outer rows
N = normalized/reduced axis
```

核心 tiling 决策：

| 决策 | 含义 |
|------|------|
| `m_per_core` | 每核处理多少行，决定多核切分 |
| `base_m` | 单个 UB tile 内处理多少行 |
| `base_n` | 单行处理的 N 轴长度，full-load 时等于 `N` |
| `split_n` | N 轴是否分 chunk |
| `need_workspace` | split reduce 或跨核归约是否需要 partial workspace |
| `need_recompute` | UB 不足时是否二次读取输入 |
| `param_full_load` | gamma/beta/scale 等只读参数是否常驻 UB |

常见分支：

| 分支 | 条件 | 策略 |
|------|------|------|
| full_load_n | `N`、参数和中间结果可放入 UB | `base_n=N`，尽量增大 `base_m` |
| split_n | `N` 太大，整行放不下 | `base_n=chunk_elems`，多 chunk 归约 |
| recompute | 输入常驻成本高，二次读输入可接受 | 第一次算统计量，第二次读输入产出 |
| welford | 方差数值稳定或 batch norm | UB 预算包含 mean/m2/count |
| regbase_perf | RegBase 高性能路径，VF 对齐和 reduce buffer 满足 | 增加 VF 对齐、powerSplit/binAdd buffer |

门禁顺序建议：

```
if full_load_ub(base_m=m_per_core, base_n=N) <= max_ub:
  no_cut
elif full_load_ub(base_m=1, base_n=N) <= max_ub:
  cut_m
elif split_n_ub(base_m=1, base_n=chunk) <= max_ub:
  cut_n / split_n
else:
  workspace or unsupported
```

UB 预算示意：

```
ub_total = input_slots * base_m * Align(base_n) * sizeof(x_dtype)
         + output_slots * base_m * Align(base_n) * sizeof(y_dtype)
         + acc_slots * base_m * Align(base_n) * sizeof(float)
         + stat_slots * Align(base_m) * sizeof(float)
         + param_slots * Align(base_n) * sizeof(param_dtype)
         + regbase_temp_bytes
```

其中 `param_slots` 是 gamma/beta/scale 等只读参数；若常驻 UB，不随 DoubleBuffer 复制。RegBase 高性能归约可额外记录 `power_split`、`power_loop`、`bin_add_buffer`。

输出字段建议：

```yaml
norm:
  op: "rms_norm"
  m: 4096
  n: 1024
  tiling_type: "full_load_n"
  base_m: 4
  base_n: 1024
  param_full_load: true
  need_recompute: false
  regbase:
    enabled: true
    vf_align_elems: 64
    power_split: 512
```

---

## 5. Tail 与 Neutral Value

归约 tail 使用 neutral value padding：

| 算子 | Neutral value |
|------|---------------|
| ReduceSum / Mean | 0 |
| ReduceMax | dtype 最小值 |
| ReduceMin | dtype 最大值 |
| ArgMax | value=最小值，index=无效 index |

Tail chunk 中的无效元素必须被 mask，不能参与归约。

---

## 6. 输出格式

```yaml
tiling_data:
  pattern: "reduction"
  reduction:
    op: "reduce_sum"
    outer: 4096
    reduce_len: 1024
    inner: 1
    cross_core_reduce: false
  multicore:
    split_dim: "outer"
    used_core: 40
    rows_per_core: 103
  ub_split:
    chunk_elems: 1024
    rows_per_tile: 4
    repeat_elems: 128
    tail_mode: "neutral_mask"
  buffers:
    - name: input_ub
      role: input
      size_formula: "rows_per_tile * chunk_elems * sizeof(dtype_in)"
    - name: partial_ub
      role: temp
      size_formula: "rows_per_tile * sizeof(acc_dtype)"
    - name: output_ub
      role: output
      size_formula: "rows_per_tile * sizeof(dtype_out)"
  workspace:
    need_workspace: false
  branches:
    - dim: reduce_mode
      conditions: ["full_row", "chunked", "cross_core"]
    - dim: reduce_op
      conditions: ["sum", "max", "min", "mean", "argmax", "softmax", "layernorm"]
    - dim: tail
      conditions: ["no_tail", "reduce_tail", "outer_tail"]
```
