---
type: pitfall
platform: 910b-membase
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p035-membase-regbase-范式混淆
aliases: [pit_p035-membase-regbase-范式混淆]
---

# P035: membase/regbase 范式混淆

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_api.md` §33
**症状**: 编译错误。
**case**: 在 membase 代码中使用 CastTrait 结构体、MaskReg、MicroAPI:: 命名空间前缀、RegTensor 类型均不可用。CANN 官方文档 100% 覆盖 membase，0% 覆盖 regbase，但项目知识库中大量 regbase 参考代码可能被错误套用。
**原因**: 两种范式的 API 签名完全不同。
**修复**: 确认目标平台后使用对应范式的 API。membase 使用 LocalTensor + count 参数，regbase 使用 RegTensor + mask 参数。
