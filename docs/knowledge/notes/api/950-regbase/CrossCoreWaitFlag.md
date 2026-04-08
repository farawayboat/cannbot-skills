---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:91"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [WaitFlag]
note_id: api_CrossCoreWaitFlag
---
# CrossCoreWaitFlag

跨核等待同步标志。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:91`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <uint8_t modeId = 0, pipe_t pipe = PIPE_S>
void CrossCoreWaitFlag(uint16_t flagId);
```

## 相关

- [[CrossCoreSetFlag]] — 配对使用
- [[WaitFlag]] — 单核版本
