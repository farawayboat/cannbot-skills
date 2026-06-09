---
title: AscendC 基础API数据填充
ID: wiki_static_ascendc_guide_api_vector_data_fill
tags: [ascendc, api, duplicate, brcb, create-vec-index, broadcast, fill]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/Duplicate.md lines 1-200", "raw/static/ascendc/asc-devkit/docs/api/context/Brcb.md lines 1-200", "raw/static/ascendc/asc-devkit/docs/api/context/CreateVecIndex.md lines 1-200"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 基础API数据填充

本文汇总 AscendC 基础API中 3 个数据填充接口：Duplicate（变量/立即数填充）、Brcb（广播填充）、CreateVecIndex（索引序列生成）。

## Duplicate — 变量/立即数填充

将标量值或立即数填充到 LocalTensor 的每个元素位置。

**4种函数原型**：
1. 前n个（标量值）：`void Duplicate(LocalTensor<T>& dst, T value, uint32_t count)`
2. 前n个（Tensor源）：`void Duplicate(LocalTensor<T>& dst, LocalTensor<T>& src, uint32_t count)` — src仅1个元素
3. 高维切分（mask逐比特）：`void Duplicate(LocalTensor<T>& dst, T value, uint32_t count, uint8_t mask[8])`
4. 高维切分（连续模式）：`void Duplicate(LocalTensor<T>& dst, T value, uint32_t count, bool isContinuousMask)`

**支持的数据类型**：half/float/int8/int16/int32/int64/bfloat16/uint8/uint16/uint32/uint64

**典型用途**：初始化tensor为常量值（如0/1/-inf），配合归约运算设置初始值。

## Brcb — 广播填充

从 src 中取 8 个元素，每个元素广播填充到 1 个 DataBlock（32B），共填充 repeat 次。

**函数原型**：
```c++
void Brcb(LocalTensor<T>& dst, LocalTensor<T>& src, int32_t repeat, const BrcbParams& params)
```

**仅高维切分模式**：不支持前n个数据计算模式。

**关键参数**：
- `dstBlockStride`：目标相邻DataBlock间步进（元素数）
- `dstRepeatStride`：目标相邻repeat间步进（元素数）
- `repeat`：广播次数

**支持的数据类型**：uint16/int16/half（按芯片型号）

**关键约束**：不支持 src==dst；src仅8个元素；dst必须32B对齐。

## CreateVecIndex — 索引序列生成

生成指定范围内的连续整数序列，用于 Gather 的 index 输入。

**函数原型**：
```c++
void CreateVecIndex(LocalTensor<int32_t>& dst, int32_t start, int32_t step, uint32_t count)
```

生成规则：`dst[i] = start + i * step`

**典型用途**：配合 Gather 实现连续偏移收集。

**关键约束**：dst必须32B对齐；count为元素个数。

## 填充模式对比

| 接口 | 源 | 目标 | 适用场景 |
|---|---|---|---|
| Duplicate | 标量值/1元素Tensor | 全部元素 | 常量初始化（0/1/-inf） |
| Brcb | 8个元素 | 每元素→32B块 | 小规模广播（bias展开） |
| CreateVecIndex | start+step参数 | 整数序列 | Gather索引生成 |

## 与其他API的关系

- 归约运算（Duplicate设置初始值）：[[wiki/static/ascendc/guide/api/vector_reduce.md]]
- Gather收集：[[wiki/static/ascendc/guide/api/vector_data_transform.md]]
- 掩码控制：[[wiki/static/ascendc/guide/api/vector_mask_control.md]]
- 精度转换：[[wiki/static/ascendc/guide/api/vector_cast.md]]
- C API数据操作（brcb/duplicate/gather）：[[wiki/static/ascendc/guide/api/c_api_vector_compute_cast_reduce_manip.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/Duplicate.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Brcb.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/CreateVecIndex.md]]