---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:217"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Sqrt]
note_id: api_Reciprocal
---
# Reciprocal

按元素取倒数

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

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 操作数地址重叠约束请参考通用地址重叠约束。
- 如果src中的数值为0，可能会产生未知结果。
- 使用Reciprocal时，half的算子结果对比误差不满足双千分之一的要求，float的算子结果对比误差不满足双万分之一的要求，如果需要高精度，建议使用Div替代实现。
- 产品支持：Atlas A2、Atlas A3、Atlas 训练系列

## 相关

- [[Div]] -- 除法相关
- [[Sqrt]] -- 常见数学函数
