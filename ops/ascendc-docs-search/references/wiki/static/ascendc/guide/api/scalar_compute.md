---
title: AscendC 标量计算API
ID: wiki_static_ascendc_guide_api_scalar_compute
tags: [ascendc, api, scalar, compute, bit-operations]
sources: ["raw/static/ascendc/asc-devkit/docs/api/README.md lines 55-100", "raw/static/ascendc/asc-devkit/docs/api/context/GetBitCount.md", "raw/static/ascendc/asc-devkit/docs/api/context/CountLeadingZero.md", "raw/static/ascendc/asc-devkit/docs/api/context/ScalarCast.md", "raw/static/ascendc/asc-devkit/docs/api/context/ScalarCountLeadingZero.md", "raw/static/ascendc/asc-devkit/docs/api/context/ScalarGetSFFValue.md", "raw/static/ascendc/asc-devkit/docs/api/context/GetSFFValue.md", "raw/static/ascendc/asc-devkit/docs/api/context/CountBitsCntSameAsSignBit.md"]
created: 2026-06-02
updated: 2026-06-02
---

# AscendC 标量计算API

标量计算API在 Kernel 侧对单个标量值执行位操作、前导零计算和类型转换，是矢量/矩阵运算之外的辅助工具。所有接口均为 `__aicore__` 内联函数，在 AI Core 上直接执行。

## API 总览

| 接口 | 功能 | 函数原型 |
|------|------|----------|
| GetBitCount | 计算uint64_t二进制中0或1的个数 | `template<int countValue> int64_t GetBitCount(uint64_t valueIn)` |
| CountLeadingZero | 计算uint64_t前导0个数 | `int64_t CountLeadingZero(uint64_t valueIn)` |
| GetSFFValue | 获取uint64_t二进制中第一个0/1的位置（从最低位） | `template<int findValue> int64_t GetSFFValue(uint64_t valueIn)` |
| CountBitsCntSameAsSignBit | 计算与符号位相同的连续比特位个数 | `int64_t CountBitsCntSameAsSignBit(uint64_t valueIn)` |
| ScalarCast | 标量数据类型转换（float/half/int32_t/bfloat16_t互转） | `template<typename T, typename U, RoundMode roundMode> U ScalarCast(T valueIn)` |
| Cast(float转half/int32_t) | float标量转half或int32_t | 专用标量Cast变体 |
| Cast(float转bfloat16_t) | float标量转bfloat16_t | 专用标量Cast变体 |
| Cast(bfloat16_t转float) | bfloat16_t标量转float | 专用标量Cast变体 |

> 后4个Cast接口是ScalarCast的专用快捷变体，功能等价但模板参数更少。

## 位操作接口详解

### GetBitCount

计算 `uint64_t` 数字二进制中0或1的个数。

- **模板参数** `countValue`：指定统计0还是1（0=统计零位，1=统计一位）
- **输入** `valueIn`：待统计的uint64_t值
- **返回**：int64_t，统计结果
- **平台**：Atlas A2/A3训练推理、Ascend 950PR/DT、Kirin X90/9030

示例：
```cpp
int64_t oneCount = GetBitCount<1>(0xFF00);  // 统计1的个数 = 8
int64_t zeroCount = GetBitCount<0>(0xFF00); // 统计0的个数 = 56
```

### CountLeadingZero / ScalarCountLeadingZero

计算uint64_t数字从最高位到第一个1之间的连续0的个数。

- **输入** `valueIn`：uint64_t
- **返回**：int64_t，前导0个数
- **区别**：`ScalarCountLeadingZero` 是 `CountLeadingZero` 的新版本（部分平台仅支持Scalar版本）

```cpp
int64_t lz = ScalarCountLeadingZero(0x00100000ULL); // 值为44
```

### GetSFFValue / ScalarGetSFFValue

从最低位（LSB）方向查找uint64_t数字二进制中第一个0或1出现的位置。

- **模板参数** `findValue`：0=找第一个0，1=找第一个1
- **输入** `valueIn`：uint64_t
- **返回**：int64_t，位置索引（从0开始）

```cpp
int64_t pos = GetSFFValue<1>(0x0008ULL); // 从LSB找第一个1 → 位置3
```

### CountBitsCntSameAsSignBit

计算uint64_t数字从最高数值位开始，与符号位相同的连续比特位个数。用于定点数溢出检测。

```cpp
int64_t cnt = CountBitsCntSameAsSignBit(0xFFFFFFFFFFFFFF00ULL);
```

## 标量类型转换接口详解

### ScalarCast

通用的标量数据类型转换接口，支持 float、half、int32_t、bfloat16_t 之间的互转。

```cpp
template <typename T, typename U, RoundMode roundMode>
__aicore__ inline U ScalarCast(T valueIn);
```

- **T**：源数据类型（float/half/int32_t/bfloat16_t）
- **U**：目标数据类型
- **roundMode**：舍入模式（如 `RoundMode::ROUND_HALF_UP`、`ROUND_TOWARD_ZERO` 等）

### 专用Cast变体

| 变体 | 源→目标 | 舍入方式 |
|------|---------|----------|
| Cast(float转half/int32_t) | float → half 或 int32_t | 模板指定RoundMode |
| Cast(float转bfloat16_t) | float → bfloat16_t | 四舍五入到最近偶数 |
| Cast(bfloat16_t转float) | bfloat16_t → float | 直接扩展精度 |

## 与其他API的关系

- 标量计算结果常用于 [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]] 中的标量运算和 [[wiki/static/ascendc/guide/api/data_copy.md]] 中的偏移计算
- 矢量计算中的 Compare/Select 等接口（见后续批次）使用标量比较结果作为掩码输入
- SetQuantScalar 和 SetAntiQuantScalar 属于矢量计算的量化设置类，不在标量计算范围内

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/README.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GetBitCount.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/CountLeadingZero.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ScalarCast.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ScalarCountLeadingZero.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ScalarGetSFFValue.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GetSFFValue.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/CountBitsCntSameAsSignBit.md]]