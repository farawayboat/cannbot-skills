# matmul_a16w16 — StreamK Tiling

> K 轴切分给多核并行，突破 MN 欠并行瓶颈。
>
> StreamK 解决的是一个特定的瓶颈场景：当 M 和 N 都很小（比如 M=512, N=512），但 K 很长（比如 K=16384）时，SWAT 的 M×N 二维切分只能产生很少的 tile（比如 2×2=4 个），大量 AI Core 闲置。StreamK 把 K 轴也切出来分给多核，让原来闲着的核参与并行，每个核处理一段 K，最后做一次跨核 partial sum 归约。

---

## 1. 门禁条件

StreamK 有两种子模式，根据 Shape 自动选择。

**SK（纯 Stream-K）** 适用于 MN tile 数严重不足的场景。mCnt×nCnt ≤ aicNum/2 意味着即使把 M 和 N 所有 tile 分给不同核，也只能占到不到一半的核。此时把 K 切成 kCnt 段，每段分给一个核。

**DP+SK（Data Parallel + Stream-K 混合）** 适用于一个更微妙的场景：M 和 N 维度本身能提供足够的并行度（mCnt×nCnt ≥ aicNum），但总 tile 数不能被 aicNum 整除，导致最后一轮只有少数核在忙。此时稳态轮走纯 DP（每核独立处理完整 K），只有末轮 tailMNCnt 个 tile 沿 K 切分以避免核闲置。

| 子模式 | 判定条件 | 含义 |
|--------|---------|------|
| **SK (纯 Stream-K)** | `Align(K, 256) ≥ max(8192, aicNum×256) / sizeof(FP16)` 且 `mCnt×nCnt ≤ aicNum/2` | MN 欠并行 + K 足够长 |
| **DP+SK** | `M%256==0 ∧ N%256==0` ∧ `K ≥ max(8192, aicNum×128) / sizeof(FP16)` ∧ `mCnt×nCnt ≥ aicNum` ∧ `(mCnt×nCnt) % aicNum ∈ (0, aicNum/2]` | 稳态 DP，仅末轮切 K |

K 阈值 `max(8192, aicNum×256)` 的存在是因为：如果 K 太短，切分后每段太短，分段带来的跨核同步开销会超过并行收益。FP16 下 sizeof=2B，所以阈值除以 2。

> `mCnt = CeilDiv(M, 256)`, `nCnt = CeilDiv(N, 256)`

---

## 2. Host Tiling 完整函数链

StreamK 的函数链与 SWAT 完全不同。它跳过了 SWAT 的边缘合并和尾块拆分（关闭机制 B），取而代之的是一套专门处理 K 轴切分的逻辑。

```
DoOpTiling():
  ├── IsCapable()                # §1 门禁，判断走 SK 还是 DP+SK
  ├── ResetBase()                # 设置基础常量：baseM=baseN=256
  ├── FormulateBasicBlock()      # §2.1 确定每个核处理多长 K 段
  ├── CalBaseK()                 # §2.2 根据 L0A 容量约束 baseK
  ├── CalL1Tiling()              # §2.3 确定 depth 和 stepK
  ├── AdjustL1Tiling()           # §2.4 对称化修正 + hasBias 特殊处理
  └── BuildTilingData()          # §2.5 组装最终字段
```

### 2.1 `FormulateBasicBlock` — 确定 K 段长度

这是 StreamK 最核心的一步：决定 K 轴切成几段（kCnt）、每段多长（singleCoreK）。

**SK 子模式**下，先看 M 和 N 方向的 tile 数（mCnt, nCnt）。如果某个方向在 aicNum/3 到 aicNum/2 之间，就把这个维度扩展到 aicNum/2，尽量利用更多核。然后 baseM 和 baseN 可以在 16 粒度上扩展（不强制 256），因为 SK 下 M 和 N 方向不需要那么大的块来保证并行度。

**DP+SK 子模式**下，baseM=baseN 严格 256。只处理尾轮：totalMNCnt % aicNum 个 tile 走 SK，其余的稳态 tile 走纯 DP（每核独立完成全部 K）。

```
mCnt = CeilDiv(M, 256), nCnt = CeilDiv(N, 256)
totalMNCnt = mCnt × nCnt

if totalMNCnt ≤ aicNum/2:                     # SK 子模式
    if mCnt ∈ (aicNum/3, aicNum/2): mCnt = aicNum/2   # 扩展半活跃维
    if nCnt ∈ (aicNum/3, aicNum/2): nCnt = aicNum/2
    totalMNCnt = mCnt × nCnt
    baseM = Align(CeilDiv(M, mCnt), 16)        # SK 下可不等于 256
    baseN = Align(CeilDiv(N, nCnt), 16)
    tailInfo.kCnt = aicNum / totalMNCnt        # K 切成多少段
    singleCoreK   = CeilDiv(K, tailInfo.kCnt)  # 每段 K 长度
else:                                          # DP+SK 子模式
    tailInfo.kCnt = aicNum / (totalMNCnt % aicNum)
    skSingleCoreK = CeilDiv(K, tailInfo.kCnt)
    tailInfo.kCnt = CeilDiv(K, skSingleCoreK)  # 反求对齐后的 kCnt
    singleCoreK   = skSingleCoreK
```

### 2.2 `CalBaseK` — L0A 容量约束

与 SWAT 类似，baseK 不能超过 L0A 能容纳的上限。但 StreamK 下因为 singleCoreK 是分段后的 K 长度，baseK 还受 singleCoreK 约束 —— 如果 K 段本身很短，baseK 不能超过它。

对齐值的选择取决于是否有转置：非转置时对齐到 128/sizeof（即 64），保证 cacheline 友好。

```
baseKAlignValue = (!isATrans || isBTrans) ? 128/sizeof(FP16)=64 : 16
kValueMax = FloorAlign(l0aSize / DB_SIZE(=2) / sizeof(FP16) / max(baseM, baseN),
                       baseKAlignValue)
baseK = min(singleCoreK, kValueMax)

典型 FP16 / baseM=baseN=256: baseK = 64
```

### 2.3 `CalL1Tiling` — depth 和 stepK

与 SWAT 的对称深度搜索不同，StreamK 从 L1 容量等分开始计算 depth，然后逐步降半调整。

降半策略：M 侧数据更小则优先给 B 降半（保留 A 的更大 depth），反之亦然。这是启发式的——优先给数据量小的那一侧保留深度，减少整体 MTE2 搬移次数。

严格 256 对齐的封顶逻辑：当 baseM=baseN=256 且 singleCoreK ≤ 256 时，说明 K 段本身很短，此时 stepKa 和 stepKb 封顶为 2，避免过度分段。

互为倍数对齐确保 A/B 的 stepK 是整数倍关系，保证流水线上的 pingpong 节奏一致。

```
depthA1 = l1Size / 2 / baseM / baseK / 2B
depthB1 = l1Size / 2 / baseN / baseK / 2B

# 超 L1 预算时降半
if (depthA1×baseM + depthB1×baseN) × baseK × 2B > l1Size - reserveBT:
    if baseM ≤ baseN: depthA1 = max(depthA1/2, 1)   # M 小，保留 A depth
    else:             depthB1 = max(depthB1/2, 1)   # N 小，保留 B depth

stepKa = max(depthA1 / 2, 1)
stepKb = max(depthB1 / 2, 1)

# 严格 256 对齐时封顶
if baseM==baseN==256 and M%16==N%16==K%16==0 and singleCoreK ≤ 256:
    stepKa = min(stepKa, 2); stepKb = min(stepKb, 2)

# 互为倍数对齐：保证 A/B 流水节奏一致
if stepKa ≥ stepKb: stepKa = (stepKa/stepKb) × stepKb
else:               stepKb = (stepKb/stepKa) × stepKa

depthA1 = stepKa × 2; depthB1 = stepKb × 2
```

### 2.4 `AdjustL1Tiling`

两步修正。第一步对称化：当 M=N 但 B 的 depth 恰为 A 的两倍时，互换使两者平衡 —— 避免一侧过深导致另一侧成为瓶颈。第二步 hasBias 特殊处理：DP+SK 非整数倍场景下如果还有 bias，强制 stepKa=stepKb=3，这是一个经验值，突破 2 的幂约束。

```
if baseM==baseN and depthB1 == 2×depthA1:        # 对称化
    depthA1 ×= 2; depthB1 /= 2
    stepKa = depthA1/2; stepKb = depthB1/2

if totalMNCnt > aicNum and hasBias:              # 极少见: DP+SK + bias
    stepKa = stepKb = 3                           # ★ 突破 2 的幂，特殊例外
```

### 2.5 `BuildTilingData`

最后组装，有四个关键约束与 SWAT 不同：

1. **STEPKA_THRESHOLD=4**：这是 StreamK 最关键的截断常数。stepK 即使推导出更大的值（比如 8），最终也只取 4。限制 kL1 大小的目的是防止单个 SK 段的 L1 覆盖过大，挤占 pingpong 空间。
2. **l1BufferNum=2 固定**：StreamK 当前不支持 4 缓冲。
3. **l0cDB=1 固定**：每个 K 段独立初始化 L0C，不能复用上一段的数据。
4. **关闭 SWAT 机制 B**：边缘合并和尾块拆分的字段全部清零。

```
skSingleCoreK = singleCoreK
mL1 = min(Align(M, 16), baseM); nL1 = min(Align(N, 16), baseN)

stepK_eff = min(stepKa, stepKb, STEPKA_THRESHOLD=4)  # ★ 关键上限
kL1 = baseK × stepK_eff

mTailCnt = tailInfo.mCnt; nTailCnt = tailInfo.nCnt
usedCoreNum = aicNum          # 拉满所有核
l1BufferNum = 2               # 固定
l0cDB = 1                     # 固定 (每段独立初始化 L0C)
mBaseTailSplitCnt = nBaseTailSplitCnt = 1   # 关闭 SWAT 机制 B
mTailMain = nTailMain = 0
```

### 2.6 Workspace

StreamK 需要 Workspace，这是它和 SWAT 的一个关键区别。因为不同核处理 K 的不同段，最终需要把各核的部分和 (partial sum) 归约到一起。Workspace 分为两部分：partial sum 存储区和跨核通信区。

```
GetWorkSpace() = aicNum × 256² × sizeof(FP32)    # 部分和区
               + RPC_WORKSIZE × MB_SIZE           # 跨核通信区
```

---

## 3. 字段差量（相对 SWAT 基线）

StreamK 的字段集与 SWAT 有显著差异。理解这些差异背后的原因：

- **skSingleCoreK**：StreamK 独有的核心字段，表示每个核处理的 K 段长度。SWAT 中没有这个概念（K 在核内迭代完成）。
- **kL1 有 4 截断**：StreamK 的 kL1 上限受 STEPKA_THRESHOLD 控制，避免单段过大。
- **l1BufferNum=2, l0cDB=1**：StreamK 的硬件约束，每段独立初始化。
- **关闭机制 B**：边缘合并和尾块字段全部清零或置 1，因为 K 切分后这些优化不再适用。

| 字段 | StreamK | SWAT |
|------|---------|------|
| `skSingleCoreK` | §2.1 推导 | **不存在** |
| `tailInfo.kCnt` | K 方向分段数 | **不存在** |
| `kL1` | `baseK × min(stepKa, stepKb, 4)` | 无 4 截断 |
| `l1BufferNum` | **2** 固定 | 2 或 4 |
| `l0cDB` | **1** 固定 | 1 或 2 |
| `usedCoreNum` | **aicNum** 固定 | 可 < aicNum |
| `mBaseTailSplitCnt/nBaseTailSplitCnt` | **1** 固定 | SWAT 机制 B 搜索 |
| `mTailMain/nTailMain` | **0** 固定 | SWAT 边缘合并产出 |
| `baseM/baseN` | SK 下 16 对齐扩展; DP+SK 下严格 256 | SWAT 自由搜索 |

---

## 4. 探索约束

StreamK 的约束比 SWAT 更严格，主要是因为 K 切分引入了额外的对齐要求和 Workspace 需求。

| 项 | 约束 |
|----|------|
| L0A | `baseK ≤ FloorAlign(l0aSize/4/max(baseM,baseN), 64)` |
| L1 | `(depthA1×baseM + depthB1×baseN) × baseK × 2B ≤ l1Size - reserveBT` |
| L0C | 强制 `dbL0c = 1`（每段独立初始化） |
| STEPKA_THRESHOLD | ≤ 4（防止 kL1 过大） |
| MN 对齐 | SK: ≥ 16; DP+SK: 严格 256 |
| Workspace | `aicNum × 256² × 4B + RPC_WORKSIZE × MB_SIZE` |

---

## 5. 典型示例 (FP16, aicNum=24)

### M=512, N=512, K=16384 → SK

典型的 SK 场景：M 和 N 都是 512，只有 4 个 tile，但有 24 个核。不加 StreamK 的话 20 个核闲置。

```
mCnt=2, nCnt=2, totalMNCnt=4 ≤ 12 → SK 子模式
tailInfo.kCnt = 24/4 = 6            # 每个 MN tile 沿 K 切 6 段
skSingleCoreK = ceil(16384/6) = 2732  # 每段约 2732
baseM=256, baseN=256, baseK=64       # FP16 下 L0A 约束得 64
depthA1≈8, stepKa=min(4,4)=4        # STEPKA_THRESHOLD 截断
kL1=64×4=256

TilingData:
  skSingleCoreK=2732, kL1=256, usedCoreNum=24,
  l1BufferNum=2, l0cDB=1

Workspace: 24 × 256² × 4 + RPC ≈ 6.3 MB
```

### M=2560, N=2560, K=8192 → DP+SK

DP+SK 场景。100 个 tile 对 24 核，除最后一轮外都是满负荷 DP。

```
mCnt=10, nCnt=10, totalMNCnt=100
100%24=4, 4 ≤ 12 → DP+SK
tailInfo.kCnt = 24/4 = 6            # 末轮 4 个 tile 切 6 段
skSingleCoreK = ceil(8192/6) = 1366  # 仅末轮 4 tile 用这个值
稳态 96 tile 走纯 DP (singleCoreK = K = 8192，不需要切 K)
```

---

## 6. 与 SWAT 的关键差异

| 维度 | SWAT | StreamK |
|------|------|---------|
| K 轴归属 | 核内迭代（每个核自己沿 K 滚动） | 切分给多核（每个核处理一段 K） |
| 核间通信 | 无 | 有 (partial sum reduce 跨核归约) |
| Workspace | 不需要 | 需要（部分和 + 通信缓冲区） |
| 适用条件 | 通用，所有 Shape | 仅长 K + 少 MN tile |
| FullLoad 兼容 | ✅ | ❌（K 已切散，驻留失效） |
| baseM/baseN | 搜索最优 | SK 可 <256; DP+SK 严格 256 |
