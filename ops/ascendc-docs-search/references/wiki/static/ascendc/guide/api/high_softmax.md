---
title: AscendC 高阶SoftMax API
ID: wiki_static_ascendc_guide_api_high_softmax
tags: [ascendc, api, softmax, flash, logsoftmax]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/SoftMax.md", "raw/static/ascendc/asc-devkit/docs/api/context/LogSoftMax.md", "raw/static/ascendc/asc-devkit/docs/api/context/AdjustSoftMaxRes.md", "raw/static/ascendc/asc-devkit/docs/api/context/SimpleSoftMax.md", "raw/static/ascendc/asc-devkit/docs/api/context/SoftmaxFlash.md", "raw/static/ascendc/asc-devkit/docs/api/context/SoftmaxFlashV2.md", "raw/static/ascendc/asc-devkit/docs/api/context/SoftmaxFlashV3.md", "raw/static/ascendc/asc-devkit/docs/api/context/SoftmaxGrad.md", "raw/static/ascendc/asc-devkit/docs/api/context/SoftmaxGradFront.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 高阶SoftMax API

SoftMax API 族提供标准 SoftMax、LogSoftMax 及 **Flash 系列**增强版本。Flash 系列对应 FlashAttention 算法：V1 支持增量更新，V2 对应 FA-2，V3 对应 **PASA** 算法。是 Transformer 注意力机制的核心组件。

## API 总览

| 接口 | 运算 | 对应算法 |
|------|------|----------|
| SoftMax | 标准softmax | 基础 |
| LogSoftMax | log(softmax) | 基础（数值稳定） |
| SimpleSoftMax | 已知sum/max做softmax | 降算力版 |
| AdjustSoftMaxRes | 调整softmax结果 | 后处理 |
| SoftmaxFlash | 增量更新softmax | FlashAttention V1 |
| SoftmaxFlashV2 | 增强版softmax | FA-2 |
| SoftmaxFlashV3 | PASA算法softmax | PASA |
| SoftmaxGrad | softmax反向梯度 | 训练 |
| SoftmaxGradFront | softmax反向前处理 | 训练 |

## SoftMax / LogSoftMax

```cpp
template <typename T, bool isReuseSource = false>
void SoftMax(dstTensor, srcTensor, sharedTmpBuffer, params);

template <typename T, bool isReuseSource = false>
void LogSoftMax(dstTensor, srcTensor, sharedTmpBuffer, params);
```

- 按行做 softmax：`softmax(x_i) = exp(x_i) / Σexp(x_j)`
- **LogSoftMax**：`log_softmax(x_i) = x_i - max(x) - log(Σexp(x_j - max(x)))`
- LogSoftMax 数值更稳定，避免 exp 溢出

## Flash 系列

Flash 系列支持**增量计算**，利用前一次的 sum/max 更新当前结果：

### SoftmaxFlash（V1）

```cpp
void SoftmaxFlash(dst, src, sumTensor, maxTensor, sharedTmpBuffer, params);
```

- 可根据上一次 sum/max 更新本次 softmax 结果
- 输出：softmax 结果 + 当前 sum/max（供下次使用）

### SoftmaxFlashV2（FA-2）

对应 FlashAttention-2 算法，优化了增量更新的计算流程。

### SoftmaxFlashV3（PASA）

对应 Softmax **PASA**（Pipeline Attention with Sparse Alignment）算法，进一步优化性能。

## 辅助接口

- **SimpleSoftMax**：已知 sum 和 max，直接做 softmax 计算（省去 max/reduce-sum 步骤）
- **AdjustSoftMaxRes**：对 softmax 结果做后处理，调整指定位置的值
- **SoftmaxGrad**：softmax 反向传播梯度计算
- **SoftmaxGradFront**：反向传播的前处理步骤

## 数据类型支持

| 接口 | half | float |
|------|------|-------|
| SoftMax/LogSoftMax | Yes | Yes |
| Flash系列 | Yes | Yes |
| SimpleSoftMax | Yes | Yes |
| SoftmaxGrad | Yes | Yes |

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- SoftMax：按行计算，每行元素数需满足对齐要求
- Flash系列：需提供前次的 sum/max Tensor，shape需匹配
- SoftmaxFlashV3 仅部分平台支持（需确认）
- SoftMax 输出 sum/max Tensor 可供 Flash 系列使用

## 与其他API的关系

- 归一化见 [[wiki/static/ascendc/guide/api/high_norm.md]]
- 激活函数见 [[wiki/static/ascendc/guide/api/high_activation.md]]
- Matmul 见 [[wiki/static/ascendc/guide/api/high_compute.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/SoftMax.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/LogSoftMax.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/SoftmaxFlash.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/SoftmaxFlashV2.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/SoftmaxFlashV3.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/SoftmaxGrad.md]]