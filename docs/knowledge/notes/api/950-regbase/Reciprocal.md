---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:217"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Rsqrt]
note_id: api_Reciprocal
---
# Reciprocal

逐元素求倒数。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:217`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true, const ReciprocalConfig& config = DEFAULT_RECIPROCAL_CONFIG>
void Reciprocal(const LocalTensor<T>& dst, const LocalTensor<T>& src, uint64_t mask[],
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true, const ReciprocalConfig& config = DEFAULT_RECIPROCAL_CONFIG>
void Reciprocal(const LocalTensor<T>& dst, const LocalTensor<T>& src, uint64_t mask,
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 3
template <typename T, const ReciprocalConfig& config = DEFAULT_RECIPROCAL_CONFIG>
void Reciprocal(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const int32_t& count);
```

## 相关

- [[Div]] — 除法相关
- [[Rsqrt]] — 倒数相关
