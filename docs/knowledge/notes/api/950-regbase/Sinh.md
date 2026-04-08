---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:82"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Tanh]
note_id: api_Sinh
---
# Sinh

逐元素求双曲正弦。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:82`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Sinh(T x);
```

## 相关

- [[Cosh]] — 双曲函数
- [[Tanh]] — 双曲函数
