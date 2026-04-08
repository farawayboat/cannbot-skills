---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:116"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Exp, Ln]
note_id: api_Ln
---
# Ln

逐元素求自然对数。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:116`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true, const LnConfig& config = DEFAULT_LN_CONFIG>
void Ln(const LocalTensor<T>& dst, const LocalTensor<T>& src, uint64_t mask[],
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true, const LnConfig& config = DEFAULT_LN_CONFIG>
void Ln(const LocalTensor<T>& dst, const LocalTensor<T>& src, uint64_t mask,
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 3
template <typename T, const LnConfig& config = DEFAULT_LN_CONFIG>
void Ln(const LocalTensor<T>& dst, const LocalTensor<T>& src, const int32_t& count);
```

## 相关

- [[Exp]] — 互为反函数
- [[Log]] — 对数运算
