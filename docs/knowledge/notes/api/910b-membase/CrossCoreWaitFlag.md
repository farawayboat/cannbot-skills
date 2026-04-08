---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:91"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [PipeBarrier]
note_id: api_CrossCoreWaitFlag
---
# CrossCoreWaitFlag

跨核同步等待标志位

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:91`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <uint8_t modeId = 0, pipe_t pipe = PIPE_S>
void CrossCoreWaitFlag(uint16_t flagId);
```

## 注意事项

- 产品支持：Atlas A2、Atlas A3

## 相关

- [[CrossCoreSetFlag]] -- 跨核同步设置
- [[PipeBarrier]] -- 流水线同步
- [[SyncAll]] -- 全局同步
