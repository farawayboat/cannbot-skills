---
type: pitfall
platform: 910b-membase
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p029-valuedepend-输入的-datatype-数组必须交叉排列
aliases: [pit_p029-valuedepend-输入的-datatype-数组必须交叉排列]
---

# P029: ValueDepend 输入的 DataType 数组必须交叉排列

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_api.md` §28
**症状**: gen_aclnn 阶段编译错误。
**case**: 错误信息：`One combination of input and output dtypes of op XxxGrad is [...], the combinations should add [...]`. 影响算子：所有含 shape/size 类 ValueDepend 输入的算子（pooling grad、resize grad、pad 等）。
**原因**: gen_aclnn 工具要求 ValueDepend 输入的 INT32/INT64 两种变体必须相邻排列，按类型分组排列找不到配对。
**修复**: DataType 数组中 INT32 和 INT64 交替出现：`{DT_INT32, DT_INT64, DT_INT32, DT_INT64, ...}`。
