# matmul_mxfp4/mxfp8 — SWAT 流式基线 Tiling

> MX 量化 + per-group Scale 变体。mxfp4 与 mxfp8 共享同一套 Tiling 流程，仅 dtype 字节宽度和 baseK 上限不同。
>
> 与 [a16w16 SWAT](../a16w16/swat.md) 共享核心推导框架，本文档记录 **Scale 维度的增量处理**。Scale 是 MX 量化引入的额外数据流 —— 每个 group（32 个 K 元素）配一个 scale 值，在反量化时使用。Scale 也需要从 GM 搬到 L1，占用额外的带宽和容量。

---

## 1. 适用场景

| 子变体 | A/B dtype | Scale | per-group |
|--------|----------|-------|-----------|
| mxfp4 | FP4 (0.5B) | UE8 (1B) | 32 |
| mxfp8 | FP8 (1B) | UE8 (1B) | 32 |

**mxfp4 vs mxfp8 差异**：两者仅差在数据类型的字节宽度。FP4 每个元素 0.5 字节，FP8 每个 1 字节。这影响了 baseK 上限（L0A 能装多少元素）和所有容量计算（Bytes_side 等）。

| 项目 | mxfp4 | mxfp8 |
|------|-------|-------|
| dtype_AB | 0.5B | 1B |
| baseK 上限 | 256 | 128 |
| Bytes_side | ×0.5 | ×1.0 |

---

## 2. 关键常量

同 [a16w16](../a16w16/swat.md#2-关键常量)，新增 Scale 专属常量：

| 常量 | 值 | 含义 |
|------|----|----|
| `MX_GROUP_SIZE` | 32 | 一个 scale 值覆盖 32 个连续 K 元素 |
| `MTE2_MIN_LOAD_SIZE` | 32768 | MTE2 单次最小高效搬移量 (32KB)，Scale 段至少这么大才能高效 |
| `SCALE_FACTOR_MAX` | 127 | Scale 复用因子上限，防止单次 Scale 搬移占比过高 |
| `TILING_MXFP_DIVISOR_SIZE` | 64 | Scale 计算中 K 方向的对齐粒度 |

---

## 3. 字段集（相对 a16w16 新增/修改）

mxfp4/mxfp8 的字段集比 a16w16 多了一套 Scale 相关的字段。注意 stepKa/stepKb 在 a16w16 中不下发给 Kernel（Kernel 用 kL1/baseK 还原），但在本变体中需要下发，因为 Scale 因子推导依赖它们。

| 字段 | 含义 | 出现条件 |
|------|------|---------|
| `stepKa`, `stepKb` | A/B K 步进 | SWAT（a16w16 不下发，本变体下发） |
| `depthA1`, `depthB1` | L1 缓冲深度 | RunInfo 中间态 |
| `scaleFactorA`, `scaleFactorB` | Scale 复用因子 | 全程 |
| `scaleKL1` | Scale 覆盖 K 范围 | 全程 |
| `nBufferNum` | L1 缓冲数 (4/2) | SWAT |

其余基础字段（`m`, `n`, `k`, `baseM`, `baseN`, `baseK`, `usedCoreNum` 等）同 a16w16。

---

## 4. Scale 维度建模

Scale 不是常规的计算数据，而是元数据 —— 它不参与 MatMul 计算本身，但在 Cube 反量化时需要读取。它的数据量虽小（约为数据量的 1/32），但小数据搬移的效率很低（MTE2 对小块的启动开销占比大），需要特殊处理。

### 4.1 Scale 几何

在一个 baseK 范围内，K 方向每 32 个元素配 1 个 scale。所以 ScaleA 的 K 维度是 K/32，M 维度与 A 相同。

```
A: (M, K), dtype = FP4(0.5B) 或 FP8(1B)
B: (K, N)
ScaleA: (M, K/32), dtype = UE8(1B)    # 每 32 个 K 元素共享 1 个 scale
ScaleB: (K/32, N), dtype = UE8(1B)
```

### 4.2 Scale 复用因子推导

Scale 复用因子（scaleFactor）控制 Scale 在 L1 中的驻留策略。类似于数据侧的 stepK，Scale 不需要一次覆盖全 K —— 它可以复用，在 K 轴迭代时只保留一段。

推导从"还剩多少 L1"开始：先算出 A/B 数据占用的 L1（depthA1 × baseASize + depthB1 × baseBSize），剩下的 L1 空间分配给 Scale。scaleInit 是双侧 Scale 平分剩余空间时的初始复用因子。

上限受 MTE2 最小高效搬移量约束：如果单段 Scale 太小（< 32KB），MTE2 搬移效率会骤降。所以 scaleFactorAMax = MTE2_MIN_LOAD_SIZE / baseScaleASize，保证每次搬移的 Scale 数据量至少 32KB。

```python
baseScaleASize = CeilDiv(baseK, MX_GROUP_SIZE) × baseM    # bytes
baseScaleBSize = CeilDiv(baseK, MX_GROUP_SIZE) × baseN

# 扣除数据后的剩余 L1
leftL1Size = L1_SIZE - (depthA1 × baseASize + depthB1 × baseBSize)
# 双侧平分剩余，得初始复用因子
scaleInit = leftL1Size / (max(depthA1, depthB1) × (baseScaleASize + baseScaleBSize))

# 上限：MTE2 最小高效搬运量 / 单段 Scale 大小
scaleFactorAMax = min(MTE2_MIN_LOAD_SIZE / baseScaleASize, SCALE_FACTOR_MAX)
scaleFactorBMax = min(MTE2_MIN_LOAD_SIZE / baseScaleBSize, SCALE_FACTOR_MAX)

# 夹紧到合理范围
scaleFactorA = clamp(CeilDiv(K, stepKa × baseK), SCALE_FACTOR_MIN, scaleFactorAMax)
scaleFactorB = clamp(CeilDiv(K, stepKb × baseK), SCALE_FACTOR_MIN, scaleFactorBMax)
```

### 4.3 scaleKL1 计算

scaleKL1 表示 Scale 在 L1 中一次覆盖的 K 范围。取 A 侧和 B 侧中覆盖范围较小的一方，因为两者必须同步消费。

```python
scaleKL1 = min(scaleFactorA × stepKa × baseK, scaleFactorB × stepKb × baseK)
```

---

## 5. SWAT 推导流程中的 Scale 差异

与 [a16w16 SWAT §3](../a16w16/swat.md#3-swat-完整推导流程) 的核心流程一致，以下三处需要纳入 Scale 的容量计算。

### 5.1 `_calc_basic_block()` 差异

baseK 的取值空间受 dtype 宽度影响。FP4 的 0.5B 在 L0A 中能放更多元素，所以 baseK 上限是 256；FP8 的 1B 只能到 128。实际 baseK 还要受 L0A 容量约束 —— L0A 放不下时取容量上限。

```
baseK ∈ {128 (FP8), 256 (FP4)}，受 L0A 容量反向限制
baseK = min(align(K, 256), l0aSize / (DB_SIZE × dtype_AB × max(baseM, baseN)))
```

### 5.2 `_calc_path_specific_l1()` 差异

这里的关键区别是 L1 预算中多了 Scale 的占用。计算深度搜索时，base_l1_size 不仅包含 A/B 数据，还包含对应的 Scale 数据。Scale 数据量虽小（约为数据的 1/32），但在 L1 紧张时不可忽略。

```
# 每块占用含 Scale:
base_a_size       = get_size_with_datatype(dtype_AB, baseM × baseK)
base_b_size       = get_size_with_datatype(dtype_AB, baseN × baseK)
base_scale_a_size = align(CeilDiv(baseK, MX_GROUP_SIZE), 2) × baseM
base_scale_b_size = align(CeilDiv(baseK, MX_GROUP_SIZE), 2) × baseN

# 对称深度搜索（与 a16w16 相同框架）
depth_init = _get_depth_a1b1(l1Size, base_l1_size)

# 深度确定后推导 Scale 因子
_cal_scale_factors():
    先用 scale_init 作为双侧公共因子
    若一侧的 factor 已经满足（覆盖全 K），另一侧占用剩余的 L1 空间
```

### 5.3 `_calculate_n_buffer_num()` 差异

计算 4 缓冲的总 L1 占用时，需要额外加上 Scale 的 pingpong 空间。B 侧 Scale 和 A 侧 Scale 各占 2 份（double buffer）。

```python
kl1 = min(stepKa, stepKb) × baseK
used  = get_size(dtype_AB, baseN × kl1) × 4             # B 数据 pingpong × 4
used += baseN × CeilDiv(scaleKL1, MX_GROUP_SIZE) × 2   # B Scale pingpong × 2
used += get_size(dtype_AB, baseM × kl1) × 4             # A 数据 pingpong × 4
used += baseM × CeilDiv(scaleKL1, MX_GROUP_SIZE) × 2   # A Scale pingpong × 2
nBufferNum = 4 if used < l1Size else 2
```

---

## 6. 端到端示例: M=1024, N=2048, K=256 (mxfp4, SWAT)

一个典型的均衡 Shape，M 和 N 都适中，K 较短。可以验证 Scale 推导和不触发任何特殊路径时的基线行为。

```
1. baseM=baseN=baseK=256（K=256 ≤ 上限 256，直接取满）
2. mBlockCnt=4, nBlockCnt=8, totalBlockCnt=32 = aicNum → 恰好满核，无需调整
3. M % 256 = 0 → 跳过边缘合并（整除，无尾块）
4. L0C 容量: 256×256×4B×2 = 524288 > l0cSize → dbL0c=1
5. 对称深度: K 很短，depthA1=depthB1=2 → stepKa=stepKb=1
6. Scale: K=256 很短，scaleFactorA=scaleFactorB=1（一次覆盖全K）
   scaleKL1 = min(1×1×256, 1×1×256) = 256
7. nBufferNum: 计算 4 缓冲占用 < l1Size → nBufferNum=4
8. usedCoreNum=32（满核）

最终 TilingData:
  baseM=256, baseN=256, baseK=256
  stepK=1, nBufferNum=4, dbL0c=1
  usedCoreNum=32, scaleKL1=256
  mTailTile=1, nTailTile=1
```

这个示例中 K 只有 256，Scale 完全不需要复用（一次载入覆盖全 K），是最简单的 SWAT 路径。
