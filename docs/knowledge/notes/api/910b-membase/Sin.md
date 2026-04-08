---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:79"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Sin
---
# Sin

按元素做正弦函数计算

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:79`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Sin(T x);
```

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 对于以下产品，输入源数据必须保持值域在[-65504.0, 65504.0]范围内。
- –
- Atlas A3 训练系列产品/Atlas A3 推理系列产品
- –
- Atlas A2 训练系列产品/Atlas A2 推理系列产品
- –
- Atlas 推理系列产品AI Core
- 不支持源操作数与目的操作数地址重叠。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Cos]] -- 三角函数
- [[Tan]] -- 三角函数
- [[Sinh]] -- 双曲函数
