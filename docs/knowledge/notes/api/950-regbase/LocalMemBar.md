---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_membar_intf.h:30"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [PipeBarrier]
note_id: api_LocalMemBar
---
# LocalMemBar

本地内存屏障。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_membar_intf.h:30`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <MemType src, MemType dst>
void LocalMemBar();
```

## 相关

- [[PipeBarrier]] — 屏障同步
- [[DataCacheCleanAndInvalid]] — 缓存操作
