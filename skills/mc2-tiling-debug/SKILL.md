---
name: mc2-tiling-debug
description: MC2算子Tiling策略调试与优化技能。用于分析CutResult结构体、理解通信/Matmul时间拟合公式、优化tiling策略。当用户提到"MC2 tiling"、"CutResult"、"拟合公式"、"tiling优化"、"AllGatherMatmul tiling"、"MatmulAllReduce tiling"、"MatmulReduceScatter tiling"、"通信时间预测"、"cubeUtil"等关键词时触发此技能。
---

# MC2 Tiling调试与优化

本技能帮助开发者理解和优化MC2算子的tiling策略，核心是**拟合公式驱动**的tiling计算。

## 核心概念

MC2算子tiling沿M轴切分数据，通过**性能预测模型**确定最优切分方案。tiling结果由`CutResult`结构体描述，其计算完全依赖于：
- **通信时间拟合公式**: 预测HCCL通信耗时
- **Matmul时间拟合公式**: 预测矩阵乘法耗时

## 快速导航

| 需求 | 参考文档 |
|------|----------|
| 理解CutResult各字段含义 | [references/cut_result_structure.md](references/cut_result_structure.md) |
| 理解通信时间预测公式 | [references/comm_fitting_formula.md](references/comm_fitting_formula.md) |
| 理解Matmul时间预测公式 | [references/matmul_fitting_formula.md](references/matmul_fitting_formula.md) |
| 理解tiling计算流程 | [references/tiling_algorithm.md](references/tiling_algorithm.md) |
| 优化tiling策略 | [references/performance_tuning.md](references/performance_tuning.md) |

## 关键文件位置

```
mc2/
├── common/op_host/op_tiling/
│   ├── hccl_performance_arch35.cpp      # SOC950通信拟合参数表
│   ├── hccl_performance.cpp              # 通用通信拟合逻辑
│   ├── matmul_performance.cpp            # Matmul性能模型
│   ├── mc2_fit_based_balance_tiling.*    # 公共tiling基类
│   └── hccl_formulaic_tiling.*           # 切分对齐逻辑
├── all_gather_matmul_v2/op_host/op_tiling/arch35/
│   └── all_gather_fit_balance_tiling.*   # AllGatherMatmul tiling
├── matmul_all_reduce/op_host/op_tiling/arch35/
│   └── all_reduce_fit_balance_tiling.*   # MatmulAllReduce tiling
└── matmul_reduce_scatter_v2/op_host/op_tiling/arch35/
    └── reduce_scatter_fit_balance_tiling.* # MatmulReduceScatter tiling
```

## 三大核心算子差异

| 特性 | AllGatherMatmul | MatmulAllReduce | MatmulReduceScatter |
|------|----------------|-----------------|---------------|
| 执行顺序 | 先通信后计算 | 先计算后通信 | 先计算后通信 |
| 通信shape长度 | K轴 | N轴 | N轴 |
| 通信数据类型 | 输入A类型 | 输出C类型 | 输出C类型 |
| 切分方式 | Discrete | Continuous | Discrete |

## 调试方法

### 关键日志位置

每个算子的 `EstimateMMCommTime()` 中都有 `OP_LOGD` 输出：
- 输入shape {M, N, K}
- cubeUtil_（Cube利用率）
- totalMatmulTime / totalCommTime
- minTileSize / mAlignLen

### 关键中间变量

| 变量 | 含义 | 取值范围 |
|------|------|----------|
| cubeUtil_ | Cube利用率估计 | 0.65~0.95 |
| matmulGradient_ | Matmul时间梯度 | 取决于N×K |
| ratioCalcComm_ | 计算/通信时间比 | <2均衡, >2不均衡 |
| commTimeFactor_ | 通信时间归一化因子 | 取决于rankDim |

## 使用指南

1. **调试tiling结果**: 先阅读 [cut_result_structure.md](references/cut_result_structure.md) 理解输出含义
2. **分析时间预测**: 根据问题类型查看 [comm_fitting_formula.md](references/comm_fitting_formula.md) 或 [matmul_fitting_formula.md](references/matmul_fitting_formula.md)
3. **理解计算流程**: 阅读 [tiling_algorithm.md](references/tiling_algorithm.md) 了解四步流程
4. **优化策略**: 参考 [performance_tuning.md](references/performance_tuning.md) 调整参数
