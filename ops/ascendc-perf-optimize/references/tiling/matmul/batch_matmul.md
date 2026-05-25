# 变体覆盖：batch_matmul（带 batch 维的 matmul）

> **使用方式**：本文件是 [Step 0 变体路由](analysis.md#step-0变体路由决定字段集与覆盖文档)的 batch_matmul 分支落地文档。读取顺序：本文件 → [analysis.md](analysis.md) Step 1–4 → [tiling-fields.md](tiling-fields.md)。

---

## 1. 适用场景

```text
A: (B, M, K)  ×  B: (B, K, N)  →  C: (B, M, N)
```

- **数据形态**：A、B 共享同一 dtype 体系（FP16/BF16 走 a16w16 子路径；FP4/FP8 走 mxfp4/8 子路径）
- **batch 维**：`B` 个独立的 (M, K) × (K, N)，**不在 K 上累加**（区别于 dot/einsum）
- **常见 dtype 组合**：
  - **a16w16-bmm**：FP16 × FP16 → FP16
  - **mxfp4-bmm**：FP4 × FP4 + Scale → BF16
  - **mxfp8-bmm**：FP8 × FP8 + Scale → BF16

> batch_matmul 与单 matmul 的本质区别只有一个：**多核切分需在 `B × mCnt × nCnt` 上做**。其余字段集与单 matmul 完全一致，可直接复用 [a16w16.md](a16w16.md) 或 [mxfp4_with_scale.md](mxfp4_with_scale.md) 的 Scale 维度建模。

---

## 2. 多核切分模型（batch_matmul 专属）

### 2.1 决策树

```text
totalTiles = B × mCnt × nCnt
            = batchNum × CeilDiv(M, baseM) × CeilDiv(N, baseN)
    │
    ├─ totalTiles ≥ aicNum    →  跨 batch + (M, N) 同时切，aic 全占
    │   └─ 优先按 batch 维分核（保证 batch 独立性 ⇒ 不需要跨核同步）
    │       singleCoreBatch = CeilDiv(B, batchAxisCoreNum)
    │       剩余核继续切 (M, N) 平面
    │
    ├─ B × mCnt × nCnt < aicNum  →  通过 batch 维 broadcast 到所有核
    │   └─ 退化策略：以单 batch 为粒度复制到所有核，每核处理 (M', N')
    │       singleCoreBatch = 1，每核独立完成 1 个 batch 的部分 (M, N) 区块
    │
    └─ batchNum > aicNum       →  纯 batch 切分（M, N 各 1 核内完成）
        usedCoreNum = aicNum
        每核负责 CeilDiv(B, aicNum) 个 batch（M, N 不切）
```

### 2.2 batchAxisCoreNum 选取启发

```text
若 mCnt × nCnt = 1（M, N 都很小）：batchAxisCoreNum = aicNum
若 mCnt × nCnt ≥ aicNum：batchAxisCoreNum = 1（batch 维不参与切核）
否则：batchAxisCoreNum = floor(aicNum / (mCnt × nCnt))，取 ≤ B 的最大整除值
```

> **注意**：batch_matmul **不进入 [Step 1 StreamK](analysis.md#step-1分支层streamk-vs-默认) 的 SK 模式**——SK 要求 `mCnt·nCnt ≤ aicNum/2`，但 batch_matmul 的 batch 维已贡献了大部分并行；StreamK 的 K 切核与 batch 切核冲突。**StreamK 在 batch_matmul 下默认不启用**，除非 `B = 1` 退化为单 matmul。

---

## 3. 字段集（在所属子路径基础上 +2 字段）

```diff
  // 通用基础字段：m, n, k, baseM, baseN, baseK, usedCoreNum, dbL0c …
  // K 维流水字段：stepKa, stepKb, kL1, depthA1/B1, nBufferNum
  // 尾块字段：mTailTile, nTailTile, mBaseTailSplitCnt, nBaseTailSplitCnt
  // Scale 字段（仅 mxfp4/8）：scaleFactorA/B, scaleKL1, [scaleL1BufferNum, scaleBufferNum]
+ uint32_t batchNum;            // batch 总数 = B
+ uint32_t singleCoreBatch;     // 单核处理的 batch 数 = CeilDiv(B, batchAxisCoreNum)，或 1（broadcast 退化）
+ uint32_t batchAxisCoreNum;    // 沿 batch 维分到的核数 (RunInfo 内部，可不下发)
```

> **batch 维度对其它字段的影响**：
> - `usedCoreNum = batchAxisCoreNum × min(mCnt × nCnt, aicNum / batchAxisCoreNum)`
> - 其余字段的推导**逐 batch 独立完成**，因此与 [a16w16.md](a16w16.md) / [mxfp4_with_scale.md](mxfp4_with_scale.md) 的字段公式完全一致

---

## 4. 决策树落地（覆盖 analysis.md 五步）

| 步骤 | batch_matmul 落地建议 |
|------|---------------------|
| **Step 0 变体识别** | 输入张量 rank=3 ∧ 第 0 维相同 ∧ 后两维构成 matmul ⇒ 命中本变体 |
| **Step 0 子路径选择** | 根据 dtype 进一步选 a16w16 / mxfp4 / mxfp8 子路径，**字段集 = 子路径字段集 ∪ §3 batch 字段** |
| **Step 1 StreamK** | **默认不启用**（除非 `B=1`）；写入自检报告"batch ≥ 2，StreamK 与 batch 切核冲突" |
| **Step 2 Full-Load** | 按 [fullload_tiling.md §1](fullload_tiling.md) 五条门禁；**注意 `Bytes_side` 计算时不包含 batch 维**（每核一次只处理一个 batch 的 baseM × baseK）|
| **Step 3 Scale Coalescing** | 仅含 Scale 子路径（mxfp4/8）进入；规则与 [mxfp4_with_scale.md §3.4](mxfp4_with_scale.md#34-scale-合并载入step-3) 一致 |
| **Step 4 MTE2 Preload** | 按 [mte2_preload_tiling.md §1](mte2_preload_tiling.md) 四条门禁；通过则 `enableMte2Preload=true` |

---

## 5. 自检清单（batch_matmul 专项）

- [ ] `B`、`M`、`N`、`K` 已分别记录；`B=1` 退化场景已声明改走单 matmul 路径
- [ ] `batchAxisCoreNum` / `singleCoreBatch` / `usedCoreNum` 三者关系已校验：`usedCoreNum ≤ batchAxisCoreNum × ceil(M, baseM) × ceil(N, baseN)`
- [ ] Step 1 StreamK 默认不启用的声明已写入（除非 B=1）
- [ ] §2.1 决策树三条分支（`≥aicNum` / `<aicNum` broadcast / `batchNum > aicNum`）已逐条判定
- [ ] 子路径（a16w16 / mxfp4 / mxfp8）的所有自检项已执行（参 [a16w16.md §6](a16w16.md#6-自检清单a16w16-专项) / [mxfp4_with_scale.md §5](mxfp4_with_scale.md#5-自检清单mxfp4mxfp8-专项)）

---

## 6. 与单 matmul 的差异速查表

| 维度 | 单 matmul | batch_matmul |
|------|-----------|-------------|
| 多核切分主轴 | (M, N) | (B, M, N) |
| StreamK 启用 | 按 [streamk §1](streamk_tiling.md) 门禁判断 | 默认不启用（除 B=1） |
| Bytes_side（Step 2） | `baseM·Align(K, c0)·dtype + scale` | 同左（**不乘以 batch**）|
| TilingData 增量 | — | `batchNum`、`singleCoreBatch` |
| Workspace（StreamK 退化时除外）| 0 | 0 |
