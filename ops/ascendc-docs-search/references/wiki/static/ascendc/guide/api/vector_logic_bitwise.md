---
title: AscendC 矢量逻辑与位运算API
ID: wiki_static_ascendc_guide_api_vector_logic_bitwise
tags: [ascendc, api, vector, logic, bitwise, and, or, not, shift]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/Not.md", "raw/static/ascendc/asc-devkit/docs/api/context/And.md", "raw/static/ascendc/asc-devkit/docs/api/context/Or.md", "raw/static/ascendc/asc-devkit/docs/api/context/ShiftLeft-10.md", "raw/static/ascendc/asc-devkit/docs/api/context/ShiftRight-11.md", "raw/static/ascendc/asc-devkit/docs/api/context/Ands.md", "raw/static/ascendc/asc-devkit/docs/api/context/Ors.md"]
created: 2026-06-02
updated: 2026-06-02
---

# AscendC 矢量逻辑与位运算API

逻辑与位运算API对 LocalTensor 逐元素执行按位取反（Not）、按位与（And）、按位或（Or）、左移（ShiftLeft）、右移（ShiftRight）运算，以及对应的标量变体（Ands/Ors）。所有接口均为 `__aicore__` 内联函数，在 AI Core Vector 计算单元上执行。

## API 总览

| 接口 | 运算 | 操作数模式 | Whole Tensor | RepeatParams | 标量变体 |
|------|------|-----------|-------------|-------------|---------|
| Not | `dst = ~src` | 一元 | 无 | Unary | — |
| And | `dst = src0 & src1` | 二元 | `dst = src0 & src1` | Binary | Ands |
| Or | `dst = src0 | src1` | 二元 | `dst = src0 | src1` | Binary | Ors |
| ShiftLeft | `dst = src << scalar` | 一元+标量 | 无 | Unary | — |
| ShiftRight | `dst = src >> scalar` | 一元+标量 | 无 | Unary | — |
| Ands | `dst = src & scalar` | 灵活标量 | 无 | Unary | — |
| Ors | `dst = src | scalar` | 灵活标量 | 无 | Unary | — |

> Ands/Ors **仅支持 Ascend 950PR/950DT**，不支持 A2/A3/Kirin。ShiftLeft/ShiftRight 不支持 Kirin。

## 一元位运算

### Not（按位取反）

```cpp
// First-n
template <typename T> void Not(dst, src, count);

// Mask逐bit / 连续
template <typename T, bool isSetMask = true>
void Not(dst, src, mask/mask[], repeatTime, UnaryRepeatParams);
```

**数据类型**：int16_t/uint16_t（通用平台）；950PR/DT扩展 int8_t/uint8_t/int32_t/uint32_t/int64_t/uint64_t（uint8_t/int8_t/uint64_t/int64_t 仅first-n）

### ShiftLeft（左移）

```cpp
// First-n
template <typename T, bool isSetMask = true>
void ShiftLeft(dst, src, scalarValue, count);

// Mask逐bit / 连续
template <typename T, bool isSetMask = true>
void ShiftLeft(dst, src, scalarValue, mask/mask[], repeatTime, UnaryRepeatParams);
```

- scalarValue：左移位数，必须≥0
- A2/A3：16位类型 scalar∈[0,16]，32位类型 scalar∈[0,32]
- 950PR/DT：超类型位宽→dst全零
- **平台**：950PR/DT、A3、A2（**Kirin不支持**）
- **TensorTrait重载**：支持U类型scalarValue（PrimT<T>==U）

### ShiftRight（右移）

与 ShiftLeft 结构相同，额外参数 `roundEn`（bool，默认false）：

```cpp
// Mask模式额外参数
template <typename T, bool isSetMask = true>
void ShiftRight(dst, src, scalarValue, mask/mask[], repeatTime, UnaryRepeatParams, bool roundEn = false);
```

- 无符号类型：逻辑右移（高位补0）
- 有符号类型：算术右移（高位补符号位）
- **roundEn**：舍入开关，仅对 int16_t/int32_t 有效。丢弃位为1时结果+1
- **950PR/DT不支持roundEn**（只能false）
- 950PR/DT：超位宽→逻辑右移全零；算术右移正数→0，负数→-1

## 二元位运算

### And / Or（按位与/或）

```cpp
// Whole tensor（运算符重载）
dst = src0 & src1;  // And
dst = src0 | src1;  // Or

// First-n
template <typename T> void And(dst, src0, src1, count);

// Mask逐bit / 连续
template <typename T, bool isSetMask = true>
void And(dst, src0, src1, mask/mask[], repeatTime, BinaryRepeatParams);
```

**数据类型**：int16_t/uint16_t（通用平台）；950PR/DT扩展 int8_t/uint8_t/int32_t/uint32_t/int64_t/uint64_t（部分仅first-n）

**uint32_t/int32_t特殊约束**：A2/A3的mask模式编译报错，需用 ReinterpretCast 转为 uint16_t/int16_t 再调用。

## 标量位运算

### Ands / Ors（矢量与标量按位与/或）

```cpp
// First-n（灵活标量位置）
template <typename T, bool isSetMask = true, const BinaryConfig& config = DEFAULT_BINARY_CONFIG>
void Ands(dst, src0, src1, count);

// BinaryConfig控制标量位置
struct BinaryConfig { int8_t scalarTensorIndex = 1; }; // 0=标量在左，1=标量在右
```

- **仅 950PR/DT 支持**，A2/A3/Kirin 不支持
- 数据类型：int16_t/uint16_t/int64_t/uint64_t（int64_t/uint64_t 仅first-n）
- 标量可为纯值或 LocalTensor 单点元素（idx必须为编译期常量）
- 使用 UnaryRepeatParams（非Binary）

## 数据类型汇总

### 通用平台（Atlas A2/A3、Kirin X90/9030）

| 接口 | int16_t | uint16_t | int32_t | uint32_t |
|------|---------|----------|---------|----------|
| Not | Yes | Yes | — | — |
| And/Or | Yes | Yes | mask受限 | mask受限 |
| ShiftLeft/ShiftRight | Yes | Yes | Yes | Yes |

> A2/A3 的 And/Or 对 int32_t/uint32_t mask模式需 ReinterpretCast 降级为 int16_t/uint16_t。

### Ascend 950PR/Ascend 950DT 扩展

| 接口 | 扩展类型 | 限制 |
|------|----------|------|
| Not | int8_t/uint8_t/int32_t/uint32_t/int64_t/uint64_t | int8_t/uint8_t/int64_t/uint64_t 仅first-n |
| And/Or | int8_t/uint8_t/int32_t/uint32_t/int64_t/uint64_t | 同Not |
| ShiftLeft/ShiftRight | int8_t/uint8_t/int64_t/uint64_t | 同Not |
| Ands/Ors | int64_t/uint64_t | 仅first-n |

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- TPosition：VECIN/VECCALC/VECOUT
- src 与 dst 数据类型必须一致
- 950PR/DT first-n 中 isSetMask 不生效（保持默认）
- Ands/Ors 标量位运算：两操作数必须有一个为矢量，不支持两标量运算
- Ands/Ors 地址重叠：单次repeat 100%重叠；多次repeat不允许依赖重叠；标量单点不允许与目的重叠

## 与其他API的关系

- 矢量算术运算见 [[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]]、[[wiki/static/ascendc/guide/api/vector_arithmetic_unary.md]]
- 比较与选择见 [[wiki/static/ascendc/guide/api/vector_compare_select.md]]
- 高阶API LogicalAnd/LogicalOr/LogicalXor/BitwiseAnd/BitwiseOr/BitwiseXor 见 B23 批次
- [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]] 定义了 LocalTensor

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/Not.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/And.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Or.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ShiftLeft-10.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ShiftRight-11.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Ands.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Ors.md]]