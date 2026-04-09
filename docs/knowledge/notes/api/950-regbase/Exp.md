---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:87"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Exp, Ln]
note_id: api_Exp
aliases: [api_Exp]
---
# Exp

逐元素求指数。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:87`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true, const ExpConfig& config = DEFAULT_EXP_CONFIG>
void Exp(const LocalTensor<T>& dst, const LocalTensor<T>& src, uint64_t mask[],
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true, const ExpConfig& config = DEFAULT_EXP_CONFIG>
void Exp(const LocalTensor<T>& dst, const LocalTensor<T>& src, uint64_t mask,
    const uint8_t repeatTime, const UnaryRepeatParams& repeatParams);

// 重载 3
template <typename T, const ExpConfig& config = DEFAULT_EXP_CONFIG>
void Exp(const LocalTensor<T>& dst, const LocalTensor<T>& src, const int32_t& count);
```

## Related

- [[kc_reduction_optimization_910b]] — related_apis references Exp
- [[pit_p013-c-标准库-f-后缀数学函数在-ccec-中不可用]] — related_apis references Exp
