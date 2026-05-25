# batch_matmul — SWAT 流式基线 Tiling

> (B, M, K) × (B, K, N) → (B, M, N)。与单 matmul 的本质区别只有一个：**多核切分在 B × M × N 三维上做**。
>
> batch 维度的含义是 B 个独立的矩阵乘。它们不共享数据、不需要跨 batch 归约。因此 batch 维度天然适合并行 —— 不同 batch 可以分给不同核，互不干扰。这比 M×N 二维切分的并行更"干净"（无跨核同步需求）。
>
> 其余字段集和 K 轴流水与单 matmul 完全一致，按 dtype 子路径复用 [a16w16](../a16w16/swat.md) 或 [mxfp4](../mxfp4/swat.md)。

---

## 1. 适用场景

```
A: (B, M, K) × B: (B, K, N) → C: (B, M, N)
```

按 dtype 选择子路径：

| 子路径 | dtype | Scale | 参考 SWAT |
|--------|-------|-------|----------|
| a16w16-bmm | FP16/BF16 | 无 | [a16w16](../a16w16/swat.md) |
| mxfp4-bmm | FP4 + Scale | per-group=32 | [mxfp4](../mxfp4/swat.md) |
| mxfp8-bmm | FP8 + Scale | per-group=32 | [mxfp4](../mxfp4/swat.md) |

---

## 2. 多核切分模型（batch_matmul 专属）

多核切分需要综合考虑 B、M、N 三个方向。决策树按 totalTiles（三维总块数）与 aicNum 的关系分三条路径。

**路径一：totalTiles ≥ aicNum**。这是最常见的情况。优先沿 batch 维分核，因为 batch 维的独立性意味着不需要跨核同步。batchAxisCoreNum 决定了多少核用于 batch 方向，剩下的核在 (M, N) 平面上细分。

**路径二：totalTiles < aicNum**。三维 tile 数加起来都不够核数。退化策略是以单 batch 为粒度，复制到所有核 —— 每个核处理完整 batch 的一部分 (M, N) 区块。这实际上是把多核并行从 batch 维退化回了 M×N 二维。

**路径三：B > aicNum**。batch 数量远超核数。纯 batch 切分，每个核处理 CeilDiv(B, aicNum) 个完整 batch（M, N 不切）。

```
totalTiles = B × mCnt × nCnt
           = batchNum × CeilDiv(M, baseM) × CeilDiv(N, baseN)

决策树:
  ├─ totalTiles ≥ aicNum
  │   优先按 batch 维分核（保证 batch 独立性 → 不需要跨核同步）
  │   singleCoreBatch = CeilDiv(B, batchAxisCoreNum)
  │   剩余核继续切 (M, N) 平面
  │
  ├─ totalTiles < aicNum
  │   退化: 以单 batch 为粒度复制到所有核
  │   singleCoreBatch = 1，每核处理 (M, N) 的部分区块
  │
  └─ B > aicNum
      纯 batch 切分 (M, N 各 1 核内完成)
      usedCoreNum = aicNum
      每核负责 CeilDiv(B, aicNum) 个 batch
```

### batchAxisCoreNum 选取启发

batch 维和 (M, N) 维之间的核数分配是一个启发式决策：如果 (M, N) 方向本身就有很多 tile（mCnt×nCnt ≥ aicNum），说明 MN 方向自己就能用满核，batch 维就不需要参与切核；反之如果 MN 方向 tile 很少，batch 维应该多分配核。

```
若 mCnt × nCnt = 1 (M, N 都很小): batchAxisCoreNum = aicNum   # 全靠 batch 维并行
若 mCnt × nCnt ≥ aicNum:          batchAxisCoreNum = 1        # MN 维自己够用
否则: batchAxisCoreNum = floor(aicNum / (mCnt × nCnt))       # 综合考虑
       取 ≤ B 的最大整除值
```

---

## 3. 字段集（子路径字段 + batch 专属）

batch 专属字段只有两个，其余全部继承自 dtype 子路径。

```diff
  子路径字段 (同 a16w16 或 mxfp4)
+ uint32_t batchNum             # B，batch 总数
+ uint32_t singleCoreBatch      # 单核处理的 batch 数
+ uint32_t batchAxisCoreNum     # batch 维分到的核数 (RunInfo，可不下发)
```

> `usedCoreNum = batchAxisCoreNum × min(mCnt × nCnt, aicNum / batchAxisCoreNum)`
> 其余字段逐 batch 独立完成，与单 matmul 公式一致。每个 batch 的 K 轴迭代、Scale 分配等流程完全独立。

---

## 4. 与单 matmul 差异速查

| 维度 | 单 matmul | batch_matmul |
|------|-----------|-------------|
| 多核主轴 | (M, N) | (B, M, N)，优先 batch |
| Bytes_side | `baseM·Align(K,c0)·dtype` | 同左（按单 batch 计算，**不乘 B**） |
| TilingData 增量 | — | `batchNum`, `singleCoreBatch` |
| 核间同步 | 无 | batch 维切分无同步，MN 维同单 matmul |
