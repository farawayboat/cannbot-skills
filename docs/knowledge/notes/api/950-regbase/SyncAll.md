---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:76"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [PipeBarrier]
note_id: api_SyncAll
---
# SyncAll

全局同步。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:76`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <bool isAIVOnly = true>
void SyncAll(const GlobalTensor<int32_t>& gmWorkspace, const LocalTensor<int32_t>& ubWorkspace,
                                 const int32_t usedCores = 0);

// 重载 2
template <bool isAIVOnly = true, const SyncAllConfig& config = DEFAULT_SYNC_ALL_CONFIG>
void SyncAll();
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| gmWorkspace | in | GlobalTensor to store core state |
| ubWorkspce | in | LocalTensor for current core |

## 相关

- [[PipeBarrier]] — 同步机制
