# Stage 1 — 变体轴提取与变体路由

> **使用方式**：本文件是 matmul 族 **Stage 1（变体轴提取）+ Stage 2（变体路由）** 的落地文档；在 [`analysis.md`](analysis.md) **§1** 的强制加载顺序中紧随其后阅读。读完后应得到 6 元组 `(A1, A2, A3, A4, A5, A6)`，并按本文件 **§3** 路由表得到「已知 / 未知 / 不支持」分支结论。

---

## 1. 6 轴定义

matmul 族任意变体都可以用 6 条**正交轴**完整描述：

### A1. dtype_A / dtype_B（数据类型组合）

| 取值 | 字节宽度 | 备注 |
|------|---------|------|
| FP32 | 4 B | 一般不用作 matmul 输入（精度过剩），仅 L0C 累加器使用 |
| FP16 / BF16 | 2 B | 走 a16w16 路径基线 |
| FP8（E4M3 / E5M2） | 1 B | 走 mxfp8 路径，需 Scale |
| FP4（E2M1） | 0.5 B | 走 mxfp4 路径，需 Scale；存储两值合一字节 |
| INT8 | 1 B | 投影路径，常配 per-channel scale |
| INT4 | 0.5 B | 投影路径，常配 per-group scale |

> 一般 `dtype_A == dtype_B`；**weight-quant** 场景例外（A=BF16，B=FP4/FP8），属 Δ 轴。

### A2. scale_form（Scale 形态）

| 取值 | 含义 | 与已知变体的关系 |
|------|------|-----------------|
| `none` | 无 Scale（FP16/BF16 直乘） | a16w16 |
| `per-tensor` | A、B 各 1 个 scalar scale | 投影路径（无已知变体） |
| `per-channel` | A: (M,) 或 B: (N,) 一维 scale | 投影路径（gmm split-N 的 weight 端近似） |
| `per-group=32` | MX 标准分组（K 维每 32 元素 1 个 scale） | mxfp4 / mxfp8 |
| `per-group=64` 或其他 | 自定义分组 | Δ 投影 |
| `per-group + double scale` | scale 之上还有 super-scale（FP4 NF4-style） | Δ 投影 |

> Scale 形态决定了 `scaleKL1`、`scaleFactorA/B`、`scaleL1BufferNum` 等字段是否出现以及各自公式的分母（典型 `MX_GROUP_SIZE=32`）。

### A3. has_batch（batch 维存在性）

| 取值 | shape 形态 | 已知变体 |
|------|-----------|---------|
| `false` | A: (M, K)，B: (K, N) | 单 matmul 路径 |
| `true(B≥2)` | A: (B, M, K)，B: (B, K, N) | batch_matmul |
| `true(B=1)` | (1, M, K) × (1, K, N) | 退化为单 matmul |

> batch_matmul 的本质 = "外层多核切分轴增加 1 维"，不影响内层字段公式。

### A4. has_group（group 维存在性）

| 取值 | shape 形态 | 已知变体 |
|------|-----------|---------|
| `none` | 标量乘法 | 单 matmul / batch_matmul |
| `split-M` | g 个 (M_i, K, N)，A=concat(M_i)，B=stack(g) | gmm split-M |
| `split-N` | g 个 (M_i, K, N) 但小 M_i 大 N，按 N 维 resplit | gmm split-N（weight-quant） |

> group 维与 batch 维互斥（实际工程中未见同时出现的需求；若用户给同时存在，应作为 Δ 投影返回 "暂未支持"）。

### A5. aux_inputs（辅助输入）

| 元素 | 形态 | 影响 |
|------|------|------|
| `bias` | (N,) FP32，可选 | 占用 BT (≤ 4 KB)；StreamK + Bias 在 a16w16 下有 stepK=3 的特例 |
| `lut` | (256,) 或 (table_size,) 量化反查表 | 一般在 prologue 反量化中使用 |
| `mask` | (M, N) 或 (B, M, N) bool | 在 attention 类 fused matmul 中出现 |
| `alpha` | (N,) 或 scalar | scale-and-bias 类后处理参数 |

> aux_inputs 是 **软轴**——单独存在通常不触发未知路径，只在 §3 Step 3 增强层 1（Scale 合并载入）的"小侧输入"判定中被纳入考量。

### A6. post_ops（后处理 / 转置）

| 元素 | 影响 |
|------|------|
| `transpose_A` | A 在 K 方向是否转置；影响 `baseK` 对齐（a16w16 下 64 → 16） |
| `transpose_B` | B 在 K 方向是否转置；影响 BLOCK_TABLE 命中条件 |
| `activation(relu/gelu/silu/...)` | epilogue 阶段 fuse；不改 TilingData，Kernel 侧选模板 |
| `fused_add(bias_add/residual)` | 影响 BT 占用与 prologue 顺序 |
| `output_cast(FP16→FP32)` | 不改 Cube 流水，只改写出阶段 |

> post_ops 也是**软轴**——绝大多数情况下不触发未知路径，仅作为字段值的"小修正"。

---

## 2. 6 轴提取问卷

当用户输入不全时，按下列问卷主动提问（最少必填 A1 + A3 + A4，可选 A2 + A5 + A6）：

```text
Q1 (A1)：A、B 矩阵的 dtype 是什么？（FP16/BF16/FP8/FP4/INT8/INT4 …）
         若 dtype_A != dtype_B（如 weight-quant），分别给出
Q2 (A2)：Scale 形态？（none / per-tensor / per-channel / per-group=N / 其他）
         per-group 时给出 group_size（典型 32）
Q3 (A3)：是否含 batch 维？若有，B 是多少？
Q4 (A4)：是否含 group 维？若有，按 split-M 还是 split-N 切？
Q5 (A5)：是否含 bias / lut / mask / alpha 等辅助输入？
Q6 (A6)：是否含转置（A/B）/ activation / fused_add / output_cast？
Q7（平台）：默认 Ascend950（aicNum=32, l1Size=512KB, l0aSize=64KB, l0cSize=256KB）；
         如不一致请给出实际值
Q8（其他）：M, N, K（含 batch 时给 B；含 group 时给 [M_i list], K, N）
```

输出 6 元组示例：

```text
case_axes = (
    A1: dtype_A=FP4(E2M1),  dtype_B=FP4(E2M1),
    A2: per-group=32,
    A3: has_batch=false,
    A4: has_group=none,
    A5: aux=∅,
    A6: post=∅
)
```

---

## 3. 已知变体路由表

按 6 轴 lookup：

| 行号 | A1 (dtype_A/B) | A2 (scale) | A3 (batch) | A4 (group) | A5 / A6 | 命中变体 | 字段集来源 |
|-----|---------------|------------|-----------|------------|---------|---------|-----------|
| K1 | FP16/FP16 或 BF16/BF16 | `none` | false | none | * | **matmul_a16w16** | [a16w16.md](a16w16.md) §2 |
| K2 | FP4/FP4 | `per-group=32` | false | none | * | **matmul_mxfp4** | [mxfp4_with_scale.md](mxfp4_with_scale.md) §2 |
| K3 | FP8/FP8 | `per-group=32` | false | none | * | **matmul_mxfp8** | [mxfp4_with_scale.md §FP8](mxfp4_with_scale.md) §1 |
| K4 | (FP16 \| BF16)/(自身) | `none` | **true (B≥2)** | none | * | **batch_matmul (a16w16 子路径)** | [batch_matmul.md](batch_matmul.md) §3 |
| K5 | FP4/FP4 或 FP8/FP8 | `per-group=32` | **true (B≥2)** | none | * | **batch_matmul (mxfp4/8 子路径)** | [batch_matmul.md](batch_matmul.md) §3 |
| K6 | FP4/FP4 或 FP8/FP8 | `per-group=32` | false | **split-M** | * | **group_matmul split-M** | [group_matmul.md §3](group_matmul.md) |
| K7 | BF16/(FP4 \| FP8) | `per-group=32 on B` | false | **split-N** | * | **group_matmul split-N (weight-quant)** | [group_matmul.md §4](group_matmul.md) |

### 路由判定规则

```text
For each case:
  hit_count = 命中的轴数（A1–A4 任一不匹配的行直接跳过）
  if hit_count == 4 (A1–A4 全命中) and A5/A6 不冲突:
      → 已知变体（直接走 Stage 3a）
  elif hit_count >= 2 and (A5 或 A6 软轴差异 ≤ 1):
      → 未知变体，候选最近邻 = hit_count 最大的行（并列时按行号优先 K1 < K2 < ... < K7）
      → 走 Stage 3b（投影 + Δ 建模）
  else:
      → 「该变体建模暂未支持，建议先扩展知识库」
```

> A1–A4 是 **硬轴**：决定字段集（是否含 Scale 字段、是否含 batch/group 维字段、是否拆 kAL1/kBL1 等）。
> A5–A6 是 **软轴**：影响个别字段值（如 BT 占用、baseK 对齐），但不改字段集结构。

---

## 4. 变体路由典型示例

### 4.1 完全命中（已知变体）

输入：

```text
case = (
    dtype_A=FP4, dtype_B=FP4,
    scale=per-group=32,
    has_batch=false,
    has_group=none,
    aux=∅,
    post=∅
)
M=1024, N=2048, K=256
```

路由：

- A1 = FP4/FP4 ✓ K2
- A2 = per-group=32 ✓ K2
- A3 = false ✓ K2
- A4 = none ✓ K2
- A5 / A6 = ∅ ✓ K2
- **命中 K2 → matmul_mxfp4 → 走 Stage 3a，加载 [mxfp4_with_scale.md](mxfp4_with_scale.md)**

### 4.2 4–5 轴命中（未知变体，投影）

输入：

```text
case = (
    dtype_A=BF16, dtype_B=FP4,
    scale=per-group=32 (B 侧),
    has_batch=false,
    has_group=none,
    aux=∅,
    post=∅
)
M=1024, N=8192, K=4096
```

路由：

- A1 = BF16/FP4，命中 K7 (BF16/(FP4|FP8)) 但仅 1 项；命中 K2 也 1 项；…
- 重新比对：
  - vs K2 (mxfp4)：A1 不匹配（A 不是 FP4），A2/A3/A4/A5/A6 ✓ → 4 轴命中（差 A1）
  - vs K7 (gmm split-N)：A4 不匹配（无 split-N），A1/A2/A3/A5/A6 大致 ✓ → 4 轴命中（差 A4）
- **并列**：选行号靠前的 K2（mxfp4），但 K7 是更结构相近的（weight-quant），按"硬轴 A1–A4 命中数 + 字段集相似度"二次裁决：
  - K2 命中 A2/A3/A4 = 3 个硬轴
  - K7 命中 A1（部分）/A2/A3 = 2.5 个硬轴
  - **优选 K2 作近邻**（A4 比 A1 软）
- 输出：**未知变体，最近邻 = K2 (matmul_mxfp4)，Δ 轴 = {A1: dtype_A 从 FP4 → BF16}**
- **走 Stage 3b → unknown-variant-projection.md**

### 4.3 ≤ 3 轴命中（暂未支持）

输入：

```text
case = (
    dtype_A=INT4, dtype_B=INT4,
    scale=per-group=32 + double_scale,    ← 嵌套 scale
    has_batch=true(B=8),
    has_group=split-N,                     ← group + batch 同时
    aux={bias, mask},
    post={transpose_A, fused_add}
)
```

路由：

- A4 = split-N ∧ A3 = true(B=8) → group ⊥ batch，**互斥失败**
- 即使忽略此互斥，A2 = per-group + double_scale 也未在任一已知变体出现
- **返回**：「该变体建模暂未支持，命中 ≤ 3 轴；最阻碍轴：A4（group + batch 同时）/ A2（嵌套 scale）」

---

## 5. 自检清单

- [ ] 6 轴已逐条提取并赋值（含默认值标注）
- [ ] 路由表 §3 已逐行比对，命中行号已记录
- [ ] hit_count 已计算并按 §3 判定规则落到分支：
  - [ ] hit_count == 4 (A1–A4 全命中) → Stage 3a
  - [ ] hit_count ∈ [2, 3] 软轴差异 ≤ 1 → Stage 3b（最近邻 + Δ 列表已写出）
  - [ ] hit_count ≤ 1 或硬轴互斥 → 返回「暂未支持」并指出阻碍轴
- [ ] 6 元组与最近邻 / Δ 列表已写入输出 §1
