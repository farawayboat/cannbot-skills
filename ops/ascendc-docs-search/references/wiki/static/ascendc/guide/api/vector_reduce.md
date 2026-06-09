---
title: AscendC 基础API归约运算
ID: wiki_static_ascendc_guide_api_vector_reduce
tags: [ascendc, api, reduce, whole-reduce, block-reduce, pair-reduce, repeat-reduce, shared-tmp-buffer]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/ReduceMax.md lines 1-200", "raw/static/ascendc/asc-devkit/docs/api/context/ReduceMin.md lines 1-200", "raw/static/ascendc/asc-devkit/docs/api/context/ReduceSum.md lines 1-200", "raw/static/ascendc/asc-devkit/docs/api/context/WholeReduceMax.md lines 1-200", "raw/static/ascendc/asc-devkit/docs/api/context/WholeReduceSum.md lines 1-200", "raw/static/ascendc/asc-devkit/docs/api/context/BlockReduceMax.md lines 1-170", "raw/static/ascendc/asc-devkit/docs/api/context/PairReduceSum.md lines 1-200", "raw/static/ascendc/asc-devkit/docs/api/context/RepeatReduceSum.md lines 1-200"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 基础API归约运算

本文汇总 AscendC 基础API（LocalTensor层）的 11 个归约运算接口。归约运算沿指定维度将多个元素聚合为单个值，是 SoftMax/LayerNorm 等高阶算法的核心组成部分。

所有接口流水类型 `PIPE_V`，支持三种调用模式：前n个数据计算（count）、高维切分计算（repeat/stride）、同步计算（sync）。

## 归约分类

| 类型 | 接口 | 功能 | 计算粒度 |
|---|---|---|---|
| **基本归约** | `ReduceMax` | 沿d轴取最大值 | 每repeat归约1个值 |
| | `ReduceMin` | 沿d轴取最小值 | 每repeat归约1个值 |
| | `ReduceSum` | 沿d轴求和 | 每repeat归约1个值 |
| **全量归约** | `WholeReduceMax` | 全部元素取最大值 | 整tensor归约1个值 |
| | `WholeReduceMin` | 全部元素取最小值 | 整tensor归约1个值 |
| | `WholeReduceSum` | 全部元素求和 | 整tensor归约1个值 |
| **分块归约** | `BlockReduceMax` | 每DataBlock(32B)取最大值 | 每32B归约1个值 |
| | `BlockReduceMin` | 每DataBlock取最小值 | 每32B归约1个值 |
| | `BlockReduceSum` | 每DataBlock求和 | 每32B归约1个值 |
| **配对归约** | `PairReduceSum` | 相邻元素对求和(a0+a1,a2+a3,...) | 2元素→1值 |
| **重复归约** | `RepeatReduceSum` | 每repeat内求和(二叉树) | 每repeat归约1个值 |

## 临时空间计算

所有 Reduce 接口需要 `sharedTmpBuffer`（UB 临时空间）。通过 `GetXxxMaxMinTmpSize` 函数计算所需空间：

```c++
// 示例：ReduceSum临时空间计算
uint32_t maxTmpSize = GetReduceSumMaxTmpSize<half, half>(src1Size);
uint32_t minTmpSize = GetReduceSumMinTmpSize<half, half>(src1Size);
```

临时空间大小与数据类型、元素数量、芯片型号相关。计算方式为二叉树两两相加，层数=log₂(N)。

## 支持的数据类型

| 接口 | src类型 | dst类型 |
|---|---|---|
| ReduceMax/Min | half/float/int8/int16/int32/bfloat16 | 同src |
| ReduceSum | half/float/int8/int16/int32/bfloat16 | half/float |
| WholeReduceMax/Min/Sum | half/float/bfloat16 | 同src/half/float |
| BlockReduceMax/Min/Sum | half/float | half/float |
| PairReduceSum | half/float | half/float |
| RepeatReduceSum | half/float | half/float |

## 关键约束

- 32字节对齐：src/dst/sharedTmpBuffer起始地址均需32B对齐
- 地址重叠：src与dst不能重叠；sharedTmpBuffer不能与src/dst重叠
- dst输出宽度：Reduce接口每repeat输出1个值，dst元素数为repeat次数
- 源数据长度：需为2的幂次方（部分接口）

## 与其他API的关系

- C API UB层归约：[[wiki/static/ascendc/guide/api/c_api_vector_compute_cast_reduce_manip.md]]
- 高阶API归约：[[wiki/static/ascendc/guide/api/high_reduce.md]]
- Tiling策略：[[wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md]]
- SoftMax Flash（依赖ReduceMax+ReduceSum）：[[wiki/static/ascendc/guide/api/high_softmax.md]]
- 算术运算：[[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/ReduceMax.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ReduceMin.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ReduceSum.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/WholeReduceMax.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/WholeReduceSum.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/PairReduceSum.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/RepeatReduceSum.md]]