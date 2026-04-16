# MatMul Tiling 算法策略

## 优化指标

### 计算访存系数（cubeBoundParam）

$$
cubeBoundParam = \frac{1}{baseM} + \frac{1}{baseN}
$$

值越小意味着 GM→L1 的搬运量越少，搬运耗时越容易被计算掩盖。

### 负载均衡率（balanceRate）

$$
balanceRate = \frac{m \times n / usedCoreNum}{singleCoreMaxRound \times baseM \times baseN}
$$

其中 `singleCoreMaxRound = ceil(ceil(m/baseM) * ceil(n/baseN) / usedCoreNum)`。

值域 (0, 1]，越接近 1 表明多核负载越均衡。

### CubeBound 边界（cubeBoundEdge）

$$
cubeBoundEdge = \frac{l2BW}{computePower} + \left(1 - \frac{l2BW}{hbmBW}\right) \times \frac{m + n}{m \times n} - \frac{1}{k} \times \left(1 + \frac{l2BW}{hbmBW}\right)
$$

- cubeBoundParam <= cubeBoundEdge → **计算 Bound**（继续减小访存系数几乎无收益）
- cubeBoundParam > cubeBoundEdge → **访存 Bound**（减小访存系数可提升性能）

### 综合指标

$$
综合指标 = \frac{cubeBoundParam}{balanceRate}
$$

越小越优。进入计算 Bound 后，负载均衡率成为主要优化目标。

---

## Basic 策略（6 步）

Basic 策略是保底策略（priority 最低），保证任何合法输入都有 tiling data 返回。

### 步骤 1：确定 baseM、baseN 上界

#### 1.1 候选上界推导

baseM、baseN 的上界**必须先由 buffer 约束收紧**，禁止直接用输入 shape 遍历（大 shape 下双重循环组合爆炸）。

需计算的中间量：

- **baseK_min**（推导 maxBase 时使用的最小 baseK）：
  ```
  baseK_min = min(BASEK_INIT_BYTES / aDtypeSize, kAligned)
  ```

各约束推导 maxBase（所有 buffer 相关结果 FloorAlign，shape 相关 CeilAlign）：

| 约束来源 | maxBaseM 公式 | maxBaseN 公式 |
|---------|--------------|--------------|
| **L0A** | `l0aSize / DOUBLE_BUFFER / (baseK_min * aDtypeSize)` | （同公式，用于 maxBaseN） |
| **L0C** | `baseMNBufferLimit / FP32_SIZE / CUBE_UNIT` | 同左 |
| **K 内轴**（仅 isKInner 时） | `l1Size / 2 / DOUBLE_BUFFER / min(ALIGN_256B, kAligned)` | 同左 |
| **Bias**（仅 hasBias 且 isRightMatrix） | — | `btSize / DOUBLE_BUFFER / FP32_SIZE` |
| **Shape** | `CeilAlign(mValue, CUBE_UNIT)` | `CeilAlign(nValue, CUBE_UNIT)` |

最终：
```
maxBaseM = min(各buffer约束FloorAlign后的值, CeilAlign(mValue, CUBE_UNIT))
maxBaseN = min(各buffer约束FloorAlign后的值, CeilAlign(nValue, CUBE_UNIT))
```

再对最终结果按各自 alignUnit 向下对齐：
```
maxBaseM = FloorAlign(maxBaseM, baseMAlignUnit)
maxBaseN = FloorAlign(maxBaseN, baseNAlignUnit)
```

#### 1.2 对齐步长

baseMAlignUnit 和 baseNAlignUnit 根据转置模式和 fixpipeBoundEdge 动态确定，详见 constraints.md「baseMN 对齐单位」。

### 步骤 2：CubeBound 感知搜索 (baseM, baseN)

#### 2.1 初始默认值

搜索前设置芯片默认初始值（DAV-3510 示例）：
```
defaultBaseM = 256
defaultBaseN = 256
defaultBaseK = BASEK_INIT_BYTES / aDtypeSize
```

> 其他芯片可能不同（如 defaultBaseM = 128）。

#### 2.2 初始解设定

```
baseM = min(maxBaseM, defaultBaseM)
baseN = min(maxBaseN, FloorAlign(baseMNBufferLimit / FP32_SIZE / baseM, baseNAlignUnit))
cubeBoundParam = 1/baseM + 1/baseN
balanceRate = GetBalanceRate(m, n, usedCoreNum, baseM, baseN)
```

#### 2.3 遍历搜索

**遍历方向**：从 maxBaseM 向下到 baseMAlignUnit，步长 baseMAlignUnit；内层从 curMaxBaseN 向下，步长 baseNAlignUnit。

> 从大到小遍历：大块更易达到计算 Bound，从大到小可更快命中优解。

**内层上界随外层动态变化**：
```
curMaxBaseN = min(maxBaseN, FloorAlign(baseMNBufferLimit / FP32_SIZE / curBaseM, baseNAlignUnit))
```

**跳过条件**（避免无效搜索）：
```
if balanceRate >= BALANCE_THRESHOLD
   AND curCubeBoundParam > cubeBoundParam
   AND curCubeBoundParam > cubeBoundEdge:
    skip
```

**更新条件**（满足任一则更新最优解）：

- **Condition A（计算 Bound 且更均衡）**：
  ```
  curCubeBoundParam <= cubeBoundEdge AND curBalanceRate > balanceRate
  ```
- **Condition B（综合指标更优）**：
  ```
  curCubeBoundParam / curBalanceRate < cubeBoundParam / balanceRate
  OR (相等时 curBalanceRate > balanceRate)
  ```

### 步骤 3：确定 baseK

基于已选 baseM/baseN，目标是尽量用满 L0A buffer。

**maxBaseK**（用 max(baseM, baseN) 保守估算，double buffer）：
```
maxBaseK = l0aSize / DOUBLE_BUFFER / aDtypeSize / max(baseM, baseN)
```

**求解优先级**（按序匹配，命中即返回）：

1. **全载**：`kAligned <= maxBaseK` → `baseK = kAligned`
2. **TN 模式**（`isATrans && !isBTrans`）→ `baseK = FloorAlign(maxBaseK, CUBE_UNIT)`
3. **256B 可对齐**（`maxBaseK * aDtypeSize >= ALIGN_256B`）→ `baseK = FloorAlign(maxBaseK, ALIGN_256B / aDtypeSize)`
4. **候选降级**：从 `{128, 64, 32, CUBE_UNIT}` 中选最大 <= maxBaseK 的值

**小 shape 退化**：`kAligned < ALIGN_256B / aDtypeSize` 时跳过 256B 约束，FloorAlign 到 CUBE_UNIT。

### 步骤 4：确定 kL1

**L1 可用空间**（有 bias 时需扣减）：
```
totalL1Size = l1Size - (hasBias ? baseN * DOUBLE_BUFFER * FP32_SIZE : 0)
```

**maxStepK**（取三者最小值）：
```
maxStepK = min(
    ceil(kAligned / baseK),                                                    // 不超过 K 总切片数
    totalL1Size / 2 / DOUBLE_BUFFER / aDtypeSize / max(baseM, baseN) / baseK,  // L1 单侧 double buffer
    ISSUE_QUEUE_DEPTH                                                           // 芯片 issue queue 深度
)
```

**搜索方向**：从 stepK = 1 向上，找第一个同时满足：
- `max(baseM, baseN) * stepK * baseK * aDtypeSize >= L1_MIN_MATRIX_SIZE`（软约束）
- K 为内轴时（`isKInner`）：`stepK * baseK % (ALIGN_256B / aDtypeSize) == 0`

若所有 stepK 都无法满足 L1_MIN_MATRIX_SIZE → 取 maxStepK（L1 容量内最大合法值，48KB 约束自动放宽）。

最终：`kL1 = min(baseK * stepK, kAligned)`

### 步骤 5：最后一轮负载均衡（tailInfo）

```
totalTiles = ceil(mValue / baseM) * ceil(nValue / baseN)
tailCnt = (totalTiles <= aicNum) ? 0 : totalTiles % aicNum
```

> 当 totalTiles <= aicNum 时每核最多一块，不需要尾轮合并。

若 `tailCnt == 0`：`tailMCnt = tailNCnt = 1`。

否则贪心扩大：
```
tailMCnt = 1, tailNCnt = 1
while (tailMCnt + 1) * tailNCnt * tailCnt <= aicNum:
    tailMCnt += 1
    if tailMCnt * (tailNCnt + 1) * tailCnt <= aicNum:
        tailNCnt += 1
```

### 步骤 6：后处理与输出

- `mL1 = baseM`，`nL1 = baseN`（Basic 策略 stepM = stepN = 1，不做 L1 层 M/N 合并）
- **usedCoreNum 缩减**：`usedCoreNum = min(ceil(m/baseM) * ceil(n/baseN), aicNum)`
- **L0C 双缓冲**：`dbL0C = (baseM * baseN * FP32_SIZE * DOUBLE_BUFFER <= l0CSize) ? DOUBLE_BUFFER : 1`
- **UB 双缓冲**：`ubDB = (baseM * baseN * FP32_SIZE <= ubSize) ? DOUBLE_BUFFER : 1`

输出 tiling data 应包含以下策略推导结果（具体字段名和结构体由工程框架决定）：

| 策略推导结果 | 含义 |
|-------------|------|
| baseM, baseN, baseK | L0 层基本块大小 |
| mL1, nL1, kL1 | L1 层切分大小 |
| usedCoreNum | 实际使用核数 |
| tailMCnt, tailNCnt | 尾轮每核合并块数 |
| dbL0C | L0C 双缓冲标记 |
| ubDB | UB 双缓冲标记 |
| cubeBoundParam | 计算访存系数（调试用） |
| cubeBoundEdge | CubeBound 边界（调试用） |
