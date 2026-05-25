# Stage 3b — 未知变体投影 + Δ 建模

> **使用方式**：本文件是 matmul 族 **Stage 3b（未知变体投影 + Δ 建模）** 的落地文档；对应 [`analysis.md`](analysis.md) **§1** 三分支之 **B**（未知变体：4–5 轴命中）。仅当 Stage 2 结论为该分支时进入。读完后应得到 **Δ 字段重写规则**，并注入五层决策树 Step 0–4 公式。

---

## 1. 投影方法论

### 1.1 总原则

```text
未知变体 = 最近邻已知变体（基线） ⊕ Δ 投影补丁
```

- **基线**：从 [variant-identification.md §3](variant-identification.md) 路由表选出的最近邻已知变体的字段集 + 决策树（analysis.md Step 1–4）
- **Δ 投影补丁**：每条不匹配的 Δ 轴对应一组**字段重写规则**，仅替换涉及到的字段公式分量（dtype_size、scale 公式分母、维度系数等），其他字段沿用基线推导

### 1.2 三步投影流程

```text
Step 1: 列 Δ 轴
   对 Stage 1 提取的 6 轴，与最近邻基线逐条比对，列出所有 Δ_Ai。
   每个 Δ_Ai 包含：(轴编号, 基线值, 当前值, 影响层级)

Step 2: 查 Δ 字段重写规则
   对每个 Δ_Ai，按 §2 表 lookup 字段重写规则：
     - 若命中 → 应用规则
     - 若未命中 → 触发 §3 回退路径

Step 3: 组装 Δ 字段集
   基线字段集 + Δ 字段（新增 / 重写 / 删除）→ 当前 case 字段集
   把当前字段集塞回 analysis.md Step 0；Step 1–4 门禁公式自动用新字段集求值
```

### 1.3 影响层级（用于估算 Δ 风险）

| 层级 | 名称 | 影响 | 可投影性 |
|------|------|------|---------|
| L0 | dtype 字节宽度 | 只改 dtype_size 系数 | **高**（公式机械替换） |
| L1 | Scale 公式分母 | 只改 group_size 或 scale 维度 | **高** |
| L2 | 字段名重命名 | kL1 ↔ kAL1/kBL1，scaleKL1 ↔ scaleKAL1/scaleKBL1 | **中**（拆字段需谨慎） |
| L3 | 字段集增量 | +batchNum / +groupNum / +cubeNumBlocksN | **中** |
| L4 | 字段集结构性变化 | nBufferNum 改为编译期常量、引入 split-N 三段切分 | **低**（一般触发 §3 回退） |
| L5 | 算法结构变化 | StreamK 引入 K 切分、新增 fused-add prologue | **极低**（应升级为新变体） |

> **L0–L1** 投影几乎免错；**L2–L3** 需检查字段并集；**L4–L5** 一般应**返回回退**。

---

## 2. Δ 字段重写规则表

每条规则按 `(Δ 轴, 触发条件) → (字段重写动作, 影响公式)` 记录。

### 2.1 Δ_A1（dtype 轴）

| Δ 子类型 | 影响层级 | 字段重写规则 |
|---------|---------|-------------|
| **dtype_A 改 (FP16 ↔ BF16 ↔ FP8 ↔ FP4)** | L0 | `sizeof(dtype_A) = {2, 2, 1, 0.5}` 替换；`baseK` 上限按新 dtype 重算（FP4=256，FP8=128，FP16/BF16=按 c0=64 反推）；其余字段不动 |
| **dtype_B 改（同上）** | L0 | 对称修改 B 侧 `sizeof(dtype_B)`；`Bytes_B_side` 公式中 dtype_B 替换 |
| **dtype_A != dtype_B（异构）** | L0+L2 | 例如 weight-quant：`Bytes_A_side` 用 dtype_A，`Bytes_B_side` 用 dtype_B；`baseK` 上限按 `min(l0aSize/dtype_A, l0bSize/dtype_B)` |
| **INT8 / INT4** | L0+L1 | dtype_size = {1, 0.5}；通常**绑定**新 Scale 形态（per-channel 或 per-group），需同时应用 Δ_A2 规则 |
| **混合精度（A=FP16, B=FP8 等）** | L0+L2 | 同 weight-quant；`baseK` 取小侧上限；StreamK 阈值用 `sizeof(dtype_A)`（A 是被 K 切分的主搬侧） |

### 2.2 Δ_A2（Scale 形态轴）

| Δ 子类型 | 影响层级 | 字段重写规则 |
|---------|---------|-------------|
| **`none` ↔ `per-group=32`**（在 a16w16 ↔ mxfp4/8 之间投影时） | L1+L3 | `none` 时：删除 `scaleKL1`/`scaleFactorA/B`/`scaleL1BufferNum` 等 Scale 字段；Step 3（Scale 合并载入）永远跳过；`Bytes_side` 公式中 scale 项置 0 |
| **`per-group=32` → `per-group=64`**（或其他 group_size） | L1 | 公式中 `MX_GROUP_SIZE=32` → 新值；`baseScaleASize = ceildiv(baseK, NEW_GROUP_SIZE) × baseM`；`scaleKL1 % kL1 == 0` 校验照常做 |
| **`per-group=32` → `per-channel`**（A: (M,) 或 B: (N,) 一维 scale） | L1+L2 | scale 在 K 维上**不分组**，`scaleKL1` 字段无意义（不出现）；改用 per-channel scale 字段（如 `scaleM`/`scaleN`）一次性载入到 BT 或独立 L1 buffer；`Bytes_side` 公式中 scale 项 = `baseM × sizeof(dtype_scale)`（与 K 无关） |
| **`per-group + double_scale`**（FP4 NF4-style） | L1+L4 | 触发 §3 回退（双层 Scale 字段并未在已知变体中实现） |

### 2.3 Δ_A3（batch 维轴）

| Δ 子类型 | 影响层级 | 字段重写规则 |
|---------|---------|-------------|
| **`false` ↔ `true(B≥2)`** | L3 | 新增 `batchNum`、`singleCoreBatch`、`batchAxisCoreNum` 字段；`usedCoreNum` 公式按 [batch_matmul.md §2.1](batch_matmul.md) 三分支决策树重算；StreamK 默认不启用（除非 B=1） |
| **`true(B=1)` 退化** | L0 | 完全退化为单 matmul，删除所有 batch 字段 |

### 2.4 Δ_A4（group 维轴）

| Δ 子类型 | 影响层级 | 字段重写规则 |
|---------|---------|-------------|
| **`none` ↔ `split-M`** | L2+L3 | `kL1` 拆为 `kAL1`/`kBL1`；`scaleKL1` 拆为 `scaleKAL1`/`scaleKBL1`（Scale 时）；`nBufferNum` 改为编译期常量（不下发）；尾块字段（`mTailTile/nTailTile/...`）不下发，由 Kernel 端按 `groupListGm` 动态推导；新增 `groupNum` 字段 |
| **`none` ↔ `split-N`** | L4 | 整套字段集变化（`mainBlockSize/Count`/`firstTailBlockSize/Count`/`secondTailBlockSize/Count`/`cubeNumBlocksN`）；`baseM` 固定 256；走 [group_matmul.md §4](group_matmul.md) §4.2 三段路径决策；StreamK / Full-Load / Scale Coalescing 全部不启用 |
| **`split-M` ↔ `split-N`** | L4 | 等价于把 `none` 投影到对方，再做差分；通常应触发 §3 回退（除非用户明确要求"同 dtype 在 split-M / split-N 之间切换"，则按上述两条独立投影） |

### 2.5 Δ_A5（aux_inputs 轴）

| Δ 子类型 | 影响层级 | 字段重写规则 |
|---------|---------|-------------|
| **+bias** | L0+L1 | `hasBias = true`；BT 占用增加（≤ 4 KB）；a16w16+StreamK+Bias 触发 stepK=3 特例（见 [a16w16.md §4](a16w16.md)）；`Bytes_side` 公式中无影响（Bias 在 epilogue 阶段消耗） |
| **+lut** | L1 | LUT 一般在 prologue 反量化中使用；与 weight-quant gmm split-N 类似；`Bytes_side` 计算时把 LUT 算入"小侧输入"，可能触发 Step 3 Scale 合并载入门禁（如果 LUT < 20 KB） |
| **+mask** | L1 | mask 一般在 epilogue 阶段（fused attention），不下发到 TilingData；不改字段集 |
| **+alpha** | L0 | 与 bias 类似，epilogue 阶段消耗，不改 Tile 流水 |

### 2.6 Δ_A6（post_ops 轴）

| Δ 子类型 | 影响层级 | 字段重写规则 |
|---------|---------|-------------|
| **+transpose_A** | L1 | a16w16 路径下 `baseKAlignValue` 从 64 退化到 16；BLOCK_TABLE 命中条件按 `isATrans=true` 重查；mxfp4/8 路径下不影响（FP4/FP8 已强制 c0=64/32 对齐） |
| **+transpose_B** | L1 | a16w16 路径下 `nBaseTailSplitCnt` 在 `isBTrans=true` 时启用（原默认 1）；其他变体不影响 |
| **+activation/+output_cast** | — | epilogue 阶段，不改 TilingData |
| **+fused_add** | L0 | 类 bias 行为；BT 占用 |

---

## 3. 回退路径（投影规则未命中）

当 Δ 投影出现以下情形之一时，**应**返回 **「该 Δ 投影建模暂未支持，建议先扩展投影规则」**，并指出阻碍轴：

```text
回退条件：
  (R1) Δ 轴影响层级 ≥ L4 且不在 §2 规则表内
  (R2) 多条 Δ 轴互相叠加产生了**未在任一已知变体出现**的字段集组合
       （如 has_batch=true ∧ has_group=split-N 的组合）
  (R3) Δ 轴投影后某条 Step 1–4 门禁公式中**关键分量无定义**
       （例：投影后 Bytes_side 公式中 sizeof(dtype_scale) 找不到，因为新 scale 形态下 scale 不按 K 维分组）
  (R4) Δ 轴投影后**字段并集与已知任一变体的字段集冲突**（同名字段语义不同）
```

回退输出格式：

```text
matmul 建模在 Stage 3b 第 N 步未完成。
  最近邻已知变体：<K?>
  Δ 轴：{Δ_A1: ..., Δ_A2: ...}
  阻碍点：<具体公式 / 字段冲突>
  建议：在 unknown-variant-projection.md §2 增加 ... 规则；
        或在 reference/matmul/ 新增 <variant>.md。
```

---

## 4. 典型投影案例

### 4.1 案例 A：`matmul_mxfp4` → `weight-quant matmul（A=BF16, B=FP4）`

> 与 K2 (matmul_mxfp4) 的差异：A 侧无 Scale，dtype_A=BF16；B 侧保持 FP4 + per-group(32)。

**Δ 轴**：

```text
Δ_A1: dtype_A 从 FP4 → BF16（dtype_B 不变）
Δ_A2: scale_form 从 "per-group=32 双侧" → "per-group=32 仅 B 侧"
```

**字段重写**（应用 §2.1 + §2.2）：

| 字段 | 基线 (mxfp4) | 投影后 (weight-quant) | 来源 |
|------|-------------|---------------------|------|
| `sizeof(dtype_A)` | 0.5 B | **2 B** | Δ_A1 |
| `baseK` 上限 | 256（FP4） | **min(256, l0aSize/2/2/maxBase) ≈ 64**（BF16） | Δ_A1 |
| `Bytes_A_side` | `baseM × Align(K, 64) × 0.5` | `baseM × Align(K, 16) × 2` | Δ_A1 |
| `scaleFactorA` | 由 §3.2 公式反推 | **0**（A 侧无 Scale） | Δ_A2 |
| `baseScaleASize` | `ceildiv(baseK, 32) × baseM` | **0** | Δ_A2 |
| `scaleKL1` | `min(A 侧, B 侧)` | **= B 侧 = scaleFactorB × stepKb × baseK** | Δ_A2 |
| `scaleL1BufferNum`（Step 3） | 16/8/4/2 | **同左**（仅 B 侧 Scale） | 沿用 |

**走五层决策树**：

```text
Step 0 字段集 = K2 字段集 - {scaleFactorA, baseScaleASize} + {sizeof(dtype_A) 重写}
Step 1 StreamK：门禁 K 阈值改为 max(8192, aicNum·256) / sizeof(BF16)=2 反推（与 K2 同公式）
Step 2 A/B-Full-Load：因 A=BF16 占字节数 4× 于 FP4，A-Full-Load 容量更紧；B-Full-Load（B=FP4）反而更易满足 §1.2
   → 优先尝试 B-Full-Load；A 侧反而难全载
Step 3 Scale Coalescing：仅 B 侧 Scale，参与；scaleAL1OneBuf 项置 0
Step 4 MTE2 Preload：与已知变体相同
```

### 4.2 案例 B：`matmul_a16w16` → `transpose_fused_matmul (a16w16, isATrans=true)`

> 与 K1 (a16w16) 的差异：仅 A6 多一项 `transpose_A`。

**Δ 轴**：

```text
Δ_A6: post_ops 从 ∅ → {transpose_A=true}
```

**字段重写**（应用 §2.6）：

| 字段 | 基线 (a16w16, isATrans=false) | 投影后 (isATrans=true) | 来源 |
|------|------------------------------|----------------------|------|
| `baseKAlignValue` | 64（128/sizeof(FP16)） | **16**（强制对齐到 16） | Δ_A6 |
| `baseK` | 通常 64 | 可能更小（取决于 K 是否 16 对齐） | Δ_A6 |
| BLOCK_TABLE 命中条件 | 普通查表 | 按 `isATrans=true` 重查 | Δ_A6 |
| 其他字段 | 沿用 a16w16 | **沿用** | — |

> 这是 L1 影响层级，投影几乎无风险；走 Stage 3b 即可。

### 4.3 案例 C：`matmul_mxfp4` → `matmul_int8_per_channel`（回退案例）

> 与 K2 (mxfp4) 的差异：A1 = INT8/INT8（≠ FP4），A2 = `per-channel`（≠ per-group）。

**Δ 轴**：

```text
Δ_A1: dtype 从 FP4 → INT8（L0）
Δ_A2: scale_form 从 per-group=32 → per-channel（L1+L2）
```

**应用 §2.2 per-channel 规则后**：

- `scaleKL1` 字段无意义（scale 不按 K 分组），需引入新字段 `scaleM` / `scaleN`（每核一次性载入）
- `Bytes_A_side` 公式中 scale 项变为 `baseM × sizeof(dtype_scale)`（与 K 无关）

**回退检查**：

- (R3) Step 3（Scale 合并载入）门禁需要 `kL1Iter = K / kL1`，但合并的目标"单份 scale 跨多个 kL1"在 per-channel 下不存在意义（scale 已经一次性载入完成）
- (R4) 新引入字段 `scaleM`/`scaleN` 与已知任一变体均无对应

**输出**：

```text
matmul 建模在 Stage 3b 第 2 步未完成。
  最近邻已知变体：K2 (matmul_mxfp4)
  Δ 轴：{Δ_A1: FP4→INT8, Δ_A2: per-group=32→per-channel}
  阻碍点：per-channel scale 形态的字段集 (scaleM/scaleN) 与已知变体并集不兼容；
         Step 3 Scale 合并载入门禁公式 kL1Iter 在 per-channel 下无定义。
  建议：在 reference/matmul/ 新增 a8w8_per_channel.md；
        在 unknown-variant-projection.md §2.2 增加 per-channel scale 投影规则。
```

---

## 5. 自检清单

- [ ] 最近邻已知变体行号已确定（来自 [variant-identification.md §3](variant-identification.md)）
- [ ] Δ 轴列表已写明（每条含 轴编号 / 基线值 / 当前值 / 影响层级）
- [ ] §2 字段重写规则已逐条 lookup，命中规则已应用，未命中规则已触发 §3 回退
- [ ] 投影后字段集**显式标注**：哪些**新增**、哪些**重写**、哪些**删除**
- [ ] 五层决策树 Step 0 字段集 = 基线字段集 ⊕ Δ 字段集 已组装完成
- [ ] 五层决策树 Step 1–4 门禁公式中所有 dtype/scale/batch/group 相关分量已替换为 Δ 投影后值
- [ ] 至少一条公式（典型选 Step 2 的 `Bytes_side`）已逐字节重新计算并标注 Δ 修正
- [ ] 回退条件 (R1)–(R4) 已逐条核查，无回退条件触发；触发则按 §3 输出回退结论
