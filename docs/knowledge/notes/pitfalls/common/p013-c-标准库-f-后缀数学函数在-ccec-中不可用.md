---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: [Abs, Exp, Sqrt]
note_id: pit_p013-c-标准库-f-后缀数学函数在-ccec-中不可用
aliases: [pit_p013-c-标准库-f-后缀数学函数在-ccec-中不可用]
---

# P013: C 标准库 f 后缀数学函数在 ccec 中不可用

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_api.md` §4.0, `draft/910b/pitfalls_api.md` §4.0
**症状**: 编译错误 `use of undeclared identifier 'sqrtf'`。
**case**: ccec 编译器不链接 C 标准库 (libm)。sqrtf/fabsf/expf/logf/powf/ceilf/floorf/roundf 均不可用。
**原因**: AI Core 上运行的 ccec 编译器不包含 libm。
**修复**: 使用无 f 后缀版本（sqrt/fabs/exp 等），向量数据优先使用向量级 API（Sqrt/Abs/Exp 等）。

## Related

- [[kc_operator_classification_common]] — shared: Abs, Exp, Sqrt
- [[kc_performance_patterns_950]] — shared: Exp, Sqrt
- [[api_Abs]] — related_apis references Abs
- [[api_Exp]] — related_apis references Exp
- [[api_Sqrt]] — related_apis references Sqrt
