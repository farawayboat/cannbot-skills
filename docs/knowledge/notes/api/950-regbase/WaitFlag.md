---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:41"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [HardEvent, SetFlag, WaitFlag]
note_id: api_WaitFlag
aliases: [api_WaitFlag]
---
# WaitFlag

等待同步标志。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:41`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <HardEvent event>
void WaitFlag(int32_t eventID);

// 重载 2
void WaitFlag(TEventID id);
```

## Related

- [[kc_double_buffer_tque_910b]] — related_apis references WaitFlag
