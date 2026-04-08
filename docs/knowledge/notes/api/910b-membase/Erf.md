---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:329"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Gelu, Sigmoid]
note_id: api_Erf
---
# Erf

按元素做误差函数计算（也称为高斯误差函数，error function or Gauss errorfunction）

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:329`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Erf(T x);
```

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 不支持源操作数与目的操作数地址重叠。
- 操作数地址对齐要求请参见通用地址对齐约束。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Gelu]] -- Gelu 内部使用 Erf
- [[Sigmoid]] -- 激活函数
