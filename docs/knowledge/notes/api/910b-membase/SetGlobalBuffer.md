---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_tensor.h:241"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: []
note_id: api_SetGlobalBuffer
aliases: [api_SetGlobalBuffer]
---
# SetGlobalBuffer

<!-- no CANN doc entry -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tensor.h:241`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
void SetGlobalBuffer(__gm__ PrimType* buffer, uint64_t bufferSize);

// 重载 2
void SetGlobalBuffer(__gm__ PrimType* buffer);
```
