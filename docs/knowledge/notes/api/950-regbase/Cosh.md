---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:54"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Tanh]
note_id: api_Cosh
---
# Cosh

逐元素求双曲余弦。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:54`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Cosh(T x);
```

## 相关

- [[Sinh]] — 双曲函数
- [[Tanh]] — 双曲函数
