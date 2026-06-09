---
title: AscendC 高阶排序与数据过滤API
ID: wiki_static_ascendc_guide_api_high_sort_filter
tags: [ascendc, api, topk, sort, select, dropout, clamp]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/TopK.md", "raw/static/ascendc/asc-devkit/docs/api/context/Concat.md", "raw/static/ascendc/asc-devkit/docs/api/context/Extract.md", "raw/static/ascendc/asc-devkit/docs/api/context/Sort.md", "raw/static/ascendc/asc-devkit/docs/api/context/MrgSort-94.md", "raw/static/ascendc/asc-devkit/docs/api/context/Select-96.md", "raw/static/ascendc/asc-devkit/docs/api/context/DropOut.md", "raw/static/ascendc/asc-devkit/docs/api/context/ClampMax.md", "raw/static/ascendc/asc-devkit/docs/api/context/ClampMin.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 高阶排序与数据过滤API

排序与过滤API提供 TopK 查找、Sort/MrgSort 排序、Select/DropOut 数据选择与过滤、ClampMax/ClampMin 值域裁剪等功能。

## API 总览

### 排序类（B35）

| 接口 | 运算 | 说明 |
|------|------|------|
| TopK | 前k个最大/最小值 | 输出 value + index |
| Concat | 合入排序目标 | Sort预处理 |
| Extract | 提取排序结果 | Sort后处理 |
| Sort | 降序排序 | 每次排32个数 |
| MrgSort | 多路归并排序 | 4路归并 |

### 过滤类（B36）

| 接口 | 运算 | 说明 |
|------|------|------|
| Select | 条件选择 | 根据maskTensor选取元素 |
| DropOut | 随机丢弃 | 根据maskTensor过滤 |
| ClampMax | 上限裁剪 | 大于scalar→scalar |
| ClampMin | 下限裁剪 | 小于scalar→scalar |

## 排序流程

排序操作通常组合使用 **Concat → Sort → MrgSort → Extract**：

```cpp
// 1. Concat：将源数据合入排序目标
void Concat(concatLocal, srcLocal, sharedTmpBuffer, calCount);

// 2. Sort：对每组数据排序（每次32个数）
void Sort(sortLocal, srcLocal, sharedTmpBuffer, calCount);

// 3. MrgSort：多路归并已排序的队列
void MrgSort(dstLocal, srcLocal..., sharedTmpBuffer, params);

// 4. Extract：从排序结果中提取value和index
void Extract(valueLocal, indexLocal, sortLocal, sharedTmpBuffer, calCount);
```

> 此流程源自 Region Proposal Network（RPN）的排序需求。

## TopK

获取最后一个维度的前k个最大/最小值及索引：

```cpp
template <typename T, bool isReuseSource = false>
void TopK(dstValueTensor, dstIndexTensor, srcTensor, k, sharedTmpBuffer, params);
```

- **k**：取前k个值
- 输出两个Tensor：value（值）和 index（索引）
- 支持最大值和最小值模式

## 过滤接口

### Select（高阶版）

与基础 Select 不同，高阶版根据 **maskTensor**（非bit位）选取元素：

```cpp
void Select(dstTensor, src0Tensor, src1Tensor, maskTensor, sharedTmpBuffer, calCount);
```

- maskTensor 为 `LocalTensor<uint8_t>`（非bit mask）
- mask=1 → 取src0，mask=0 → 取src1

### DropOut

根据 maskTensor 对源操作数过滤：

```cpp
void DropOut(dstTensor, srcTensor, maskTensor, sharedTmpBuffer, calCount);
```

- mask=1 → 保留src值，mask=0 → 输出0

### ClampMax / ClampMin

```cpp
void ClampMax(dstTensor, srcTensor, scalar, sharedTmpBuffer, calCount);
void ClampMin(dstTensor, srcTensor, scalar, sharedTmpBuffer, calCount);
```

- ClampMax：`dst = min(src, scalar)`（超过上限→scalar）
- ClampMin：`dst = max(src, scalar)`（低于下限→scalar）

## 数据类型支持

| 接口 | half | float | int32_t |
|------|------|-------|---------|
| TopK | Yes | Yes | — |
| Sort/MrgSort | Yes | Yes | — |
| Select/DropOut | Yes | Yes | — |
| ClampMax/ClampMin | Yes | Yes | — |

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- TopK：k值需 ≤ 最后一个维度的大小
- Sort：每次处理32个元素
- MrgSort：最多4路归并
- DropOut：maskTensor 与 srcTensor shape需匹配
- ClampMax/ClampMin：scalar 为编译期常量或 LocalTensor 单点

## 与其他API的关系

- 基础比较/选择 Compare/Select 见 [[wiki/static/ascendc/guide/api/vector_compare_select.md]]
- 基础 Max/Min 见 [[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]]
- 归约操作见 [[wiki/static/ascendc/guide/api/high_reduce.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/TopK.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Sort.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/MrgSort-94.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Select-96.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/DropOut.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ClampMax.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ClampMin.md]]