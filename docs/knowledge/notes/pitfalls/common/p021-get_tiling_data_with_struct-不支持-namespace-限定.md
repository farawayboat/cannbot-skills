---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p021-get_tiling_data_with_struct-不支持-namespace-限定
aliases: [pit_p021-get_tiling_data_with_struct-不支持-namespace-限定]
---

# P021: GET_TILING_DATA_WITH_STRUCT 不支持 namespace 限定

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_tiling.md` §21, `draft/910b/pitfalls_tiling.md` §21
**症状**: 编译/验证错误。
**case**: `GET_TILING_DATA_WITH_STRUCT(L2LossNs::L2LossTilingData, tilingBuf)` 宏内正则解析失败。
**原因**: 宏内部使用正则解析类型名，namespace 限定符导致解析失败。
**修复**: 直接使用类型名不带 namespace：`GET_TILING_DATA_WITH_STRUCT(L2LossTilingData, tilingBuf)`。
