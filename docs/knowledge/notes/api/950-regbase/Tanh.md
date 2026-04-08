---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:26"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Sigmoid, Tanh]
note_id: api_Tanh
---
# Tanh

逐元素求双曲正切。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:26`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Tanh(T x);
```

## 相关

- [[Sigmoid]] — 激活函数
- [[Sinh]] — 双曲函数
- [[Cosh]] — 双曲函数
