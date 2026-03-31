# Matmul时间拟合公式
Matmul时间预测基于Cube利用率和计算量估算。拟合公式位于 `mc2/common/op_host/op_tiling/matmul_performance.cpp`。

## MatmulTime() 计算逻辑

### 公式
```
MatmulTime = tileSize × rankTileNum × matmulGradient_
```

其中:
```
matmulGradient = (N × K) / (computesPerCycle × cyclePerMicroSec × coreNum × cubeUtil_)
```

### 参数说明
| 参数 | 说明 | SOC950值 |
|------|------|----------|
| computesPerCycle | 每周期计算量 | 量化场景8192, 其他4096 |
| cyclePerMicroSec | 每微秒周期数 | 1650 (1.65GHz) |
| coreNum | AIC核数 | 从平台获取 |
| cubeUtil_ | Cube利用率 | 0.65~0.95 |

### 约束
- tileSize ≥ baseM (SOC950上为256)
- 单位为微秒(us)

## InverseMatmulTime() 计算逻辑
### 公式
```
tileSize = targetTime / (rankTileNum × matmulGradient_)
```

### 约束
- tileSize ≥ baseM (256)
- 结果向下取整到baseM对齐

## cubeUtil_ 计算（SOC950专用）
SOC950使用**调和平均数公式**计算Cube利用率。

### 公式
```
mnHarmonicMean = (M × rankTileNum × N) / (M × rankTileNum + N)

kExponentiated = min(1.4, (K / 1280)^0.7)

mnExponentiated = min(1.4, (mnHarmonicMean / 820)^0.7)

cubeUtil = min(0.95, 0.75 × kExponentiated × mnExponentiated)
```

### 参数说明
| 参数 | 值 | 含义 |
|------|-----|------|
| MNVALUE_THRESHOLD | 820 | MN调和平均数阈值 |
| KVALUE_THRESHOLD | 1280 | K值阈值 |
| CUBE_UTIL_EXPONENT_COEFFICIENT | 0.7 | 指数系数 |
| AVERAGE_CUBE_UTIL | 0.75 | 基础利用率 |
| MAX_CUBE_UTIL | 0.95 | 最大利用率 |
| MAX_PARTICAL_ENHANCEMENT_FACTOR_CUBE_UTIL | 1.4 | 最大增益因子 |

### 含义解读
- **K值影响**: K越大，cubeUtil越高（更多计算掩盖内存延迟）
- **MN调和平均数影响**: M和N越均衡，cubeUtil越高
- **上限控制**: 最大利用率0.95，最大增益1.4倍

### 特殊场景
- **L2 Cache影响**: 当数据量超过L2时，利用率可能下降
  - sizePartL2 = 128 MB
  - sizeFullL2 = 192 MB
  - utilPartL2 = 0.85
  - utilFullL2 = 0.75
  - utilOutL2 = 0.65

## 调优指南
### 修改Cube利用率参数
**文件**: `mc2/common/op_host/op_tiling/matmul_performance.h`

| 参数 | 默认值 | 修改影响 |
|------|--------|----------|
| AVERAGE_CUBE_UTIL | 0.75 | 基础利用率，增大→预测时间减少 |
| MAX_CUBE_UTIL | 0.95 | 最大利用率上限 |
| MNVALUE_THRESHOLD | 820 | MN阈值，增大→需要更大shape才能达到高利用率 |
| KVALUE_THRESHOLD | 1280 | K阈值，增大→需要更大K才能达到高利用率 |
| CUBE_UTIL_EXPONENT_COEFFICIENT | 0.7 | 指数系数，控制增长率 |

### 修改计算量参数
**文件**: `mc2/common/op_host/op_tiling/matmul_performance.cpp`

| 场景 | computesPerCycle | key格式 |
|------|-----------------|--------|
| 默认 | 4096 | DEFAULT_KEY |
| 量化场景(SOC950) | 8192 | `{socType}_1_1_1_2` |

key格式: `{socType}_{calcType}_{matrixADtypeSize}_{matrixBDtypeSize}_{matrixCDtypeSize}`

### 验证方法
1. 打印 cubeUtil_ 值
2. 对比预测 MatmulTime 与实测
3. 调整参数直到误差可接受
