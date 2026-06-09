---
title: AscendC 高阶归一化API
ID: wiki_static_ascendc_guide_api_high_norm
tags: [ascendc, api, norm, batchnorm, layernorm, rmsnorm, welford]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/BatchNorm.md", "raw/static/ascendc/asc-devkit/docs/api/context/DeepNorm.md", "raw/static/ascendc/asc-devkit/docs/api/context/GroupNorm.md", "raw/static/ascendc/asc-devkit/docs/api/context/LayerNorm.md", "raw/static/ascendc/asc-devkit/docs/api/context/Normalize.md", "raw/static/ascendc/asc-devkit/docs/api/context/RmsNorm.md", "raw/static/ascendc/asc-devkit/docs/api/context/WelfordUpdate.md", "raw/static/ascendc/asc-devkit/docs/api/context/WelfordFinalize.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 高阶归一化API

归一化API对输入数据执行各种归一化操作，是 Transformer 等深度学习模型的核心组件。**LayerNorm** 和 **RmsNorm** 是最常用的接口，**Welford** 算法提供底层均值/方差计算支持。

## API 总览

| 接口 | 运算 | 输入shape | 核心用途 |
|------|------|----------|----------|
| BatchNorm | batch维度归一化 | [B,C,H,W] | 训练中的batch归一化 |
| DeepNorm | 替代LayerNorm | [B,S,H] | 深层网络训练 |
| GroupNorm | 分组归一化 | [B,C,H,W] | 替代BatchNorm |
| LayerNorm | 层归一化 | [B,S,H] | Transformer核心 |
| LayerNormGrad | LayerNorm反向传播 | [B,S,H] | 训练梯度计算 |
| Normalize | 已知均值方差求rstd和y | [A,R] | LayerNorm后处理 |
| RmsNorm | RMS归一化 | [B,S,H] | LLaMA等模型 |
| WelfordUpdate | Welford前处理 | — | 增量更新均值/方差 |
| WelfordFinalize | Welford后处理 | — | 计算最终均值/方差 |

## LayerNorm

将输入收敛到 [0,1] 范围，规范网络层输入输出分布：

```cpp
template <typename T, bool isReuseSource = false>
void LayerNorm(dstTensor, srcTensor, gammaTensor, betaTensor, sharedTmpBuffer, params);
```

- 输入 shape [B, S, H]，在 H 维度上归一化
- **gamma/beta**：可学习的缩放和偏移参数
- 输出：归一化后的数据，可同时输出 mean/rstd

## RmsNorm

不计算均值，直接用 RMS 值归一化（更高效）：

```cpp
template <typename T, bool isReuseSource = false>
void RmsNorm(dstTensor, srcTensor, gammaTensor, betaTensor, sharedTmpBuffer, params);
```

- **计算公式**：`y = x / sqrt(Σx²/N + ε) * γ + β`
- 比 LayerNorm 省去均值计算，常用于 LLaMA 等大模型

## Welford 算法

Welford 提供增量计算均值和方差的底层支持：

- **WelfordUpdate**：增量更新，每批数据更新 mean/variance/count
- **WelfordFinalize**：后处理，从增量结果计算最终 mean/rstd

> LayerNorm/RmsNorm 内部使用 Welford 算法计算均值和方差，也可单独调用。

## 其他归一化接口

- **BatchNorm**：在 batch 维度上归一化每个特征，训练时常用
- **DeepNorm**：替代 LayerNorm 的深层网络归一化方法
- **GroupNorm**：将 C 维度分为 groupNum 组，每组独立归一化
- **Normalize**：已知均值和方差时，直接计算 rstd 和归一化输出
- **LayerNormGrad/LayerNormGradBeta**：LayerNorm 的反向传播梯度计算

## 数据类型支持

| 接口 | half | float |
|------|------|-------|
| LayerNorm/RmsNorm | Yes | Yes |
| BatchNorm/GroupNorm/DeepNorm | Yes | Yes |
| Normalize | Yes | Yes |
| WelfordUpdate/Finalize | Yes | Yes |

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- LayerNorm：gamma/beta 的 H 维度需与输入一致
- RmsNorm：epsilon 参数避免除零
- BatchNorm：需要 mean/variance/scale/offset 等参数
- WelfordUpdate：需提供前一次的 mean/variance/count

## 与其他API的关系

- SoftMax 归一化见 [[wiki/static/ascendc/guide/api/high_softmax.md]]
- 量化操作见 [[wiki/static/ascendc/guide/api/high_quantize.md]]
- Reduce 归约见 [[wiki/static/ascendc/guide/api/high_reduce.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/LayerNorm.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/RmsNorm.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/BatchNorm.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GroupNorm.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/DeepNorm.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/WelfordUpdate.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/WelfordFinalize.md]]