---
type: pitfall
platform: 950-regbase
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p033-regbase-双平台算子-namespace-不一致
aliases: [pit_p033-regbase-双平台算子-namespace-不一致]
---

# P033: regbase 双平台算子 namespace 不一致

**平台**: ascend950 regbase
**来源**: `draft/950/regbase/pitfalls_api.md` §4.11
**症状**: 编译错误 `no type named 'XXXTilingData' in namespace 'XXXOp'`。
**case**: _struct.h 声明 namespace BiasAddGradNs，_regbase.h 引用 BiasAddGradOp::BiasAddGradTilingData 导致编译失败。
**原因**: membase 平台用 `<Op>Ns` 命名空间，regbase 用 `<Op>Op` 命名空间，双平台算子两套文件 namespace 命名不一致。
**修复**: 为 arch35 创建单独的 struct 文件，或在 _regbase.h 中引用正确的 namespace。
