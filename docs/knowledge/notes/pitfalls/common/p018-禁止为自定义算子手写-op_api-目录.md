---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: [ReduceMax]
note_id: pit_p018-禁止为自定义算子手写-op_api-目录
aliases: [pit_p018-禁止为自定义算子手写-op_api-目录]
---

# P018: 禁止为自定义算子手写 op_api/ 目录

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_api.md` §4.12, `draft/910b/pitfalls_api.md` §4.12
**症状**: 编译错误（100% 复现）。
**case**: 超级迭代第一轮 4 个算子因此失败（含 1 个连带失败）。op_api/ 使用 `l0op::ReduceMax` 等内部符号，对自定义算子不可用。一个算子的 op_api 编译错误会导致同仓库其他算子编译失败。
**原因**: op_api/ 是 CANN 内置算子的 API 适配层，使用 l0op:: 命名空间内部符号。
**修复**: CMakeLists.txt 中设置 `ACLNNTYPE aclnn`，框架自动生成 aclnn 接口。

## Related

- [[api_ReduceMax]] — related_apis references ReduceMax
