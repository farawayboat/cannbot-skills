---
title: AscendC 高阶激活函数API
ID: wiki_static_ascendc_guide_api_high_activation
tags: [ascendc, api, activation, gelu, sigmoid, silu, glu]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/Gelu.md", "raw/static/ascendc/asc-devkit/docs/api/context/FasterGelu.md", "raw/static/ascendc/asc-devkit/docs/api/context/FasterGeluV2.md", "raw/static/ascendc/asc-devkit/docs/api/context/GeGLU.md", "raw/static/ascendc/asc-devkit/docs/api/context/ReGlu.md", "raw/static/ascendc/asc-devkit/docs/api/context/SwiGLU.md", "raw/static/ascendc/asc-devkit/docs/api/context/Sigmoid.md", "raw/static/ascendc/asc-devkit/docs/api/context/Silu.md", "raw/static/ascendc/asc-devkit/docs/api/context/Swish.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 高阶激活函数API

激活函数API提供 Gelu 系列、Sigmoid/Silu/Swish 及 **GLU 变体**（GeGLU/ReGlu/SwiGLU）等常用激活函数。GLU（Gated Linear Unit）变体在 Transformer 的 FFN 层广泛应用。

## API 总览

| 接口 | 运算 | 类别 |
|------|------|------|
| Gelu | GELU激活 | Gelu系列 |
| FasterGelu | FastGelu简化版 | Gelu系列 |
| FasterGeluV2 | FastGeluV2版 | Gelu系列 |
| Sigmoid | σ(x) = 1/(1+e^(-x)) | Sigmoid族 |
| Silu | silu(x) = x * σ(x) | Silu族 |
| Swish | 同Silu | Silu族 |
| GeGLU | GELU作为GLU激活 | GLU变体 |
| ReGlu | ReLU作为GLU激活 | GLU变体 |
| SwiGLU | Swish作为GLU激活 | GLU变体 |

## Gelu 系列

GELU 激活函数灵感来自 ReLU 和 Dropout：

```cpp
template <typename T, bool isReuseSource = false>
void Gelu(dstTensor, srcTensor, sharedTmpBuffer, calCount);
```

- **Gelu**：标准 GELU，`gelu(x) = x * Φ(x)`（Φ为标准正态CDF）
- **FasterGelu**：GELU 的简化近似版本，计算更快
- **FasterGeluV2**：FastGelu 的 V2 改进版

## Sigmoid / Silu / Swish

```cpp
template <typename T, bool isReuseSource = false>
void Sigmoid(dstTensor, srcTensor, sharedTmpBuffer, calCount);

void Silu(dstTensor, srcTensor, sharedTmpBuffer, calCount);
```

- **Sigmoid**：`σ(x) = 1 / (1 + e^(-x))`，值域 [0, 1]
- **Silu/Swish**：`silu(x) = x * sigmoid(x)`，两者是同一函数的不同名称
- Silu 在现代 Transformer 中广泛使用

## GLU 变体

GLU（Gated Linear Unit）将输入分为两半，一半做门控，一半做激活：

```cpp
template <typename T, bool isReuseSource = false>
void SwiGLU(dstTensor, src0Tensor, src1Tensor, sharedTmpBuffer, calCount);
```

- **GeGLU**：`geglu(a, b) = a * gelu(b)`，GELU 作为激活
- **ReGlu**：`reglu(a, b) = a * relu(b)`，ReLU 作为激活
- **SwiGLU**：`swiglu(a, b) = a * swish(b)`，Swish 作为激活
- src0 为线性路径（a），src1 为门控路径（b）
- **SwiGLU 是 LLaMA 等大模型 FFN 层的标准激活**

## 数据类型支持

| 接口 | half | float |
|------|------|-------|
| Gelu/FasterGelu/FasterGeluV2 | Yes | Yes |
| Sigmoid/Silu/Swish | Yes | Yes |
| GeGLU/ReGlu/SwiGLU | Yes | Yes |

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- GLU 变体：src0 和 src1 的 shape 需匹配
- Gelu：输入无范围限制
- Sigmoid：大正/负输入值可能精度损失
- Silu/Swish：x=0 时结果为0，x>0 时近似线性

## 与其他API的关系

- SoftMax 归一化见 [[wiki/static/ascendc/guide/api/high_softmax.md]]
- 基础激活 Relu/LeakyRelu 见 [[wiki/static/ascendc/guide/api/vector_arithmetic_unary.md]]
- 归一化见 [[wiki/static/ascendc/guide/api/high_norm.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/Gelu.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/FasterGelu.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/FasterGeluV2.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GeGLU.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Sigmoid.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Silu.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/SwiGLU.md]]