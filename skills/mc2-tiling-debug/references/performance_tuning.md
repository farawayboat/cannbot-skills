# 性能调优指南
本文档提供MC2算子tiling策略的优化方法。

## 修改拟合参数
### 通信拟合参数
**文件**: `mc2/common/op_host/op_tiling/hccl_performance_arch35.cpp`

**修改内容**: `ARCH35_FITTING_PARAMETER_MAP` 表

| 场景 | 方法 |
|------|------|
| 实测时间与预测不符 | 实测不同数据量下的通信时间，重新拟合 |
| 新算子场景 | 在 `ARCH35_FITTING_PARAMETER_MAP` 添加新key |
| 预测精度要求高 | 拟合多个数据量段分别拟合 |

### Matmul性能参数
**文件**: `mc2/common/op_host/op_tiling/matmul_performance.h`

| 参数 | 默认值 | 修改影响 |
|------|--------|----------|
| AVERAGE_CUBE_UTIL | 0.75 | 增大→预测时间减少 |
| MAX_CUBE_UTIL | 0.95 | 最大利用率上限 |
| MNVALUE_THRESHOLD | 820 | 增大→需要更大shape才能高利用率 |
| KVALUE_THRESHOLD | 1280 | 增大→需要更大K才能高利用率 |
| CUBE_UTIL_EXPONENT_COEFFICIENT | 0.7 | 控制利用率增长率 |

## 修改最小有效块阈值
**位置**: 各算子的 `*_fit_balance_tiling.cpp`

| 算子 | MM_EXPANSION_TIME | COMM_EXPANSION_TIME |
|------|-------------------|---------------------|
| AllReduce | 60us | 100us |
| AllGather | 40us | 40us |
| ReduceScatter | - | 100us |

**修改影响**:
- 增大→ shortTileLen更大，减少切分轮次
- 减小→ shortTileLen更小，允许更多切分

## 添加自定义拟合参数
1. **获取key**: 组合 socVersion、kernelType、topoType、rankDim
2. **实测通信时间**: 使用benchmark工具测量
3. **拟合曲线**: 对测量数据拟合得到12个参数
4. **添加到表**:
   ```cpp
   {"your_key", HCCLFittingParameters{...}}
   ```

## 添加自定义Cube利用率公式
1. **实测Cube利用率**: 通过性能计数器或profiling工具测量
2. **分析规律**: 观察利用率与shape的关系
3. **修改公式**: 在 matmul_performance.cpp 中添加新公式
4. **更新cubeUtil**: 在 findCubeUtil() 中使用新公式

## 添加新算子类型支持
1. **复制现有算子文件**: 创建新的 fit_balance_tiling 文件
2. **实现子类**: 继承 Mc2FitBasedBalanceTiling
3. **重写虚函数**:
   - estimateMMCommTime()
   - setShortTileLen()
   - setLongTileLen()
   - adjustLongShortTileLen()
4. **注册到Tiling系统**

## 调试流程
### 步骤1: 复现问题
- 收集异常现象: 性能差、切分不均
- 收集shape信息: M, N, K, rankDim, dtype

### 步骤2: 分析日志
- 检查 shortTileAtBack 是否与预期一致
- 检查 totalTileCnt 是否过大
- 检查 longTileLen / shortTileLen 比值
- 检查 cubeUtil_ 是否合理

### 步骤3: 定位问题
- 根据 [tiling_algorithm.md](tiling_algorithm.md) 分析问题出在哪个阶段
- 根据 [comm_fitting_formula.md](comm_fitting_formula.md) 检查通信预测
- 根据 [matmul_fitting_formula.md](matmul_fitting_formula.md) 检查Matmul预测

### 步骤4: 修改并验证
- 修改相关参数
- 编译算子
- 运行测试用例
- 对比修改前后性能

### 步骤5: 迭代优化
- 如果效果不明显，分析原因
- 调整参数
- 重复验证
