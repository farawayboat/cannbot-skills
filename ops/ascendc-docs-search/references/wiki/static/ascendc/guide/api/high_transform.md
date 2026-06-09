---
title: AscendC 高阶张量变换与索引计算API
ID: wiki_static_ascendc_guide_api_high_transform
tags: [ascendc, api, transpose, broadcast, pad, arange]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/Transpose-97.md", "raw/static/ascendc/asc-devkit/docs/api/context/TransData.md", "raw/static/ascendc/asc-devkit/docs/api/context/Broadcast.md", "raw/static/ascendc/asc-devkit/docs/api/context/Pad.md", "raw/static/ascendc/asc-devkit/docs/api/context/UnPad.md", "raw/static/ascendc/asc-devkit/docs/api/context/Fill-98.md", "raw/static/ascendc/asc-devkit/docs/api/context/Arange-95.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 高阶张量变换与索引计算API

张量变换API提供数据布局转换、广播、填充、序列生成等操作，用于调整 Tensor 的形状和排布以适配不同计算需求。

## API 总览

| 接口 | 运算 | 说明 |
|------|------|------|
| Transpose | 数据排布+Reshape | 高阶版转置 |
| TransData | 格式转换 | NCHW→NC1HWC0等 |
| Broadcast | 广播扩展 | 将输入按输出shape广播 |
| Pad | width方向填充 | pad到32B对齐 |
| UnPad | width方向去填充 | 去掉pad数据 |
| Fill | 初始化为指定值 | Global/Local Tensor填充 |
| Arange | 等差数列生成 | 给定start/step/length |

## Transpose / TransData

### Transpose（高阶版）

```cpp
template <typename T, bool isReuseSource = false>
void Transpose(dstTensor, srcTensor, sharedTmpBuffer, params);
```

- 对输入数据进行排布调整及 Reshape
- 高阶版支持更灵活的转置配置（比基础版16x16限制更宽）

### TransData

```cpp
template <typename T, bool isReuseSource = false>
void TransData(dstTensor, srcTensor, sharedTmpBuffer, params);
```

- 将输入数据排布格式转换为目标排布格式
- 支持 NCHW → NC1HWC0、NZ → ND 等格式转换

## Broadcast

```cpp
template <typename T, bool isReuseSource = false>
void Broadcast(dstTensor, srcTensor, sharedTmpBuffer, params);
```

- 将输入按照输出 shape 进行广播
- 输入 shape 的每个维度需为1或与输出相同

## Pad / UnPad

```cpp
void Pad(dstTensor, srcTensor, sharedTmpBuffer, calCount);
void UnPad(dstTensor, srcTensor, sharedTmpBuffer, calCount);
```

- **Pad**：对 height*width 二维 Tensor 在 width 方向 pad 到 32B 对齐
- **UnPad**：去掉 width 方向的 pad 数据，恢复原始宽度

## Fill

```cpp
void Fill(dstTensor, scalarValue, sharedTmpBuffer, calCount);
```

- 将 Tensor 初始化为指定值
- 高阶版 Fill 支持更广泛的 TPosition（包括 GM）

## Arange

```cpp
template <typename T>
void Arange(dstTensor, start, step, count, sharedTmpBuffer);
```

- 给定起始值（start）、等差值（step）和长度（count）
- 生成等差数列：`[start, start+step, start+2*step, ...]`
- 数据类型：int32_t/float/half

## 数据类型支持

| 接口 | half | float | int32_t |
|------|------|-------|---------|
| Transpose/TransData | Yes | Yes | Yes |
| Broadcast | Yes | Yes | — |
| Pad/UnPad | Yes | Yes | — |
| Fill | Yes | Yes | Yes |
| Arange | Yes | Yes | Yes |

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- Transpose：输入输出 shape 需满足转置关系
- TransData：格式转换需指定源和目标排布格式
- Broadcast：输入维度需满足广播规则（为1或与输出相同）
- Pad：width 方向 pad 值默认为0
- Arange：count 不能超过 dstTensor 容量

## 与其他API的关系

- 基础 Transpose（16x16）见 [[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]]（数据转换类）
- 基础 Duplicate/CreateVecIndex 见 [[wiki/static/ascendc/guide/api/vector_arithmetic_unary.md]]（数据填充/索引）
- 排序/过滤见 [[wiki/static/ascendc/guide/api/high_sort_filter.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/Transpose-97.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/TransData.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Broadcast.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Pad.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/UnPad.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Fill-98.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Arange-95.md]]