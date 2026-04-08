---
type: knowledge_card
platform: common
verified: false
patterns: [tiling]
tags: [classification, complexity, Level0, Level1, Level2, Level3, Level4]
related_apis: [Abs, BatchNorm, DataCopy, Exp, LayerNorm, ReduceMax, ReduceSum, RmsNorm, SetFlag, Sqrt, WaitFlag]
note_id: kc_operator_classification_common
aliases: [kc_operator_classification_common]
---
# 算子复杂度分类指南

本文档提供 5 级算子复杂度分类体系，帮助需求分析和设计阶段快速判断算子类型，选择正确的实现策略。

## 1. 分类决策树

```
算子特征分析
├── 单步计算（1个矢量API即可完成）？
│   └── Yes → Level 0: 简单算子
├── 多步连续计算（多个矢量API串联）？
│   └── Yes → Level 1: 融合算子
├── 涉及矩阵乘法（Matmul/BatchMatmul）？
│   └── Yes → Level 2: 矩阵运算
├── 数据量大（>8K 元素）或需要性能优化？
│   └── Yes → Level 3: 性能敏感算子
└── 包含全局聚合/归一化/注意力模式？
    └── Yes → Level 4: 复杂模式算子
```

## 2. 分类速查表

| Level | 类型 | 判断依据 | 典型算子 | 核心技术 |
|-------|------|----------|----------|----------|
| **0** | 简单算子 | 单步计算（1个矢量API） | Add, Sub, Mul, Exp, Sin, Abs, Sqrt | 矢量API、LocalMemAllocator |
| **1** | 融合算子 | 多个连续计算步骤 | GELU, SiLU, Swish, AddLayerNorm | SIMD编程、计算融合、流水线 |
| **2** | 矩阵运算 | Matmul/BatchMatmul | MatMul, BatchMatMul, GroupedMatmul | Matmul高阶API、Cube单元、多核切分 |
| **3** | 性能敏感 | 数据量>8K 或需优化 | 大规模 elementwise、转换算子 | DoubleBuffer、Tiling、流水线编排 |
| **4** | 复杂模式 | 全局聚合/归一化/注意力 | Softmax, LayerNorm, FlashAttention, ReduceSum | 多遍遍历、全局统计量、跨段计算 |

## 3. Level 0: 简单算子

### 判断依据
单步计算，单个矢量 API 即可完成核心逻辑：
- 基础运算：Add、Sub、Mul、Div
- 三角函数：Sin、Cos、Tan
- 指数对数：Exp、Log、Pow
- 其他单步操作：Abs、Sqrt、Floor、Ceil

### 实现要点
- 使用矢量 API，禁止逐元素操作
- 数据量 < 8K 元素时无需 Tiling
- 一般无需 DoubleBuffer
- 参考算子：`abs`、`exp`、`sqrt`

### 平台策略
| 平台 | 范式 | 关键文件 |
|------|------|----------|
| ascend950 | regbase | `_apt.cpp` + `_regbase.h`，使用 MicroAPI（VEC_SCOPE 内操作 RegTensor） |
| ascend910b | pipeline | `<op>.cpp` + `<op>.h`，使用 LocalTensor + DataCopy |

### Tiling 策略
- 推荐 `ElewiseBaseTiling`（自动均分到各核）
- 小数据量可 full-load（一次加载全部数据）

## 4. Level 1: 融合算子

### 判断依据
算子包含**多个连续计算步骤**，需要融合优化以减少内存访问：
- GELU: x * 0.5 * (1 + erf(x / sqrt(2)))
- SiLU: x * sigmoid(x)
- Swish: x * sigmoid(beta * x)
- AddLayerNorm: Add + LayerNorm 融合

### 实现要点
- 多个矢量 API 串联，中间结果保留在 UB 中
- 需要设计好计算流程的顺序
- 掌握流水线设计模式（计算与搬运并行）
- 参考算子：`leaky_relu`、`elu`

### 平台策略
| 平台 | 范式 | 关键技术 |
|------|------|----------|
| ascend950 | regbase | TPipe + TQue<VECIN/VECOUT>(depth=2 双缓冲) + TBuf<VECCALC>，__VEC_SCOPE__ 内 MicroAPI + RegTensor |
| ascend910b | pipeline | TPipe + TQue<VECIN/VECOUT>(depth=2 双缓冲) + TBuf<VECCALC>，CopyIn/Compute/CopyOut 三阶段 |

### Tiling 策略
- 推荐 `ElewiseBaseTiling`（如果 shape 约束是 elementwise）
- 融合操作需要更多 UB 空间存放中间结果
- 内存估算需考虑所有中间 buffer

## 5. Level 2: 矩阵运算

### 判断依据
算子涉及**矩阵乘法**或批量矩阵运算：
- MatMul: C = A @ B
- BatchMatMul: 批量矩阵乘
- GroupedMatmul: 分组矩阵乘

### 实现要点
- **优先使用 Matmul 高阶 API**（自动管理 Cube 单元）
- 理解 Cube 单元工作原理（AI Core 的矩阵计算单元）
- 掌握多核切分策略（K轴切分、M/N轴切分）
- 注意数据格式转换（NZ格式、ND2NZ）
- 参考 CANN 官方 Matmul 性能调优案例

### 平台策略
| 平台 | 范式 | 关键技术 |
|------|------|----------|
| ascend950 | regbase + Cube | Matmul 高阶 API + regbase 前后处理 |
| ascend910b | pipeline + Cube | Matmul 高阶 API + pipeline 前后处理 |

### Tiling 策略
- 使用 Matmul Tiling 侧接口（自动计算分块参数）
- 多核切分：K轴切分、L2-Cache 切分
- BatchMatmul 的 Batch 维切分

## 6. Level 3: 性能敏感算子

### 判断依据
- 数据量大（>8K 元素），需要 Tiling 分块
- 对性能有明确要求，需要双缓冲/流水线优化
- Level 0/1 算子的高性能版本

### 实现要点
- 必须实现 Tiling 分块
- 高性能场景使用 DoubleBuffer（Ping-Pong 缓冲区）
- 注意内存对齐和 Bank 冲突
- 参考算子：大规模 `add`、`cast` 等

### 优化决策树
```
数据量 < 8K 元素？
├── Yes → 基础实现（Level 0/1）即可
└── No → 需要优化
    ├── SIMD 矢量计算（必须）
    ├── Tiling 分块（必须）
    └── 性能要求高？
        ├── Yes → DoubleBuffer + 流水线编排
        └── No → SIMD + Tiling 即可
```

### 平台策略
| 平台 | 范式 | 关键技术 |
|------|------|----------|
| ascend950 | regbase | TPipe + TQue<VECIN/VECOUT>(depth=2) + TBuf<VECCALC>，arch35 tiling 控制分块 |
| ascend910b | pipeline | TPipe + TQue<VECIN/VECOUT>(depth=2) + TBuf<VECCALC>，CopyIn/Compute/CopyOut |

### Tiling 策略
- 多核 Tiling：均分数据到各 AI Core
- 尾核 Tiling：处理非对齐的尾部数据
- 尾块 Tiling：处理不足一个 tile 的小块
- 核间负载均衡

## 7. Level 4: 复杂模式算子

### 判断依据
算子包含以下**复杂模式**之一：

| 模式 | 特征 | 典型算子 |
|------|------|----------|
| **全局聚合** | `Σ`/`max`/`min` 覆盖整行/整列 | Softmax, ReduceSum, ReduceMax |
| **归一化** | 需要全局统计量（均值/方差） | LayerNorm, BatchNorm, GroupNorm, RmsNorm |
| **注意力** | Softmax + 矩阵乘组合 | FlashAttention, CrossAttention |
| **多遍遍历** | 需要多次遍历同一数据 | 任何全局聚合操作 |

### 全局聚合核心原则

> **全局聚合操作必须先算出全局聚合值，再用该值进行后续计算。不能分段独立计算！**

**错误做法** (分段独立计算):
```
Segment 0: max0 = max(x[0:4095])   → 用 max0 归一化 → 错误！
Segment 1: max1 = max(x[4096:8191]) → 用 max1 归一化 → 错误！
```

**正确做法** (多遍遍历):
```
Pass 1: globalMax = max(max(x[0:4095]), max(x[4096:8191]))
Pass 2: exp_values = exp(x - globalMax)
Pass 3: result = exp_values / sum(exp_values)
```

### 归一化标准流程
```
Pass 1: mean = sum(x) / n               （全局均值）
Pass 2: variance = sum((x - mean)²) / n  （全局方差）
Pass 3: result = (x - mean) / sqrt(variance + eps)  （归一化）
```

### 注意力标准流程
```
Pass 1: scores = Q @ K^T                 （矩阵乘）
Pass 2: weights = softmax(scores)         （全局聚合 - 每行归一化）
Pass 3: output = weights @ V              （矩阵乘）
```

### 实现要点
- 首先识别是否包含全局聚合
- 设计多遍遍历方案（先算全局值，再后续计算）
- 复用中间结果减少遍历次数
- 注意精度和数值稳定性
- 参考算子：`softmax`、`layer_norm`、`rms_norm`

### 平台策略
| 平台 | 范式 | 关键技术 |
|------|------|----------|
| ascend950 | regbase | TPipe + TQue(depth=2) + TBuf，多 pass __VEC_SCOPE__，pass 间通过 UB 传递中间结果 |
| ascend910b | pipeline | TPipe + TQue(depth=2) + TBuf，多 pass pipeline，需手动管理 Buffer 复用 |

### Tiling 策略
- 通常需要**自定义 Tiling**（非 ElewiseBaseTiling）
- 需要考虑每个 pass 的数据依赖关系
- 归一化算子：按行/组为单位 tiling
- 注意力算子：结合矩阵 Tiling 和向量 Tiling

## 8. 分类与 spec.json 关联

在 `spec.json` 中增加分类信息：

```json
{
  "complexity_level": 0,
  "complexity_type": "simple",
  "multi_pass": false,
  "global_aggregation": false,
  "recommended_tiling": "ElewiseBaseTiling",
  "recommended_optimization": ["vectorization"]
}
```

Level 3-4 的额外字段：
```json
{
  "complexity_level": 4,
  "complexity_type": "complex_pattern",
  "multi_pass": true,
  "pass_count": 3,
  "global_aggregation": true,
  "aggregation_type": "row_wise_max_and_sum",
  "recommended_tiling": "custom",
  "recommended_optimization": ["multi_pass", "double_buffer", "intermediate_reuse"]
}
```

## 9. 分类对设计阶段的影响

| Level | Tiling 框架 | Buffer 策略 | 性能优化 | 设计复杂度 |
|-------|------------|------------|---------|-----------|
| 0 | ElewiseBase | Single | 无需 | 低 |
| 1 | ElewiseBase | Single/Double | 可选 | 低-中 |
| 2 | Matmul Tiling | Cube 管理 | 必需 | 中-高 |
| 3 | ElewiseBase + 调优 | Double | 必需 | 中 |
| 4 | Custom | Multi-pass | 必需 | 高 |

## Related

- [[kc_kernel_code_patterns_910b]] — shared: DataCopy, ReduceMax, ReduceSum, tiling
- [[kc_kernel_code_patterns_950]] — shared: DataCopy, Exp, tiling
- [[kc_performance_patterns_910b]] — shared: DataCopy, Exp, ReduceMax, ReduceSum, tiling
- [[kc_performance_patterns_950]] — shared: DataCopy, Exp, LayerNorm, ReduceMax, ReduceSum
- [[kc_reduce_kernel_patterns_910b]] — shared: DataCopy, LayerNorm, ReduceMax, ReduceSum, RmsNorm
- [[kc_reduction_optimization_910b]] — shared: DataCopy, Exp, ReduceMax, ReduceSum
- [[kc_reduction_optimization_950]] — shared: DataCopy, Exp, ReduceMax, ReduceSum
- [[oc_dynamic_mx_quant]] — shared: DataCopy, ReduceMax
- [[pit_p025-reducemax-reducesum-需要-4-参数形式（含-workbuf）]] — shared: ReduceMax, ReduceSum
- [[pit_p013-c-标准库-f-后缀数学函数在-ccec-中不可用]] — shared: Abs, Exp, Sqrt
