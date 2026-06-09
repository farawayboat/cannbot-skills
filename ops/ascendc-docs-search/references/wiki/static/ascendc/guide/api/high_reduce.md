---
title: AscendC 高阶归约操作API
ID: wiki_static_ascendc_guide_api_high_reduce
tags: [ascendc, api, reduce, sum, mean, max, min]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/ReduceSum-91.md", "raw/static/ascendc/asc-devkit/docs/api/context/ReduceMax-92.md", "raw/static/ascendc/asc-devkit/docs/api/context/ReduceMin-93.md", "raw/static/ascendc/asc-devkit/docs/api/context/ReduceMean.md", "raw/static/ascendc/asc-devkit/docs/api/context/ReduceXorSum.md", "raw/static/ascendc/asc-devkit/docs/api/context/ReduceProd.md", "raw/static/ascendc/asc-devkit/docs/api/context/ReduceAny.md", "raw/static/ascendc/asc-devkit/docs/api/context/ReduceAll.md", "raw/static/ascendc/asc-devkit/docs/api/context/Sum.md", "raw/static/ascendc/asc-devkit/docs/api/context/Mean.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 高阶归约操作API

高阶归约API对多维 LocalTensor **在指定维度上**执行累加、均值、最大/最小值等操作。与基础 WholeReduce/BlockReduce（对整个 repeat 归约）不同，高阶版本支持沿任意轴归约，结果保持其他维度不变。

## API 总览

| 接口 | 运算 | 说明 |
|------|------|------|
| ReduceSum | 指定维度累加 | Σ沿axis |
| ReduceMax | 指定维度求最大值 | max沿axis |
| ReduceMin | 指定维度求最小值 | min沿axis |
| ReduceMean | 指定维度求均值 | avg沿axis |
| ReduceXorSum | Xor后累加 | 异或+求和 |
| ReduceProd | 指定维度求积 | Π沿axis |
| ReduceAny | 指定维度逻辑或 | bool归约 |
| ReduceAll | 指定维度逻辑与 | bool归约 |
| Sum | 末维度累加 | 简化版 |
| Mean | 末维度均值 | 简化版 |

## 调用模式

```cpp
// ReduceXxx 系列（指定维度）
template <typename T, bool isReuseSource = false>
void ReduceXxx(dstTensor, srcTensor, sharedTmpBuffer, calCount, ReduceXxxParams params);
```

- **ReduceXxxParams**：包含 axis（归约维度）等信息
- dstTensor 的 shape 为 srcTensor 去掉归约维度后的结果

```cpp
// Sum/Mean 系列（末维度）
template <typename T, bool isReuseSource = false>
void Sum(dstTensor, srcTensor, sharedTmpBuffer, calCount);
```

- Sum/Mean 固定在**最后一个维度**上归约，无需指定 axis

## 与基础Reduce的区别

| 特性 | 高阶 ReduceXxx | 基础 WholeReduce/BlockReduce |
|------|---------------|------------------------------|
| 归约范围 | 指定维度 | repeat内/整个block |
| 维度保持 | 保持非归约维度 | 输出为标量或1D |
| 临时空间 | sharedTmpBuffer | 无需 |
| 输入形状 | 多维Tensor | 1D连续数据 |

## 数据类型支持

| 接口 | half | float | int32_t |
|------|------|-------|---------|
| ReduceSum/ReduceMean | Yes | Yes | — |
| ReduceMax/ReduceMin | Yes | Yes | — |
| ReduceXorSum | — | — | int16_t/int32_t |
| ReduceProd | Yes | Yes | — |
| ReduceAny/ReduceAll | uint8_t(src) | — | — |
| Sum/Mean | Yes | Yes | — |

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- 归约维度 axis 需为合法维度索引
- dstTensor 的 shape 需与归约后的结果 shape 匹配
- ReduceXorSum：先按位异或再累加，仅支持整数类型
- ReduceAny/ReduceAll：输入为 uint8_t 布尔类型
- Sum/Mean 仅在最后一个维度上归约

## 与其他API的关系

- 基础归约 WholeReduce/BlockReduce 见 [[wiki/static/ascendc/guide/api/vector_arithmetic_unary.md]]（ReduceSum等）
- Norm 归一化使用 Welford 算法见 [[wiki/static/ascendc/guide/api/high_norm.md]]
- 排序/过滤见 [[wiki/static/ascendc/guide/api/high_sort_filter.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/ReduceSum-91.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ReduceMax-92.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ReduceMin-93.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ReduceMean.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ReduceXorSum.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ReduceProd.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Sum.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Mean.md]]