---
title: AscendC 矢量算术运算API（二元）
ID: wiki_static_ascendc_guide_api_vector_arithmetic_binary
tags: [ascendc, api, vector, arithmetic, add, sub, mul, div]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/Add.md", "raw/static/ascendc/asc-devkit/docs/api/context/Sub.md", "raw/static/ascendc/asc-devkit/docs/api/context/Mul.md", "raw/static/ascendc/asc-devkit/docs/api/context/Div.md"]
created: 2026-06-02
updated: 2026-06-02
---

# AscendC 矢量算术运算API（二元）

矢量算术运算API对两个 LocalTensor 逐元素执行加（Add）、减（Sub）、乘（Mul）、除（Div）运算，结果写入目的操作数。所有接口均为 `__aicore__` 内联函数，在 AI Core Vector 计算单元上执行。

## API 总览

| 接口 | 运算 | 特殊配置 | 运算符重载 |
|------|------|----------|-----------|
| Add | `dst = src0 + src1` | 无 | `+` |
| Sub | `dst = src0 - src1` | 无 | `-` |
| Mul | `dst = src0 * src1` | 无 | `*` |
| Div | `dst = src0 / src1` | `DivConfig`（精度模式） | `/` |

> Add/Sub 支持运算符重载（whole tensor 形式），Mul/Div 也支持。注意除零风险。

## 调用模式

所有4个接口共享相同的调用模式体系：

### 1. Whole Tensor（运算符重载）

```cpp
dst = src0 + src1;  // Add
dst = src0 - src1;  // Sub
dst = src0 * src1;  // Mul
dst = src0 / src1;  // Div
```

- 计算范围 = dst LocalTensor 的长度
- src0/src1 数据类型必须与 dst 一致

### 2. First N Elements

```cpp
template <typename T>
void Add(dst, src0, src1, count);

template <typename T, const DivConfig& config = DEFAULT_DIV_CONFIG>
void Div(dst, src0, src1, count);  // Div 额外有 config 参数
```

### 3. High-Dimensional Mask（逐bit / 连续）

```cpp
template <typename T, bool isSetMask = true>
void Add(dst, src0, src1, mask[], repeatTime, BinaryRepeatParams);  // mask逐bit

template <typename T, bool isSetMask = true>
void Add(dst, src0, src1, mask, repeatTime, BinaryRepeatParams);    // mask连续

// Div 额外有 DivConfig 参数
template <typename T, bool isSetMask = true, const DivConfig& config = DEFAULT_DIV_CONFIG>
void Div(dst, src0, src1, mask/mask[], repeatTime, BinaryRepeatParams);
```

- `isSetMask=true`：接口内部设置 mask（Normal/Counter 模式）
- `isSetMask=false`：外部通过 SetMaskNorm/SetMaskCount + SetVectorMask 设置，mask 参数传 MASK_PLACEHOLDER

## 数据类型支持

### 通用平台（Atlas A2/A3、Kirin X90/9030）

| 接口 | half | float | int16_t | int32_t |
|------|------|-------|---------|---------|
| Add/Sub | Yes | Yes | Yes | Yes |
| Mul | Yes | Yes | Yes | Yes |
| Div | Yes | Yes | - | - |

> **Div 在 A2/A3/Kirin 上仅支持 half/float**，不支持整数类型。

### Ascend 950PR/Ascend 950DT 扩展类型

| 接口 | 扩展类型 | 限制 |
|------|----------|------|
| Add/Sub | int8_t, uint8_t, uint16_t, bfloat16_t, uint32_t, int64_t, uint64_t, complex32, complex64 | uint8_t/int8_t/uint64_t/int64_t/complex32/complex64 仅 first-n 和 whole tensor |
| Mul | uint16_t, bfloat16_t, uint32_t, int64_t, uint64_t, complex32, complex64 | uint64_t/int64_t/complex32/complex64 仅 first-n 和 whole tensor |
| Div | int16_t, uint16_t, int32_t, uint32_t, int64_t, uint64_t, complex32, complex64 | uint64_t/int64_t/complex32/complex64 仅 first-n 和 whole tensor |

## Div 精度配置（DivConfig）

Div 接口通过 `DivConfig` 模板参数控制精度模式：

```cpp
struct DivConfig {
    DivAlgo algo;
};
```

| DivAlgo | 说明 | 适用类型 | 最大误差 |
|---------|------|----------|---------|
| `INTRINSIC`（默认） | 单指令 | half/float/int | 1 ulp |
| `PRECISION_1ULP_FTZ_TRUE` | 同 INTRINSIC | half/float/int | 1 ulp |
| `DIFF_COMPENSATION` | 差分补偿 | **float only** | 0 ulp |
| `PRECISION_0ULP_FTZ_TRUE` | 同 DIFF_COMPENSATION | **float only** | 0 ulp |
| `PRECISION_0ULP_FTZ_FALSE` | 支持 Subnormal | **float only** | 0 ulp |
| `PRECISION_1ULP_FTZ_FALSE` | 支持 Subnormal | half/float/int | 1 ulp |

> FTZ_TRUE：Subnormal 输入近似为0；FTZ_FALSE：保留 Subnormal 计算。

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- TPosition：VECIN/VECCALC/VECOUT
- 地址重叠约束：参考通用地址重叠约束文档
- **Div 注意除零**：src1 为零时结果可能未定义
- Whole tensor 运算符重载的计算范围 = dst LocalTensor 的长度

## 与其他API的关系

- 矢量标量运算接口 Adds/Muls/Subs/Divs/Axpy 是这些二元运算的标量变体，见 [[wiki/static/ascendc/guide/api/vector_arithmetic_scalar.md]]
- 融合运算接口 AddRelu/AddDeqRelu/MulAddDst 等组合了算术运算与激活函数，见后续批次
- [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]] 定义了 LocalTensor 数据结构
- [[wiki/static/ascendc/guide/api/data_copy.md]] 提供数据搬运能力

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/Add.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Sub.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Mul.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Div.md]]