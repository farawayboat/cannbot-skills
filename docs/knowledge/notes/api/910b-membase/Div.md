---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:178"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Div
---
# Div

按元素求商，公式表达如下

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:178`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, bool isSetMask = true, const DivConfig& config = DEFAULT_DIV_CONFIG>
void Div(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                           const LocalTensor<T>& src1, uint64_t mask[], const uint8_t repeatTime,
                           const BinaryRepeatParams& repeatParams);

// 重载 2
template <typename T, bool isSetMask = true, const DivConfig& config = DEFAULT_DIV_CONFIG>
void Div(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                           const LocalTensor<T>& src1, uint64_t mask, const uint8_t repeatTime,
                           const BinaryRepeatParams& repeatParams);

// 重载 3
template <typename T, const DivConfig& config = DEFAULT_DIV_CONFIG>
void Div(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                           const LocalTensor<T>& src1, const int32_t& count);
```

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 操作数地址重叠约束请参考通用地址重叠约束。
- 使用整个tensor参与计算接口符号重载时，运算量为目的LocalTensor的总长度。
- 注意除零错误。
- 产品支持：Atlas A2、Atlas A3、Atlas 训练系列

## 相关

- [[Mul]] -- 算术运算
- [[Reciprocal]] -- 倒数
- [[Divs]] -- 标量除法
