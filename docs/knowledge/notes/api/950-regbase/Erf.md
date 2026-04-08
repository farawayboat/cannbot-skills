---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:329"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Gelu]
note_id: api_Erf
---
# Erf

逐元素求误差函数。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:329`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Erf(T x);
```

## 相关

- [[Gelu]] — GELU 使用 erf
