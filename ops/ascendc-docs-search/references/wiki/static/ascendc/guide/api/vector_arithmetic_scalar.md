---
title: AscendC 矢量算术运算API（标量）
ID: wiki_static_ascendc_guide_api_vector_arithmetic_scalar
tags: [ascendc, api, vector, arithmetic, adds, muls, subs, divs, axpy, scalar]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/Adds.md", "raw/static/ascendc/asc-devkit/docs/api/context/Muls.md", "raw/static/ascendc/asc-devkit/docs/api/context/Subs.md", "raw/static/ascendc/asc-devkit/docs/api/context/Divs.md", "raw/static/ascendc/asc-devkit/docs/api/context/Axpy.md"]
created: 2026-06-02
updated: 2026-06-02
---

# AscendC 矢量算术运算API（标量）

矢量标量算术运算API对 LocalTensor 逐元素与标量值执行加（Adds）、乘（Muls）、减（Subs）、除（Divs）和融合乘加（Axpy）运算。所有接口均为 `__aicore__` 内联函数，在 AI Core Vector 计算单元上执行。

## API 总览

| 接口 | 运算 | 标量位置 | 平台范围 | 特殊配置 |
|------|------|----------|----------|----------|
| Adds | `dst = src + scalarValue` | 标量在后 | 全平台 | 无 |
| Muls | `dst = src * scalarValue` | 标量在后 | 全平台 | 无 |
| Subs | `dst = src0 - src1(标量)` | 标量前/后 | **仅 950PR/DT** | BinaryConfig |
| Divs | `dst = src0 / src1(标量)` | 标量前/后 | **仅 950PR/DT** | BinaryConfig |
| Axpy | `dst[i] = src[i]*scalar + dst[i]` | 标量在中间 | 全平台 | 无 |

> Subs/Divs 仅支持 Ascend 950PR/Ascend 950DT。Adds/Muls 也有"灵活标量位置"变体（仅 950PR/DT），支持标量在前或在后。

## 调用模式

### Adds / Muls（传统标量形式）

3种调用模式（标量固定为右操作数）：

```cpp
// First N
template <typename T, bool isSetMask = true>
void Adds(dst, src, scalarValue, count);

// Mask逐bit
template <typename T, bool isSetMask = true>
void Adds(dst, src, scalarValue, mask[], repeatTime, UnaryRepeatParams);

// Mask连续
template <typename T, bool isSetMask = true>
void Adds(dst, src, scalarValue, mask, repeatTime, UnaryRepeatParams);
```

- 无 whole tensor 运算符重载形式
- `scalarValue` 数据类型必须与 src 一致

### Subs / Divs / Adds（灵活标量位置）/ Muls（灵活标量位置）

支持标量在前或在后，使用 `BinaryConfig` 指定标量位置：

```cpp
struct BinaryConfig {
    int8_t scalarTensorIndex = 1; // 0=左操作数为标量，1=右操作数为标量
};
constexpr BinaryConfig DEFAULT_BINARY_CONFIG = {1};
```

调用形式：

```cpp
// First N（灵活标量位置）
template <typename T = BinaryDefaultType, bool isSetMask = true,
          const BinaryConfig& config = DEFAULT_BINARY_CONFIG,
          typename U, typename S, typename V>
void Subs(const U& dst, const S& src0, const V& src1, const int32_t& count);

// 标量在前示例
static constexpr AscendC::BinaryConfig config = { 0 };
AscendC::Subs<BinaryDefaultType, true, config>(dst, src0Local[0], src1Local, 512);

// 标量在后示例（默认）
AscendC::Subs(dst, src0Local, src1Local[0], 512);
```

> 标量可以是纯标量值或 LocalTensor 单点元素（如 `srcLocal[0]`）。使用 LocalTensor 单点时，idx 必须为编译期常量（constexpr）。

### Axpy

融合运算 `dst = src * scalar + dst`（dst 同时为源和目的）：

```cpp
// First N
template <typename T, typename U>
void Axpy(dst, src, scalarValue, count);

// Mask逐bit / 连续（同传统标量形式）
template <typename T, typename U, bool isSetMask = true>
void Axpy(dst, src, scalarValue, mask[], repeatTime, UnaryRepeatParams);
template <typename T, typename U, bool isSetMask = true>
void Axpy(dst, src, scalarValue, mask, repeatTime, UnaryRepeatParams);
```

- Axpy 的 T 和 U 可以不同：支持 half→half、half→float（dst 精度提升）、float→float 等组合
- dst 同时作为累加器（源和目的），注意地址重叠约束

## 数据类型支持

### 通用平台（Atlas A2/A3、Kirin X90/9030）

| 接口 | half | float | int16_t | int32_t |
|------|------|-------|---------|---------|
| Adds/Muls | Yes | Yes | Yes | Yes |
| Axpy（T=U） | Yes | Yes | - | - |
| Axpy（half→float） | Yes | Yes | - | - |

### Ascend 950PR/Ascend 950DT 扩展

| 接口 | 扩展类型 | 限制 |
|------|----------|------|
| Adds | int8_t, uint8_t, bfloat16_t, int64_t, uint64_t, complex32, complex64 | int8_t/uint8_t/uint64_t/int64_t/complex32/complex64 仅 first-n |
| Muls | bfloat16_t, int64_t, uint64_t, complex32, complex64 | uint64_t/int64_t/complex32/complex64 仅 first-n |
| Subs | bfloat16_t, int64_t, uint64_t, complex32, complex64 | uint64_t/int64_t/complex32/complex64 仅 first-n |
| Divs | int64_t, uint64_t, complex32, complex64 | uint64_t/int64_t/complex32/complex64 仅 first-n |
| Axpy | bfloat16_t, int64_t, uint64_t | uint64_t/int64_t 仅 first-n |

> Subs/Divs **仅** 支持 950PR/DT，不支持 A2/A3/Kirin。

### Axpy 特殊数据类型组合

| src(scalar) | dst | PAR | 平台 |
|-------------|-----|-----|------|
| half | half | 128 | 全平台 |
| float | float | 64 | 全平台 |
| half | float | 64 | 全平台（精度提升） |
| int64_t | int64_t | 64 | 仅 950PR/DT |
| uint64_t | uint64_t | 64 | 仅 950PR/DT |
| bfloat16_t | bfloat16_t | 128 | 仅 950PR/DT |

## isSetMask 参数

- `true`（默认）：接口内部设置 mask（Normal/Counter 模式）
- `false`：外部设置，需配合 SetMaskNorm/SetMaskCount + SetVectorMask
  - 高维切分接口：mask 参数设为 MASK_PLACEHOLDER
  - First-n 接口：count 不生效，建议设为 1
- **950PR/DT 的 first-n 接口中 isSetMask 不生效**，保持默认值即可

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- 地址重叠：
  - 灵活标量位置接口：单次 repeat 100% 重叠；多次 repeat 不支持依赖重叠；标量单点元素不支持与目的重叠
  - Axpy：dst 同时为源和目的，需注意读写依赖
- **Divs 注意除零**
- 灵活标量位置的 LocalTensor 单点元素 idx 必须为编译期常量（constexpr）
- 左/右操作数中**必须有一个为矢量**，不支持两标量运算

## 与其他API的关系

- 二元算术运算接口 Add/Sub/Mul/Div 是这些标量运算的基础版本，见 [[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]]
- [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]] 定义了 LocalTensor 和 TensorTrait
- [[wiki/static/ascendc/guide/api/data_copy.md]] 提供数据搬运能力

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/Adds.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Muls.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Subs.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Divs.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Axpy.md]]