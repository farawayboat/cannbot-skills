---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:307"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Rsqrt, Sqrt]
note_id: api_Sqrt
aliases: [api_Sqrt]
---
# Sqrt

逐元素求平方根。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:307`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true, const SqrtConfig& config = DEFAULT_SQRT_CONFIG>
void Sqrt(const LocalTensor<T>& dst, const LocalTensor<T>& src, uint64_t mask[],
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true, const SqrtConfig& config = DEFAULT_SQRT_CONFIG>
void Sqrt(const LocalTensor<T>& dst, const LocalTensor<T>& src, uint64_t mask,
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 3
template <typename T, const SqrtConfig& config = DEFAULT_SQRT_CONFIG>
void Sqrt(const LocalTensor<T>& dst, const LocalTensor<T>& src, const int32_t& count);
```

## Related

- [[pit_p013-c-标准库-f-后缀数学函数在-ccec-中不可用]] — related_apis references Sqrt
