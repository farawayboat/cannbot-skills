---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:88"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [PipeBarrier]
note_id: api_CrossCoreSetFlag
---
# CrossCoreSetFlag

跨核同步设置标志位

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:88`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <uint8_t modeId, pipe_t pipe>
void CrossCoreSetFlag(uint16_t flagId);
```

## 注意事项

- 使用该同步接口时，需要按照如下规则设置Kernel类型：
- –在纯Vector/Cube场景下，需设置Kernel类型为KERNEL_TYPE_MIX_AIV_1_0或KERNEL_TYPE_MIX_AIC_1_0。
- –对于Vector和Cube混合场景，需根据实际情况灵活配置Kernel类型。
- 因为Matmul高阶API内部实现中使用了本接口进行核间同步控制，所以不建议开发者同时使用该接口和Matmul高阶API，否则会有flagID冲突的风险。
- 同一flagId的计数器最多设置15次。
- 产品支持：Atlas A2、Atlas A3

## 相关

- [[CrossCoreWaitFlag]] -- 跨核同步等待
- [[PipeBarrier]] -- 流水线同步
- [[SyncAll]] -- 全局同步
