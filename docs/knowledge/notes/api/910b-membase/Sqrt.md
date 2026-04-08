---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:307"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Sqrt]
note_id: api_Sqrt
aliases: [api_Sqrt]
---
# Sqrt

按元素做开方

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

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 操作数地址重叠约束请参考通用地址重叠约束。
- 如果src中的数值为非正数，可能会产生未知结果。
- 产品支持：Atlas A2、Atlas A3、Atlas 训练系列

## Related

- [[pit_p013-c-标准库-f-后缀数学函数在-ccec-中不可用]] — related_apis references Sqrt
