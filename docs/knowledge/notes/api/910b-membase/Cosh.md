---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:54"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Tanh]
note_id: api_Cosh
---
# Cosh

按元素做双曲余弦函数计算

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:54`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Cosh(T x);
```

## 使用说明

- Atlas A2 支持的数据类型：half、float

## 注意事项

- 产品支持：Atlas A2、Atlas A3

## 相关

- [[Sinh]] -- 双曲函数
- [[Tanh]] -- 双曲函数
- [[Cos]] -- 三角函数
