---
type: pitfall
platform: 950-regbase
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p017-localmembar-必须指定-memtype-模板参数
aliases: [pit_p017-localmembar-必须指定-memtype-模板参数]
---

# P017: LocalMemBar 必须指定 MemType 模板参数

**平台**: ascend950 regbase
**来源**: `draft/950/regbase/pitfalls_api.md` §4.10
**症状**: 编译错误。
**case**: 无参调用 `LocalMemBar()` 报 `no matching function for call to 'LocalMemBar'`。必须指定两个 MemType 模板参数如 `LocalMemBar<MemType::VEC_STORE, MemType::VEC_LOAD>()`。
**原因**: regbase 中 LocalMemBar 是模板函数，需显式指定源和目标内存操作类型。
**修复**: 使用 `LocalMemBar<MemType::VEC_STORE, MemType::VEC_LOAD>()` 等带模板参数的调用。
