---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:33"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Trunc
---
# Trunc

逐元素截断取整。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:33`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Trunc(T x);
```

## 相关

- [[Floor]] — 取整操作
- [[Ceil]] — 取整操作
- [[Frac]] — 整数/小数分离
