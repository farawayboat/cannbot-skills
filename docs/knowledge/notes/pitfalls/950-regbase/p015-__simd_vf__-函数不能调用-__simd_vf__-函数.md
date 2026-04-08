---
type: pitfall
platform: 950-regbase
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p015-__simd_vf__-函数不能调用-__simd_vf__-函数
aliases: [pit_p015-__simd_vf__-函数不能调用-__simd_vf__-函数]
---

# P015: __simd_vf__ 函数不能调用 __simd_vf__ 函数

**平台**: ascend950 regbase
**来源**: `draft/950/regbase/pitfalls_api.md` §25
**症状**: 编译错误。
**case**: 错误信息：`error: simd_vf function can only call simd_callee function`。指针参数缺少 __ubuf__ 时报 `error: pointer arguments to simd_vf functions must reside in '__ubuf__' address space`。
**原因**: VF 函数内部只能调用 __simd_callee__ 函数。
**修复**: 将辅助函数标记为 `__simd_callee__`，指针参数声明为 `__ubuf__`。
