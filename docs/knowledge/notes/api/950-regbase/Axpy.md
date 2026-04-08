---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_ternary_scalar_intf.h:48"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Muls]
note_id: api_Axpy
---
# Axpy

逐元素标量乘加（dst = src0 + scalar * src1）。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_ternary_scalar_intf.h:48`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, typename U, bool isSetMask = true>
void Axpy(const LocalTensor<T>& dst, const LocalTensor<U>& src, const U& scalarValue,
    uint64_t mask, const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 2
template <typename T, typename U, bool isSetMask = true>
void Axpy(const LocalTensor<T>& dst, const LocalTensor<U>& src, const U& scalarValue,
    uint64_t mask[], const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 3
template <typename T, typename U>
void Axpy(const LocalTensor<T>& dst, const LocalTensor<U>& src, const U& scalarValue,
    const int32_t& count);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| src | in | input LocalTensor |
| scalarValue | in | input scalar number |
| repeatTime | in | repeat times |
| count | in | number Number of data involved in calculation |

## 相关

- [[Add]] — 加法
- [[Muls]] — 标量乘
