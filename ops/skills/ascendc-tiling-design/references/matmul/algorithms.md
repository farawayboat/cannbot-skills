# MatMul Tiling 算法策略

## 优化指标

### 计算访存系数

$$
\frac{1}{baseM} + \frac{1}{baseN}
$$

值越小意味着 GM→L1 的搬运量越少，搬运耗时就越容易被计算掩盖。

### 负载均衡率

$$
\frac{平均计算量}{单核最大计算量}
$$

值域 (0, 1]，越接近 1 越好，表明多核负载越均衡。

### CubeBound 边界

$$
CubeBound = \frac{L2带宽}{算力} + \left(1 - \frac{L2带宽}{HBM带宽}\right) \times \frac{m + n}{m \times n}
$$

- 计算访存系数 ≤ CubeBound：**计算 Bound**，继续减小访存系数几乎无收益
- 计算访存系数 > CubeBound：**访存 Bound**，减小访存系数可使性能更趋近计算 Bound

### 优化目标

1. 首选：使算子达到多核计算 Bound
2. 次选（理论无法达到计算 Bound 时）：多核搬运耗时最小化

算子总耗时由执行时间最长的核决定，因此多核负载要尽量均衡。

---

## Basic 策略（6 步）

Basic 策略是保底策略（priority = 100），所有约束检查直接集成在 `GenerateCandidates()` 和 `DetermineKL1()` 中，不使用单独的校验方法。

### 步骤 1：确定 baseM、baseN 候选解集

#### 1.1 候选上界推导

baseM、baseN 的上界**必须先由 buffer 约束收紧**，禁止直接用输入 shape 遍历（否则大 shape 下双重循环组合爆炸）。

以 fp16（dtypeSize=2，mnAlignElems=64，baseK_min 见 1.2）为例：

- **L0A 约束**：`baseM * baseK_min * dtypeSize * 2 ≤ l0aSize`
  → `maxBaseM_L0A = l0aSize / (baseK_min * dtypeSize * 2)`
- **L0B 约束**：`baseK_min * baseN * dtypeSize * 2 ≤ l0bSize`
  → `maxBaseN_L0B = l0bSize / (baseK_min * dtypeSize * 2)`
- **L0C 约束**（L0C 固定 FP32）：
  → `maxBaseM_L0C = l0cSize / (bnStart * 4)`，`maxBaseN_L0C = l0cSize / (bmStart * 4)`
  其中 bmStart/bnStart 为实际最小 baseM/baseN（见 1.3）
- **Shape 约束**：`maxBaseM ≤ mAligned`，`maxBaseN ≤ nAligned`

最终取各约束最小值：
```
maxBaseM = min(maxBaseM_L0A, maxBaseM_L0C, mAligned)
maxBaseN = min(maxBaseN_L0B, maxBaseN_L0C, nAligned)
```

#### 1.2 baseK_min 的选取

`baseK_min` 用于推导 baseM/baseN 上界：

```
baseK_min = min(kAligned, 64)
```

- `kAligned`：输入 k 向上对齐到 16（`ceil(k/16)*16`）
- 64：baseK 过小会导致搬出时间超过计算时间，64 是经验下界

若 `kAligned < 64`，则 `baseK_min = kAligned`。

#### 1.3 候选遍历

baseM、baseN 遍历步长和起始值根据 shape 大小动态确定：

| 条件 | 步长 | 起始值 |
|------|------|--------|
| `mAligned ≥ mnAlignElems`（正常） | mnAlignElems | mnAlignElems |
| `mAligned < mnAlignElems`（小 shape） | mAligned | mAligned |

循环内仍需做 L0C 精确校验（上界是用最小 baseN 算的，实际 bm×bn 组合可能超限）。

### 步骤 2：评分选优

遍历候选解集，选择综合最优解。评分公式：

1. 将两个指标归一化到 [0, 1]（0 为最优）：
   - 计算访存系数：`normCM = (value - min) / range`（越小越优）
   - 负载均衡率（越大越优）：`normLB = (max - value) / range`
2. 综合得分 = `weightCompMem * normCM + weightLoadBalance * normLB`
3. 默认两个权重各 0.5，可通过 `SetPerfParams()` 调整

### 步骤 3：确定 baseK

基于已选的 baseM、baseN，目标是尽量用满 L0A/L0B buffer。

**求解约束**：
- `baseM * baseK * dtypeSize * 2 ≤ l0aSize`
- `baseK * baseN * dtypeSize * 2 ≤ l0bSize`
- `baseK ≤ kAligned`（刚性约束）
- baseK 必须是 CUBE_UNIT（16）的倍数
- 当 baseK 为 0（kAligned 极小时），取 `min(CUBE_UNIT, kAligned)`

**K 内轴约束**（仅在 `kAligned ≥ kAlignElems` 时生效）：

| 条件 | 规则 |
|------|------|
| `baseK ≥ kAlignElems` | baseK 取 kAlignElems 的倍数 |
| `baseK < kAlignElems` | baseK 必须是 kAlignElems 的因子（在 CUBE_UNIT 倍数中找 kAlignElems 的最大因子 ≤ baseK）|

**小 shape 退化**（`kAligned < kAlignElems` 时）：跳过 K 内轴因子约束，baseK 保持 CUBE_UNIT 倍数即可。

### 步骤 4：确定 kL1

kL1 需同时满足：
- `kL1 ≤ kAligned`（刚性约束）
- kL1 是 baseK 的倍数
- K 是连续内轴且 `kAligned ≥ kAlignElems` 时，kL1 是 kAlignElems 的倍数
- L1 double buffer 容量约束
- 至少一个 L1 矩阵 ≥ 48 KB（软约束，可退化）

**kL1 步长确定**：

| 条件 | kL1Step |
|------|---------|
| `kAligned ≥ kAlignElems`（正常） | `max(baseK, kAlignElems)` |
| `kAligned < kAlignElems`（小 shape） | `baseK`（放弃 256B 对齐） |

**48 KB 约束退化**：从最大 kL1 向下搜索满足 48 KB 的解；若所有 kL1 都无法满足（shape 太小），则取 L1 容量内的最大 kL1，48 KB 约束自动放宽。

### 步骤 5：二次负载均衡

基于 baseM 和 baseN 确认最后一轮可分发的核数，若核数无法用满，则通过减小最后一轮的 baseM/baseN 来对最后一轮做二次负载均衡。

> tiling data 中需新增参数记录最后一轮基本块大小（tail baseM / tail baseN）。

### 步骤 6：输出

- `mL1 = baseM`，`nL1 = baseN`
- 输出最终 tiling data
- 将计算访存系数、负载均衡率、CubeBound 边界缓存到 `runInfo_`，`DumpTilingInfo()` 直接使用缓存值（不重新计算）
