---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_cmpsel_intf.h:124"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_CompareScalar
---
# CompareScalar

Tensor 与标量比较。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_cmpsel_intf.h:124`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, typename U, bool isSetMask = true>
void CompareScalar(const LocalTensor<U>& dst, const LocalTensor<T>& src0,
    const T src1Scalar, CMPMODE cmpMode, const uint64_t mask[], uint8_t repeatTime,
    const UnaryRepeatParams& repeatParams);

// 重载 2
template <typename T, typename U, bool isSetMask = true>
void CompareScalar(const LocalTensor<U>& dst, const LocalTensor<T>& src0,
    const T src1Scalar, CMPMODE cmpMode, const uint64_t mask, uint8_t repeatTime,
    const UnaryRepeatParams& repeatParams);

// 重载 3
template <typename T, typename U>
void CompareScalar(const LocalTensor<U>& dst, const LocalTensor<T>& src0,
    const T src1Scalar, CMPMODE cmpMode, uint32_t count);

// 重载 4
void CompareScalar(const T2& dst, const T3& src0, const T4& src1, CMPMODE cmpMode,
    const uint64_t mask[], uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 5
void CompareScalar(const T2& dst, const T3& src0, const T4& src1, CMPMODE cmpMode,
    const uint64_t mask, uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 6
void CompareScalar(const T2& dst, const T3& src0, const T4& src1, CMPMODE cmpMode,
    uint32_t count);
```

## 相关

- [[Compare]] — Tensor 比较
- [[Compares]] — 标量比较
