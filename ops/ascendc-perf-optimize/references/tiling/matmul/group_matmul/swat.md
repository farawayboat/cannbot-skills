# group_matmul — SWAT 流式基线 Tiling

> g groups of (M_i, K, N)。各 group 共享 K 和 N，但 M_i 可以不相等。**不存在跨 group 归约** —— 每个 group 独立完成自己的矩阵乘。
>
> group_matmul 常用于 MoE（Mixture of Experts）场景：每个 expert 的权重矩阵和输入做矩阵乘，g 就是 expert 数量。不同 expert 处理的 token 数量（M_i）不同，所以 M_i 是不等长的。

---

## 1. 适用场景

```
A = concat([A_0, ..., A_{g-1}], dim=0)  shape: (ΣM_i, K)
B = stack([B_0, ..., B_{g-1}], dim=0)   shape: (g, K, N) or (g, N, K)
C = concat([C_0, ..., C_{g-1}], dim=0)  shape: (ΣM_i, N)
groupListGm: (g,) 累积 M 索引
```

---

## 2. 子变体路由

group_matmul 根据 B 矩阵的量化方式和 M_i 的大小分布，分为 split-M 和 split-N 两条路径。

**split-M** 沿累积 M 方向切核。每个核负责一段连续的 M 区间（可能跨多个 group）。适用于 M_i 较大（≥ baseM×2）、A 和 B 都量化的场景。

**split-N** 沿 N 方向切核，把 N 切成 mainBlock + tail 的三段结构。适用于 M_i 很小但 N 很大的 weight-quant 场景（如 MoE 推理时 A=BF16、B 是量化权重）。

```
group_matmul
  ├─ split-M（按累积 M 切核）
  │   ├─ quant_grouped_matmul_mx (FP4/FP8 + per-group scale)
  │   └─ a16w16 grouped (FP16, 待扩展)
  └─ split-N（按 N 维 resplit）
      └─ weight_quant_grouped_matmul (A=BF16, B=FP8/FP4 weight-quant)
```

**选型规则**:

| 条件 | split-M | split-N |
|------|:------:|:------:|
| M_i 较大 (≥ baseM×2)，核间负载容易均衡 | ✅ | |
| M_i 很小，N 方向大 | | ✅ |
| weight-quant (A=BF16 无 scale, B=mxfp 有 scale) | | ✅ |
| 全量对称量化 (A/B 均为 mxfp) | ✅ | |

---

## 3. split-M 路径详解

split-M 是量化 group_matmul 的主路径。它的核心挑战是 M_i 不等 —— 不同 group 的 M 方向长度不同，需要 groupListGm（累积 M 索引）来定位每个 group 在 A 中的起止位置。

### 3.1 字段集

相比单 matmul，split-M 的字段集有两个关键变化：
1. **kL1 拆分为 kAL1/kBL1**：因为 stepKa 可能 ≠ stepKb，A 和 B 的 K 覆盖范围不再一致，所以不能共用一个 kL1。
2. **不下发 nBufferNum 和尾块字段**：group 场景下 pingpong 深度由 Kernel 编译期常量控制；尾块由 Kernel 端按 groupListGm 动态推导，不需要 Host 下发。

```cpp
struct QuantGroupedMatmulMxTilingData {
    uint32_t groupNum;           // g
    uint32_t m, n, k;
    uint32_t baseM, baseN, baseK;
    uint32_t kAL1, kBL1;         // 替代 kL1: A/B 各自 L1 K 覆盖
    uint32_t scaleKAL1, scaleKBL1; // 替代 scaleKL1
    uint32_t usedCoreNum;
    uint8_t  dbL0C;
};
```

### 3.2 关键推导

推导流程与 [mxfp4 SWAT](../mxfp4/swat.md) 的核心一致，差异在：
- Scale 计算含 alignedGroups 二次对齐（对 MX_GROUP_SIZE 和 MX_MULTI_SIZE 两层对齐）
- 最终写出 kAL1/kBL1 替代 kL1，scaleKAL1/scaleKBL1 替代 scaleKL1

```python
baseM = Align(min(m, 256), CUBE_BLOCK)
baseN = Align(min(n, 256), CUBE_BLOCK)
baseK = Align(min(k, 256 if FP4 else 128), MX_DIVISOR_SIZE)

# Scale 计算需要 alignedGroups 二次对齐
alignedGroups = Align(CeilDiv(baseK, MX_GROUP_SIZE), MX_MULTI_SIZE)
baseScaleASize = alignedGroups × baseM
baseScaleBSize = alignedGroups × baseN

# stepK 推导与单 matmul 相同
stepKa = (depthA1 == 1) ? 1 : depthA1 / DB_SIZE
stepKb = (depthB1 == 1) ? 1 : depthB1 / DB_SIZE
# 互为整数倍约束 + clamp(K / baseK)

# 拆分写出
kAL1 = Align(min(stepKa × baseK, K), MX_DIVISOR_SIZE)
kBL1 = Align(min(stepKb × baseK, K), MX_DIVISOR_SIZE)
scaleK = Align(min(max(factorA×stepKa, factorB×stepKb) × baseK, K), MX_DIVISOR_SIZE)
scaleKAL1 = scaleK
scaleKBL1 = scaleK
```

### 3.3 多核切分

核沿累积 M 方向分配，每核处理一段连续的 M 区间。Kernel 端根据 groupListGm 动态映射自己负责的 M 区间属于哪些 group。

```
usedCoreNum = max(1, aicNum)
沿 (累积 M, N) 平面切分
Kernel 端按 groupListGm 动态映射: 核 → group → (m_offset, m_len)
```

---

## 4. split-N 路径（weight_quant）

split-N 用于 weight-quant 场景：A 是 BF16（没有 scale），B 是 FP4/FP8（有 scale，但在 prologue 阶段就反量化了）。B 侧的 scale 对 Tiling 透明 —— 不暴露在 TilingData 中。

### 4.1 N 维三段切分

N 方向被切成 mainBlock + firstTail + secondTail 三段。这是一种经典的"均匀块 + 尾块拆分"策略，保证 N 方向的分块既高效（多数块都是满 256），又能精确覆盖所有元素（两段 tail 补齐余数）。

```
N → mainBlock + firstTail + secondTail

├─ n % (coreNum × 256) == 0
│   整除 → 只有 mainBlock，无 tail
│   mainBlockSize=256, firstTail/secondTail 不出现
│
├─ n > coreNum × 128
│   N 比较大 → mainBlock 占大头（256 饱和），tail 拆为两段
│   mainBlockSize=256, mainBlockCount = n/(c×256) - 1
│   tail 按 C0=32 对齐相邻
│
└─ n ≤ coreNum × 128
    N 比较小 → 没有满 256 的 mainBlock
    mainBlockCount=0
    按 taskNum = max(1, n/128) 分配
    firstTail/secondTail 按 32 对齐，相邻差 32
```

### 4.2 字段集

split-N 的字段集与 split-M 完全不同，它用 N 方向的三段切分替代了 baseM/baseN/baseK 体系。baseM 固定为 256 —— M 方向的切分完全由 Kernel 端根据 groupListGm 动态处理。

```cpp
struct WeightQuantGroupedMatmulTilingData {
    uint32_t groupNum;
    uint32_t coreNum;
    uint64_t kSize, nSize;
    uint8_t  cubeNumBlocksN;          // N 方向 Cube 并行块数
    uint32_t mainBlockSize;            // 典型 256
    uint64_t mainBlockCount;           // 跨核总主块数
    uint16_t firstTailBlockSize, firstTailBlockCount;
    uint16_t secondTailBlockSize, secondTailBlockCount;
    uint16_t baseM;                    // 固定 256
};
```
