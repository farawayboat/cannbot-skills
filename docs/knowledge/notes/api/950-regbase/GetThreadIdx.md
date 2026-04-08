---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/simt_api/cpp/kernel_simt_common_intf.h:34"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_GetThreadIdx
---
# GetThreadIdx

获取当前线程索引。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_common_intf.h:34`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <int32_t dim = 0>
int32_t GetThreadIdx();
```

## 相关

- [[GetThreadNum]] — 线程总数
