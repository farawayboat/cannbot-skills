---
title: Transformer核心算子：SoftMax Flash与分组矩阵乘
ID: wiki_static_ascendc_operators_transformer_attention_and_grouped_matmul
tags: [operators, transformer, softmax, flash, matmul, grouped-matmul, quantized, moe]
sources: ["raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/01_activation/softmax/README.md lines 1-10", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/01_activation/softmaxflashv2/README.md lines 1-50", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/01_activation/softmaxflashv3/README.md lines 1-40", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/03_fusion_compute_practices/README.md lines 1-8", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/03_fusion_compute_practices/grouped_matmul/README.md lines 1-70"]
created: 2026-06-03
updated: 2026-06-03
---

# Transformer核心算子：SoftMax Flash与分组矩阵乘

本页面介绍 Transformer 推理中的两个关键算子实现：SoftMax Flash（V2/V3）和 QuantGroupMatmul（分组量化矩阵乘+Gelu）。

## SoftMax Flash V2

SoftMax 算子优化实现，支持 float16/float 输入，bfloat16 输出。shape `[2048, 2048]`。

**核心优化**：采用 Flash 算法避免数值溢出：
1. 首遍：计算每行最大值 `maxVal`
2. 中遍：`x - maxVal` 后累加 `exp` 值得到 `sumExp`
3. 末遍：`(x - maxVal)` 的 exp 除以 `sumExp` 得最终结果

避免直接 `exp(大数)` 导致 float16 溢出。Tiling 参数：`totalLength`、`tileNum`、`lineLength`（每行长度）。

与标准 SoftMax（[[wiki/static/ascendc/operators/nn/nn_core_operators.md]]）相比，Flash 版本通过三遍计算保证数值稳定性，适合大 shape Attention 场景。

## SoftMax Flash V3

进一步优化的 SoftMax 实现，支持 float16 输入 + bfloat16 输出。

**新增特性**：
- 支持 `isUpdate` 模式：结果累加到已有数据
- 支持 `isReuse` 模式：中间变量复用已有 Tensor
- 减少 UB 临时内存占用（3个 Tensor→2个）

通过 `SoftmaxFlashV3<T>` 模板类封装，调用 `SoftmaxFlashV3Compute` 执行计算。

## QuantGroupMatmul（分组量化矩阵乘）

MoE 模型核心算子：分组量化矩阵乘 + Gelu 激活融合。

**算法**：
```
for i in range(g):
    mmOut = x[offset:offset+group[i]] * weight[i] + bias[i]
    y[offset:offset+group[i]] = Gelu(mmOut * scale[i] * pertokenScale[...])
```

**算子规格**：
- x: `[1024, 1024]` int8 ND — 分组输入
- weight: `[8, 1024, 8192]` int8 **NZ** — 权重（NZ格式适配Cube）
- bias: `[8, 8192]` int32 — 偏置
- scale: `[8, 8192]` float — 量化缩放因子
- pertokenScale: `[1024]` float — per-token反量化
- 输出: `[1024, 8192]` float16

**关键设计**：
- 分组轴为 m 轴，每组独立量化参数
- per-token 量化：pertokenScale 按行范围反量化
- weight NZ 格式适配 Cube 存储布局
- Cube 负责 Matmul+bias，Vector 负责反量化+Gelu

## Transformer推理算子链

典型 Transformer 推理流程中的算子调用链：

```
Embedding → [QuantGroupMatmul + SoftMax Flash] × N层 → Output
```

其中每层包含：分组量化矩阵乘（MoE专家选择）+ Flash SoftMax（Attention分数归一化）。

## 交叉引用

- Matmul算子实战：[[wiki/static/ascendc/guide/practice/matmul_programming.md]]
- 融合算子实战：[[wiki/static/ascendc/guide/practice/fusion_operator_practice.md]]
- NN核心算子：[[wiki/static/ascendc/operators/nn/nn_core_operators.md]]
- 数学运算示例集：[[wiki/static/ascendc/operators/math/math_operator_examples.md]]
- 计算模式总览：[[wiki/static/ascendc/patterns/computing_patterns.md]]
- 性能优化模式：[[wiki/static/ascendc/patterns/optimization_patterns.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/01_activation/softmax/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/01_activation/softmaxflashv2/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/01_activation/softmaxflashv3/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/03_fusion_compute_practices/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/03_fusion_compute_practices/grouped_matmul/README.md]]