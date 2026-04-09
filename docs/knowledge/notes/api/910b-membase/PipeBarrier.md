---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_tpipe.h:262"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [PipeBarrier, SetFlag]
note_id: api_PipeBarrier
aliases: [api_PipeBarrier]
---
# PipeBarrier

流水线屏障同步

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tpipe.h:262`
- **验证状态**: confirmed (2026-04-07)

## 注意事项

- SetFlag/WaitFlag必须成对出现。
- 禁止用户在使用SetFlag和WaitFlag时，自行指定eventID，容易与框架同步事件冲突，导致卡死问题。eventID需要通过 AllocEventID或者 FetchEventID来获取。
- 产品支持：Atlas A2、Atlas A3、Atlas 训练系列

## Related

- [[kc_reduction_optimization_910b]] — related_apis references PipeBarrier
