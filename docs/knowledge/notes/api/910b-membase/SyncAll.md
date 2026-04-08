---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:76"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [PipeBarrier]
note_id: api_SyncAll
---
# SyncAll

全局同步所有核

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

## 注意事项

- gmWorkspace缓存申请的空间大小要求大于等于核数*32Bytes，并且缓存的值需要初始化为0。目前常见的有两种初始化方式：
- –通过在host侧进行初始化操作，确保传入该接口时，gmWorkspace缓存已经初始化为0；
- –在kernel侧初始化的时候对gmWorkspace缓存初始化，需要注意的是，每个核上都需要初始化全部的gmWorkspace缓存空间。
- ubWorkspace申请的空间大小要求大于等于核数*32Bytes。
- 使用该接口进行多核控制时，算子调用时指定的逻辑blockDim必须保证不大于实际运行该算子的AI处理器核数，否则框架进行多轮调度时会插入异常同步，导致Kernel“卡死”现象。
- 在分离模式下，建议使用硬同步接口而非软同步接口。软同步接口仅适用于纯Vector场景，且性能较低。使用硬同步接口时，需根据场景设置Kernel类型：
- –在纯Vector/Cube场景下，需设置Kernel类型为KERNEL_TYPE_MIX_AIV_1_0或KERNEL_TYPE_MIX_AIC_1_0。
- –对于Vector和Cube混合场景，需根据实际情况灵活配置Kernel类型。
- 产品支持：Atlas 训练系列

## 相关

- [[PipeBarrier]] -- 流水线同步
- [[CrossCoreSetFlag]] -- 跨核同步
