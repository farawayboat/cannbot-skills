---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:263"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Rsqrt, Sqrt]
note_id: api_Rsqrt
aliases: [api_Rsqrt]
---
# Rsqrt

逐元素求平方根倒数。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:263`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true, const RsqrtConfig& config = DEFAULT_RSQRT_CONFIG>
void Rsqrt(const LocalTensor<T>& dst, const LocalTensor<T>& src, uint64_t mask[],
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true, const RsqrtConfig& config = DEFAULT_RSQRT_CONFIG>
void Rsqrt(const LocalTensor<T>& dst, const LocalTensor<T>& src, uint64_t mask,
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 3
template <typename T, const RsqrtConfig& config = DEFAULT_RSQRT_CONFIG>
void Rsqrt(const LocalTensor<T>& dst, const LocalTensor<T>& src, const int32_t& count);
```

## Related

- [[kc_kernel_code_patterns_950]] — related_apis references Rsqrt
