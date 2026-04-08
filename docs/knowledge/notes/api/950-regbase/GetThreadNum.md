---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_common_intf.h:31"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_GetThreadNum
---
# GetThreadNum

获取线程总数。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_common_intf.h:31`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <int32_t dim = 0>
int32_t GetThreadNum();
```

## 相关

- [[GetThreadIdx]] — 线程索引
