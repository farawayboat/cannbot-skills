---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:87"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Exp]
note_id: api_Exp
aliases: [api_Exp]
---
# Exp

按元素取自然指数，用户可以选择是否使用泰勒展开公式进行计算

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

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 产品支持：Atlas A2、Atlas A3

## Related

- [[kc_reduction_optimization_910b]] — related_apis references Exp
- [[pit_p013-c-标准库-f-后缀数学函数在-ccec-中不可用]] — related_apis references Exp
