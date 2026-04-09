---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_cache_intf.h:45"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_DataCacheCleanAndInvalid
aliases: [api_DataCacheCleanAndInvalid]
---
# DataCacheCleanAndInvalid

数据缓存清除与无效化。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_cache_intf.h:45`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, CacheLine entireType, DcciDst dcciDst>
void DataCacheCleanAndInvalid(const GlobalTensor<T>& dst);

// 重载 2
template <typename T, CacheLine entireType, DcciDst dcciDst>
void DataCacheCleanAndInvalid(const LocalTensor<T>& dst);
```
