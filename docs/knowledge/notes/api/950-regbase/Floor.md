---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:27"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_Floor
---
# Floor

逐元素向下取整。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:27`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
T Floor(T x);
```

## 相关

- [[Ceil]] — 取整方向相反
- [[Round]] — 取整操作
- [[Trunc]] — 取整操作
