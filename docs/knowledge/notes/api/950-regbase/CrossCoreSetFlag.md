---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:88"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [SetFlag]
note_id: api_CrossCoreSetFlag
---
# CrossCoreSetFlag

跨核设置同步标志。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:88`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <uint8_t modeId, pipe_t pipe>
void CrossCoreSetFlag(uint16_t flagId);
```

## 相关

- [[CrossCoreWaitFlag]] — 配对使用
- [[SetFlag]] — 单核版本
