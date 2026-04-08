---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:21"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Round
---
# Round

逐元素四舍五入。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:21`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Round(T x);
```

## 相关

- [[Ceil]] — 取整操作
- [[Floor]] — 取整操作
- [[Trunc]] — 取整操作
