---
title: AscendC 矢量比较与选择API
ID: wiki_static_ascendc_guide_api_vector_compare_select
tags: [ascendc, api, vector, compare, select, max, min, gathermask]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/Compare.md", "raw/static/ascendc/asc-devkit/docs/api/context/Compare（结果存入寄存器）.md", "raw/static/ascendc/asc-devkit/docs/api/context/Compares.md", "raw/static/ascendc/asc-devkit/docs/api/context/Select.md", "raw/static/ascendc/asc-devkit/docs/api/context/GatherMask.md", "raw/static/ascendc/asc-devkit/docs/api/context/Max.md", "raw/static/ascendc/asc-devkit/docs/api/context/Min.md", "raw/static/ascendc/asc-devkit/docs/api/context/Maxs.md", "raw/static/ascendc/asc-devkit/docs/api/context/Mins.md"]
created: 2026-06-02
updated: 2026-06-02
---

# AscendC 矢量比较与选择API

比较与选择API提供逐元素比较、极值选取和数据筛选功能。比较结果以 bit-packed 形式输出（结果为真→对应比特位=1），选择接口根据掩码从两个源操作数中选取元素。所有接口均为 `__aicore__` 内联函数。

## API 总览

| 接口 | 运算 | 结果类型 | 操作数模式 |
|------|------|----------|-----------|
| Compare | 逐元素比较（6种模式） | bit-packed uint8_t | tensor vs tensor |
| Compare(reg) | 逐元素比较→寄存器 | cmpMask寄存器 | tensor vs tensor |
| Compares | 逐元素比较（6种模式） | bit-packed uint8_t | tensor vs scalar |
| Max | 逐元素最大值 | 同源类型 | tensor vs tensor |
| Min | 逐元素最小值 | 同源类型 | tensor vs tensor |
| Maxs | 逐元素最大值 | 同源类型 | tensor vs scalar |
| Mins | 逐元素最小值 | 同源类型 | tensor vs scalar |
| Select | 根据selMask选取元素 | 同源类型 | selMask + src0/src1 |
| GatherMask | 以掩码收集元素 | 同源类型 | tensor + pattern |

## 比较接口详解

### CMPMODE 比较模式枚举

所有比较接口（Compare/Compares）支持 6 种比较模式：

| CMPMODE | 含义 |
|---------|------|
| LT | 小于 (src0 < src1) |
| GT | 大于 (src0 > src1) |
| GE | 大于等于 (src0 >= src1) |
| EQ | 等于 (src0 == src1) |
| NE | 不等于 (src0 != src1) |
| LE | 小于等于 (src0 <= src1) |

### Compare（结果存入LocalTensor）

```cpp
// Whole tensor（运算符重载）
dst = src0 < src1;  // LT模式

// First-n
template <typename T, typename U>
void Compare(dst, src0, src1, CMPMODE cmpMode, count);

// Mask逐bit / 连续
template <typename T, typename U, bool isSetMask = true>
void Compare(dst, src0, src1, CMPMODE cmpMode, mask/mask[], repeatTime, BinaryRepeatParams);
```

- **dst类型U**：uint8_t 或 int8_t（A2/A3/950PR/DT），uint8_t（Kirin）
- **src类型T**：half/float（所有CMPMODE），int32_t（仅EQ）— 通用平台
- **950PR/DT扩展**：int8_t/uint8_t/int16_t/uint16_t/bfloat16_t/uint32_t/int64_t/uint64_t/double（部分仅first-n）

### Compare（结果存入寄存器）

```cpp
// 仅Mask模式，无first-n/whole tensor
template <typename T, bool isSetMask = true>
void Compare(src0, src1, CMPMODE cmpMode, mask/mask[], BinaryRepeatParams);
```

- 结果写入128位 cmpMask 寄存器，通过 `GetCmpMask` 获取
- repeat 默认=1（256B/指令），无 repeatTime 参数
- **平台**：950PR/DT、A3、A2（Kirin不支持）
- **数据类型**：half/float

### Compares（tensor vs scalar）

```cpp
// First-n
template <typename T, typename U>
void Compares(dst, src0, src1Scalar, CMPMODE cmpMode, count);

// Mask逐bit / 连续（使用UnaryRepeatParams）
void Compares(dst, src0, src1Scalar, CMPMODE cmpMode, mask/mask[], repeatTime, UnaryRepeatParams);
```

- 无 whole tensor 运算符重载
- 数据类型同 Compare；950PR/DT 扩展包括 double（仅EQ）

## 极值接口详解

### Max / Min（tensor vs tensor）

```cpp
// First-n
template <typename T> void Max(dst, src0, src1, count);

// Mask逐bit / 连续
template <typename T, bool isSetMask = true>
void Max(dst, src0, src1, mask/mask[], repeatTime, BinaryRepeatParams);
```

| 平台 | 支持类型 | 限制 |
|------|----------|------|
| 950PR/DT | int8_t/uint8_t/int16_t/uint16_t/half/bfloat16_t/int32_t/uint32_t/float/int64_t/uint64_t | int8_t/uint8_t/int64_t/uint64_t 仅first-n |
| A2/A3/Kirin | half/int16_t/int32_t/float | 无限制 |

### Maxs / Mins（tensor vs scalar）

```cpp
// First-n
template <typename T> void Maxs(dst, src, scalarValue, count);

// Mask逐bit / 连续（使用UnaryRepeatParams）
template <typename T, bool isSetMask = true>
void Maxs(dst, src, scalarValue, mask/mask[], repeatTime, UnaryRepeatParams);

// TensorTrait重载（U类型scalarValue）
template <typename T, typename U, bool isSetMask = true, ...enable_if...>
void Maxs(dst, src, scalarValue, ...);
```

- 数据类型支持同 Max/Min
- `isSetMask=false`：需外部 SetMaskNorm/SetMaskCount + SetVectorMask

## 选择接口详解

### Select

根据 selMask 比特位从 src0（bit=1）或 src1（bit=0）选取元素：

```cpp
// SELMODE枚举
VSEL_CMPMASK_SPR (0)    // 固定selMask，每repeat使用相同截断比特
VSEL_TENSOR_SCALAR_MODE (1) // tensor+scalar，selMask连续消耗
VSEL_TENSOR_TENSOR_MODE (2) // tensor+tensor，selMask连续消耗
```

- **8种调用形式**：first-n × (Mode0/1/2) + mask × (Mode1/2) + no-mask × (Mode1/2)
- **dst/src0/src1类型**：half/float（通用）；950PR/DT扩展更多类型
- **selMask类型**：uint8_t/uint16_t/uint32_t/uint64_t
- **A2/A3约束**：Mode 1/2需预留8K Unified Buffer临时空间

### GatherMask

以内置模式(1-7)或用户定义的Tensor为收集掩码，从src0选取元素写入dst：

```cpp
// 内置模式
template <typename T, GatherMaskMode mode = defaultGatherMaskMode>
void GatherMask(dst, src0, uint8_t src1Pattern, reduceMode, mask, GatherMaskParams, rsvdCnt);

// 用户定义
template <typename T, typename U, GatherMaskMode mode = defaultGatherMaskMode>
void GatherMask(dst, src0, src1PatternTensor, reduceMode, mask, GatherMaskParams, rsvdCnt);
```

- **内置模式值1-7**：0101.../1010.../0001.../0010.../0100.../1000.../1111...
- **reduceMode=false**：Normal模式，每repeat处理256B；**reduceMode=true**：Counter模式，每repeat处理mask个元素
- **rsvdCnt**：输出保留元素数量
- **平台**：950PR/DT、A3、A2（Kirin不支持）
- Counter模式调用后需手动重置为Counter模式

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- Compare whole tensor 运算符：src需256字节对齐
- Compare/Compares first-n：count需256字节对齐
- dst/src 数据类型必须一致（Max/Min/Maxs/Mins）；Compare的dst为uint8_t bit-packed
- 950PR/DT 的 first-n 中 isSetMask 不生效
- A2/A3/Kirin 的 mask 参数在部分接口中为保留参数（不生效）

## 与其他API的关系

- 矢量算术运算见 [[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]]、[[wiki/static/ascendc/guide/api/vector_arithmetic_unary.md]]
- Compare结果可作为 Select/GatherMask 的 selMask 输入
- 高阶API的 ClampMax/ClampMin（数据过滤）见后续批次
- [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]] 定义 LocalTensor

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/Compare.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Compare（结果存入寄存器）.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Compares.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Select.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GatherMask.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Max.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Min.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Maxs.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Mins.md]]