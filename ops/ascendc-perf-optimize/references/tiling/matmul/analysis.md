# matmul 族建模知识入口与五层渐进决策树

> **⚠️ 使用方式**：本文件是 matmul 族（matmul / matmul_a16w16 / matmul_mxfp4 / matmul_mxfp8 / batch_matmul / group_matmul）建模任务在 [`ascendc-performance-optimization` Skill · Tiling 理论建模](../../../SKILL.md#tiling-理论建模) 的算子分类表中被路由到时的**类内入口**，统一承载：①强制加载顺序、②6 轴变体识别摘要、③五层渐进加载决策树（变体路由 → 分支 → 驻留 → 增强 1 → 增强 2）、④资产索引。每一步只读取本文档对应小节，确认路由方向后再按链接进入下一层文档。

---

## 1. 强制加载顺序

执行 matmul 族建模时按下列**强制顺序**走，不得跳步：

1. **读取本文档 §1–§3** → 理解 matmul 族子路径与五层决策树概览
2. **读取 [`variant-identification.md`](variant-identification.md)** → 完成 **Stage 1（6 轴提取）+ Stage 2（变体路由）**
3. **三分支按 Stage 2 结论选其一**：
   - **A. 已知变体**（6 轴完全命中已知行）→ 直接加载对应 [`<v>.md`](.) 取字段集与子路径，再回到本文档 **§4 Step 0–§8 Step 4** 走五层渐进决策树
   - **B. 未知变体**（4–5 轴命中，差 1–2 个硬轴）→ 加载 [`unknown-variant-projection.md`](unknown-variant-projection.md) 选最近邻 + 完成 Δ 字段投影；再回到 §4–§8 走决策树
   - **C. 不支持变体**（≤ 3 轴命中或 6 轴外）→ 直接返回 **「该变体建模暂未支持」**；agent 应保留用户原始计算流程 / TilingData 不变
4. **组装最终输出**：建模报告按四节组织——**§1** 输入与变体路由结论；**§2** 计算流程（mermaid、阶段与字段对应、主循环伪代码）；**§3** TilingData 与推导（字段表、预算、各 Step 门禁与证据；若对比用户 Tiling 则在 §3 末追加对比）；**§4** 自检。交付前须核对：类内文档顺序已遵守、变体结论明确、各门禁有具体证据（非笼统「通过」）、预算无溢出、无法完成处标注「未完成」+ 阻碍。matmul 族另须对齐本文 **§10** 建模补充契约（不得省略节号）
5. **缺项必显式标注 「未完成」+ 具体阻碍**（缺失轴 / 投影规则未命中 / 门禁公式无法计算）；不得编造数值

> **失败回退**：任一步无法完成时，输出 **「matmul 建模在第 N 步未完成」+ 具体阻碍点**；不得编造数值。

---

## 2. 6 轴变体识别（Stage 1 + 2 摘要）

详细见 [`variant-identification.md`](variant-identification.md)。matmul 族任意变体可由 6 条**正交轴**完整描述：

| 轴编号 | 名称 | 取值域（举例） | 默认 |
|-------|------|--------------|------|
| A1 | `dtype_A`, `dtype_B` | {FP16, BF16, FP8(E4M3/E5M2), FP4(E2M1), INT8, INT4, FP32}² | A=B=FP16 |
| A2 | `scale_form` | {none, per-tensor, per-channel, per-group=32, per-group=64, …} | none |
| A3 | `has_batch` | {false, true(B≥1)} | false |
| A4 | `has_group` | {none, split-M, split-N} | none |
| A5 | `aux_inputs` | 子集 of {bias, lut, mask, alpha} | ∅ |
| A6 | `post_ops` | 子集 of {transpose_A, transpose_B, activation, output_cast, fused-add, …} | ∅ |

输出 6 元组 `(A1, A2, A3, A4, A5, A6)`，按已知变体路由表 lookup（K1–K7 行；详见 [`variant-identification.md` §3](variant-identification.md)）：

- **6 轴完全命中 1 行**（A1–A4 全命中）→ 已知变体路径（Stage 3a）
- **4–5 轴命中**（差 1–2 个硬轴 A1–A4）→ 未知变体路径（Stage 3b：投影 + Δ 建模）
- **≤ 3 轴命中** → 返回 **「该变体建模暂未支持，建议先扩展知识库」**

> A1–A4 为**硬轴**（决定字段集是否含 Scale / batch / group / 拆 kAL1·kBL1）；A5–A6 为**软轴**（影响个别字段值，单独差异不触发未知路径）。

---

## 3. 五层决策概览

```text
┌───────────────────────────────────────────────────────────────────┐
│  Step 0  变体路由（决定字段集 / Scale 处理 / batch/group 维）      │
│   ├── matmul_a16w16     → a16w16.md                       │
│   ├── matmul_mxfp4/8    → mxfp4_with_scale.md            │
│   ├── batch_matmul      → batch_matmul.md                │
│   └── group_matmul      → group_matmul.md                │
│                                                                    │
│  Step 1  分支层（StreamK vs 默认）   gating=streamk_tiling.md §1  │
│   ├── 过 → streamk_tiling.md §3                                    │
│   └── 不过 → 默认分支，进入 Step 2                                 │
│                                                                    │
│  Step 2  驻留层（流式 vs A/B-Full-Load） gating=fullload_tiling.md │
│   ├── 过 → fullload_tiling.md §3（A 或 B 全载，按小侧）            │
│   └── 不过 → SWAT 流式基线，进入 Step 3                            │
│                                                                    │
│  Step 3  增强层 1（Scale 合并载入）  gating=scale_coalescing.md §1│
│   ├── 过 → 追加 scaleL1BufferNum / scaleBufferNum + 重赋 scaleKL1 │
│   └── 不过 → 跳过                                                  │
│                                                                    │
│  Step 4  增强层 2（MTE2 预加载）  gating=mte2_preload_tiling.md §1│
│   ├── 过 → 仅 Kernel 调度标志 enableMte2Preload=true（零字段改动） │
│   └── 不过 → 保持基线                                              │
└───────────────────────────────────────────────────────────────────┘
```

> **互斥/叠加规则汇总**：
> - **StreamK ⊥ 驻留层**（StreamK 把 K 切给多核，驻留语义失效）
> - **StreamK ⊥ 增强层 1**（Scale 合并载入；StreamK 下 scale 段天然够大）
> - **驻留层 ⊕ 增强层 1**（A/B-Full-Load 与 Scale Coalescing 可叠加）
> - **任何分支 ⊕ 增强层 2**（MTE2 Preload 与所有分支正交，零字段改动）
> - **A-Full-Load ⊥ B-Full-Load**（互斥；按小侧择优，`isAFullLoad/isBFullLoad` 严禁同时 true）

> **变体差异落点**：Step 0 决定字段集（`kAL1`/`kBL1` vs `kL1`、是否含 Scale 字段、是否含 `groupNum`/`batchNum`）；Step 1–4 决策树**与变体无关**，所有变体共用同一套门禁。**未列出变体**应先按"最近邻投影"做 Δ 建模（[`unknown-variant-projection.md`](unknown-variant-projection.md)），再走 Step 1–4；投影后仍不匹配则返回 **「该变体建模暂未支持」**。

---

## 4. Step 0：变体路由（决定字段集与覆盖文档）

| 算子变体 | 数据形态 | 关键字段差异 | 加载文档 |
|---------|---------|-------------|---------|
| **matmul_a16w16** | A：FP16/BF16, B：FP16/BF16；无 Scale | 无 `scaleKL1`/`scaleFactor*`；`baseK` 上限 = `l0aSize/(DB·sizeof(FP16)·max(baseM,baseN))`；可启用 SWAT 机制 A（负载均衡 BLOCK_TABLE） | [a16w16.md](a16w16.md) |
| **matmul_mxfp4** | A：FP4(0.5B)，B：FP4；per-group(MX_GROUP_SIZE=32) Scale | 数据按 0.5B 计；`baseK` 可放 256；含 `scaleKL1`/`scaleFactorA`/`scaleFactorB`；可叠加 Step 3 Scale 合并载入 | [mxfp4_with_scale.md](mxfp4_with_scale.md) |
| **matmul_mxfp8** | A/B：FP8(1B)；per-group Scale | 同 mxfp4，但 `dtype_AB=1B`；`baseK` 上限 = 128 | [mxfp4_with_scale.md §FP8](mxfp4_with_scale.md) |
| **batch_matmul** | (B, M, K) × (B, K, N) | 多一个 `batch` 维；多核切分需在 `batch × mCnt × nCnt` 上做；TilingData 多 `batchNum`、`singleCoreBatch` 字段 | [batch_matmul.md](batch_matmul.md) |
| **group_matmul** | groups=g 个 (M_g, K, N)；A=concat(M_g)，B=stack(g) | 多一个 `groupNum` 维；按 split-M 或 split-N 选型；TilingData 多 `groupNum`、`groupListGm` 字段 | [group_matmul.md](group_matmul.md) |

> **算子信息只决定 Step 0**。Step 1–4 与变体无关——所有变体都在共享的"分支/驻留/增强"决策树中走过同一套门禁。变体差异**仅体现在字段集、Scale 处理、外层维度切分**，不会改变核内 K 维流水建模。

> **未列出的变体**（如 conv2matmul、 transpose-fused matmul 等）：先按"最近邻变体"投影（如 `transpose_matmul → a16w16.md` + 转置标志），再走 Step 1–4；若投影后仍存在字段不匹配，回退「该变体建模暂未支持」。

---

## 5. Step 1：分支层（StreamK vs 默认）

**门禁判定（必过其一才走 StreamK）**：

| 子模式 | 门禁简表（详见 [streamk_tiling.md §1](streamk_tiling.md)） |
|--------|----------------------------------------------------|
| **SK（纯 Stream-K）** | `Align(K, 256) ≥ max(8192, aicNum·256)/sizeof(input)` 且 `mCnt·nCnt ≤ aicNum/2` |
| **DP+SK** | `M%256==0 ∧ N%256==0` 且 `K ≥ max(8192, aicNum·128)/sizeof(input)` 且 `mCnt·nCnt ≥ aicNum` 且 `mCnt·nCnt % aicNum ∈ (0, aicNum/2]` |

**决策树**：

```text
Step 1 分支判定
    │
    ├─ SK 或 DP+SK 门禁通过？
    │   │
    │   YES → StreamK 路径
    │   │     ├─ 加载 [streamk_tiling.md §3 函数链]
    │   │     ├─ 推导 skSingleCoreK / tailInfo.kCnt / kL1（带 STEPKA_THRESHOLD=4 截断）
    │   │     ├─ 强制 l1BufferNum=2、l0cDB=1
    │   │     ├─ Workspace = aicNum × 256² × FP32 + RPC_WORKSIZE × MB
    │   │     ├─ **建模须同时产出**：一份「假定 Step 1 选默认分支」时由 `<v>.md` 落地的 **SWAT 基线 TilingData**（未经 Step 2 全载、未叠加增强层），与 StreamK TilingData **对照**，不得只给 StreamK 单轨终值
    │   │     └─ Step 2/3 跳过；Step 4 可选叠加
    │   │
    │   NO  → 默认分支（SWAT 基线）
    │         ├─ 显式说明门禁未通过的具体子条件（K 阈值 / MN 比例 / 256 对齐）
    │         └─ 进入 Step 2
    │
    └─ 出口：必走 Step 4（MTE2 Preload，与所有分支正交）
```

---

## 6. Step 2：驻留层(流式 vs A/B-Full-Load)

> 仅 Step 1 走默认分支时进入。

**门禁五条**（详见 [fullload_tiling.md §1](fullload_tiling.md)），**任一不过即不开**：

```text
1. 非 StreamK（继承 Step 1）
2. 小侧矩阵容量：`Bytes_side × 2 ≤ L1_SIZE`
   Bytes_A = baseM·Align(K, c0)·dtype_A + (含 Scale 时) baseM·CeilDiv(K,32)·dtype_scale
   Bytes_B 对称
3. 对侧循环次数 T ≥ 2
   A 全载候选: T_A = N / (usedCoreNum · baseN)
   B 全载候选: T_B = M / (usedCoreNum · baseM)
4. 多核排布：A 全载 mBlockCnt ≤ WINDOW_LEN(=4) 且 aicNum%mBlockCnt==0；B 全载对称
5. 流水健康度：对侧流式每轮 MTE2 搬运 Bytes_opp ≥ 20 KB
```

**决策树**：

```text
Step 2 驻留层判定
    │
    ├─ 五条门禁全过？
    │   │
    │   YES → A/B-Full-Load（按小侧择优）
    │   │     ├─ 加载 [fullload_tiling.md §3]
    │   │     ├─ 全载侧 stepK = CeilDiv(K, baseK)，scaleFactor = 1
    │   │     ├─ 全载侧 {m/n}TailTile = 1
    │   │     ├─ isAFullLoad / isBFullLoad 二选一置 true
    │   │     ├─ 流式侧 stepK 由剩余 L1 反推
    │   │     └─ 进入 Step 3（与 Scale 合并载入兼容）
    │   │
    │   NO  → SWAT 流式（保持基线）
    │         ├─ 加载变体专属 Host 推导（mxfp4/8 → mxfp4_with_scale.md §4；
    │         │                          a16w16 / batch / group → 对应 <v>.md）
    │         ├─ stepKa/stepKb 由 _get_depth_a1b1 + _cal_step_ks 推导（2 的幂，≤ 4）
    │         ├─ scaleFactorA/B 由剩余 L1 反推（仅含 Scale 变体）
    │         └─ 进入 Step 3
```

---

## 7. Step 3：增强层 1（Scale 合并载入）

> 仅 SWAT / A-Full-Load / B-Full-Load 分支下生效；**StreamK 跳过**；**仅含 Scale 的变体**（mxfp4 / mxfp8 / 含量化 group_matmul）触发。

**门禁五条**（详见 [scale_coalescing_tiling.md §1](scale_coalescing_tiling.md)）：

```text
1. 当前分支为 SWAT 或 A/B-Full-Load
2. 存在 K 方向小侧输入（Scale/Bias/LUT/Mask 之一），单份覆盖 1 个 kL1 时 Bytes < 20 KB
3. kL1Iter = K / kL1 ≥ 4
4. L1 预算允许：A/B pingpong + 2 × (scaleAL1OneBuf + scaleBL1OneBuf) ≤ L1_SIZE
5. scaleKL1 % kL1 == 0（搜索空间天然保证）
```

**决策树**：

```text
Step 3 增强层 1 判定
    │
    ├─ 当前分支为 StreamK？
    │   YES → 跳过本增强（StreamK 下 scale 段天然 ≥ 20 KB）
    │   NO  → 继续
    │
    ├─ 五条门禁全过？
    │   │
    │   YES → 启用 Scale 合并载入
    │   │     ├─ 在基线 TilingData 上：
    │   │     │   - 新增 scaleL1BufferNum（搜索 16→8→4→2，回退轨迹必须记录）
    │   │     │   - 新增 scaleBufferNum = 2（固定）
    │   │     │   - 重赋 scaleKL1 = scaleL1BufferNum × kL1
    │   │     ├─ 显式说明 nBufferNum 是否因 L1 占用上升从 4 回退到 2
    │   │     └─ 进入 Step 4
    │   │
    │   NO  → 跳过；输出未通过门禁编号
```

---

## 8. Step 4：增强层 2（MTE2 预加载）

> 与所有分支正交叠加；**零 TilingData 数值改动**；前置需 pingpong 已启用。

**门禁四条**（详见 [mte2_preload_tiling.md §1](mte2_preload_tiling.md)）：

```text
1. pingpong 双缓冲已启用：nBufferNum ≥ 2 或 l1BufferNum ≥ 2
2. kL1Iter = K / kL1 ≥ 2
3. 指令队列阻塞信号（任一）：
   a. 流水图 MTE2_PING/PONG 间有 gap > 200 ns
   b. 各流水线 busy 占比 ≤ 60%–70%（准无 bound 形态）
   c. 单 kL1 内 MTE1+MMAD 指令数 × iter1 ≥ 32 条
   d. kL1 已无下调空间
4. MTE2 子类型非"真 bound（HBM 打满型）"（带宽利用率 < 85%）
```

**决策树**：

```text
Step 4 增强层 2 判定
    │
    ├─ 四条门禁全过？
    │   │
    │   YES → 启用 MTE2 Preload
    │   │     ├─ TilingData 数值字段完全沿用上游
    │   │     ├─ 仅 Kernel 调度标志 enableMte2Preload = true
    │   │     ├─ 实施按 ascendc-performance-best-practices/reference/matmul/mte2_preload_design.md
    │   │     └─ StreamK 路径下可启用但收益 < 3%（标注预期偏低）
    │   │
    │   NO  → 不启用，输出未过门禁编号
```

---

## 9. matmul 族资产索引

### 9.1 建模方法论（**未知变体**走这一组）

| 资产 | 路径 | 说明 |
|------|------|------|
| 变体识别（6 轴 + 路由表） | [`variant-identification.md`](variant-identification.md) | Stage 1（6 轴提取）+ Stage 2（K1–K7 已知变体路由表） |
| 未知变体投影 | [`unknown-variant-projection.md`](unknown-variant-projection.md) | Stage 3b：Δ 轴 → Δ 字段映射 / 投影回退规则 / 典型投影案例 |
| TilingData 字段对照 | [`tiling-fields.md`](tiling-fields.md) | 跨变体字段语义并集（变体 × 分支 × 增强 三维交叉表）+ 字段取值范围 FAQ |
| 五层决策树 | 本文件 §4–§8 | Step 0–4 决策树落地（与变体无关） |

### 9.2 已知变体专题文档（**已知变体**直接走这一组）

| 变体 | 文档 | 关键内容 |
|------|------|---------|
| matmul_a16w16 | [`a16w16.md`](a16w16.md) | FP16/BF16 基线，无 Scale；含 BLOCK_TABLE 负载均衡 |
| matmul_mxfp4 / mxfp8 | [`mxfp4_with_scale.md`](mxfp4_with_scale.md) | MX 量化 + per-group(32) Scale；§4 含完整 SWAT + A-Full-Load Host 推导 |
| batch_matmul | [`batch_matmul.md`](batch_matmul.md) | (B, M, K) × (B, K, N) |
| group_matmul | [`group_matmul.md`](group_matmul.md) | grouped split-M（MX 量化）/ split-N（weight-quant） |

### 9.3 分支 / 增强专题文档（所有变体共享）

| 分支 / 增强 | 文档 | 说明 |
|------------|------|------|
| Step 1 StreamK 分支 | [`streamk_tiling.md`](streamk_tiling.md) | SK / DP+SK 子模式（gating + ΔTiling，详细 Kernel/同步设计转引 perf-best-practices） |
| Step 2 A/B-Full-Load 驻留 | [`fullload_tiling.md`](fullload_tiling.md) | 减少重复载入（gating + ΔTiling） |
| Step 3 Scale 合并载入 | [`scale_coalescing_tiling.md`](scale_coalescing_tiling.md) | 增强层 1（gating + 补丁字段） |
| Step 4 MTE2 预加载 | [`mte2_preload_tiling.md`](mte2_preload_tiling.md) | 增强层 2（零 TilingData 数值改动，仅 Kernel 调度标志） |

### 9.4 生成器

| 资产 | 路径 | 说明 |
|------|------|------|
| 生成器脚本（参考实现） | [`../../../scripts/tiling/matmul/tiling_gen.py`](../../../scripts/tiling/matmul/tiling_gen.py) | Python 单文件，含 `TilingSwat` / `TilingAFullLoad`；Ascend950 默认平台；覆盖 mxfp4 SWAT / A-Full-Load |

### 9.5 性能优化设计文档（实施细节，跨货架引用）

各分支 / 增强的 Kernel 实施、L1 布局、事件同步等架构细节存放于 [`ascendc-performance-best-practices/reference/matmul/`](../../../ascendc-performance-best-practices/reference/matmul/) 货架（如 `streamk_design.md`、`fullload_design.md`、`scale_coalescing_design.md`、`mte2_preload_design.md`）。本货架的 `*_tiling.md` **仅含 Tiling 侧门禁与字段差量**，实施问题一律转引该货架，避免重复维护。

> **生成器脚本的定位**：[`../../../scripts/tiling/matmul/tiling_gen.py`](../../../scripts/tiling/matmul/tiling_gen.py) 仅作为本族某些子路径（mxfp4 SWAT / A-Full-Load）的**参考实现**，用作「双盲对照」。其他子路径（B-Full-Load / StreamK / 各类 Δ 投影）一律按上表对应文档手工推导；如需机械化，可现场写小程序复用该脚本头部的 `TilingData` dataclass 与平台常量，**不替代**对本文档与链出正文的解释链。

---

## 10. 建模阶段补充契约（与 task-prompts Step 2 对齐，不重复 §5–§8 门禁条文）

本节只写 **§5–§8 决策树正文未单独强调**、但建模报告仍须闭环的要点；**具体公式、阈值、字段语义**一律以链出的 `*_tiling.md`、[`tiling-fields.md`](tiling-fields.md) 与上文 **§1 步骤 4** 所列四节报告结构为准。

| 要点 | 要求 |
|------|------|
| StreamK 双轨对照 | 见 **§5** Step 1 走 StreamK 时的「SWAT 基线 + StreamK」双份 TilingData；NO 分支只需单轨 |
| 报告 §3 逐层证据 | 按 Step 0–4 逐层给出门禁通过/未通过及**可核算证据**（编号、代入值、字节数等），禁止只写「通过」 |
| 策略适用性汇总 | 在 §3 末或 §4 前用一段话汇总：当前落在 SWAT / A-Full-Load / B-Full-Load / StreamK（SK 或 DP+SK）哪条主路径；增强层 1、2 是否叠加；互斥关系见 **§3** 概览下「互斥/叠加规则」 |
| `stepK` / `depth` 因果链 | 默认分支（SWAT / 全载前后 Host 推导）须说明 depth 搜索 → `stepKa`/`stepKb`/`stepK` 的推导链及 **2 的幂**约束来源（见对应 `<v>.md` Host 推导段，勿只给终值） |
| StreamK 关键链 | `skSingleCoreK`、`tailInfo.kCnt`、`kL1`（含与 `STEPKA_THRESHOLD` 的关系）、workspace 字节数须逐条可追溯至 `streamk_tiling.md §3` |
| 全载关键链 | 五条门禁逐条数值结论；若切换全载：`isAFullLoad`/`isBFullLoad` **互斥**与小侧择优、全载侧 `stepK = CeilDiv(K, baseK)`、`scaleFactor_side = 1`、全载侧 `mTailTile`/`nTailTile` 强制 1（见 `fullload_tiling.md`） |
| 增强层 1 | 若启用：`scaleL1BufferNum` **搜索轨迹**（如 16→8 因 L1 回退）、`scaleKL1` 重赋值、`nBufferNum` 是否从 4 回退到 2 |
| 增强层 2 | 若启用：显式 `Kernel 调度标志：enableMte2Preload = true`、命中证据对应 **§8** 门禁编号；**声明 TilingData 数值字段与上游分支完全一致（零改动）** |

---

> **自检清单**：通用项：算子类别已在 Tiling 索引中确认、类内文档顺序已读、变体结论明确、决策树各步有具体证据、报告四节完整、预算无溢出、含 kernel 流程与未知投影的 Δ 标注、无法完成时不编造。matmul 族逐字段、互斥与决策树各步族内勾选项以 [`tiling-fields.md`](tiling-fields.md) **§9**、**本表 §10** 与 Step 0–4、各族 `*_tiling.md` 门禁为准。
