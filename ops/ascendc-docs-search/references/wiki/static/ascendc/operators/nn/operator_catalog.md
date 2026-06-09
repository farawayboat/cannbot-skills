---
title: AscendC 算子分类总览
ID: wiki_static_ascendc_operators_nn_operator_catalog
tags: [ascendc, operators, catalog, nn, math, transformer, classification]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/高阶API.md lines 1-28", "raw/static/ascendc/asc-devkit/docs/api/README.md lines 1-4248"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 算子分类总览

AscendC 高阶API按功能域划分为13个算子类别。本文从算法和应用视角组织算子体系，与 [[wiki/static/ascendc/guide/api/supplements.md]] 等API页面（按API层级组织）形成互补。

## 算子功能域分类

### 数学计算

基础数学运算，覆盖三角函数、指数对数、取整判断、累积融合等：

| 子类 | 代表算子 | Wiki参考 |
|------|---------|---------|
| 三角函数 | Acos, Asin, Atan, Cos, Sin, Tan | [[wiki/static/ascendc/guide/api/high_math_trig_exp.md]] |
| 指数对数 | Exp, Log, Pow, Log2, Log10 | 同上 |
| 取整判断 | Ceil, Floor, Round, Sign, IsNan, IsInf | [[wiki/static/ascendc/guide/api/high_math_round.md]] |
| 逻辑位运算 | LogicalNot, And, Or, BitwiseXxx, Where | [[wiki/static/ascendc/guide/api/high_logic_bitwise.md]] |
| 累积融合 | CumSum, Fma, Erf, Erfc, Lgamma, Digamma | [[wiki/static/ascendc/guide/api/high_misc.md]] |

### 矩阵计算

矩阵乘法是深度学习核心算子，提供50+变体：

| 子类 | 代表算子 | Wiki参考 |
|------|---------|---------|
| 矩阵乘法 | Matmul, BatchMatmul, SplitK, SplitM | [[wiki/static/ascendc/guide/api/high_compute.md]] |
| 量化矩阵乘 | QuantizedMatmul(int8/int4/Mx), SparseMatmul | 同上 |

### 激活函数

神经网络非线性变换：

| 子类 | 代表算子 | Wiki参考 |
|------|---------|---------|
| Gelu系列 | Gelu, FasterGelu | [[wiki/static/ascendc/guide/api/high_activation.md]] |
| GLU变体 | GeGLU, ReGlu, SwiGLU | 同上 |
| Sigmoid系列 | Sigmoid, Silu, Swish | 同上 |

### 归一化操作

| 子类 | 代表算子 | Wiki参考 |
|------|---------|---------|
| Batch系列 | BatchNorm, DeepNorm | [[wiki/static/ascendc/guide/api/high_norm.md]] |
| Layer系列 | LayerNorm, RmsNorm | 同上 |
| Group系列 | GroupNorm | 同上 |
| Welford | WelfordUpdate, WelfordCalculate | 同上 |

### 量化操作

| 子类 | 代表算子 | Wiki参考 |
|------|---------|---------|
| 量化 | Quantize, AscendQuant | [[wiki/static/ascendc/guide/api/high_quantize.md]] |
| 反量化 | Dequantize, AscendDequant, AntiQuantize | 同上 |

### 归约操作

| 子类 | 代表算子 | Wiki参考 |
|------|---------|---------|
| 基础归约 | ReduceSum, ReduceMax, ReduceMin | [[wiki/static/ascendc/guide/api/high_reduce.md]] |
| 全量归约 | WholeReduceXxx | [[wiki/static/ascendc/guide/api/supplements.md]] |

### 排序与索引

| 子类 | 代表算子 | Wiki参考 |
|------|---------|---------|
| 排序 | TopK, Sort, MrgSort | [[wiki/static/ascendc/guide/api/high_sort_filter.md]] |
| 索引 | Arange | [[wiki/static/ascendc/guide/api/high_transform.md]] |
| 过滤 | Select, DropOut | [[wiki/static/ascendc/guide/api/high_sort_filter.md]] |

### 张量变换

| 子类 | 代表算子 | Wiki参考 |
|------|---------|---------|
| 变换 | Transpose, Broadcast, Pad | [[wiki/static/ascendc/guide/api/high_transform.md]] |
| 数据搬运 | DataCopy | [[wiki/static/ascendc/guide/api/data_copy.md]] |

### HCCL通信

| 子类 | 代表算子 | Wiki参考 |
|------|---------|---------|
| 集合通信 | AllReduce, AllGather, AlltoAll | [[wiki/static/ascendc/guide/api/high_compute.md]] |

### 卷积计算

| 子类 | 代表算子 | Wiki参考 |
|------|---------|---------|
| 3D卷积 | Conv3D | [[wiki/static/ascendc/guide/api/high_compute.md]] |

### 随机函数

| 子类 | 代表算子 | Wiki参考 |
|------|---------|---------|
| 随机 | PhiloxRandom | [[wiki/static/ascendc/guide/api/high_compute.md]] |

## Transformer相关算子

以下算子组合构成Transformer架构核心：

| 算子组合 | 用途 | Wiki参考 |
|----------|------|---------|
| SoftmaxFlash + Matmul | FlashAttention | [[wiki/static/ascendc/guide/api/high_softmax.md]] + [[wiki/static/ascendc/guide/api/high_compute.md]] |
| LayerNorm/RmsNorm + Silu/Gelu | FFN | [[wiki/static/ascendc/guide/api/high_norm.md]] + [[wiki/static/ascendc/guide/api/high_activation.md]] |
| Quantize/Dequantize + Matmul | 量化推理 | [[wiki/static/ascendc/guide/api/high_quantize.md]] |

## CV相关算子

AscendC 高阶API中无独立CV算子类别。图像处理能力通过ISASI接口提供：

| ISASI接口 | 功能 | Wiki参考 |
|-----------|------|---------|
| BilinearInterpolation | 双线性插值 | [[wiki/static/ascendc/guide/api/isasi_cube.md]] |
| ProposalConcat/Extract | 目标检测辅助 | 同上 |
| VectorPadding | 向量填充 | 同上 |

## 与其他页面的关系

- API层级参考详见 [[wiki/static/ascendc/guide/api/high_activation.md]] 等 guide/api 各页面
- 基础数据结构详见 [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]]
- 编程模型详见 [[wiki/static/ascendc/guide/concepts/hardware_and_programming_model.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/高阶API.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/README.md]]