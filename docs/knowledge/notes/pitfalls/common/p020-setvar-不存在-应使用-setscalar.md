---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p020-setvar-不存在-应使用-setscalar
aliases: [pit_p020-setvar-不存在-应使用-setscalar]
---

# P020: SetVar 不存在 -- 应使用 SetScalar

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_tiling.md` §14.6, `draft/910b/pitfalls_tiling.md` §14.6
**症状**: 编译错误。
**case**: `brcBaseTiling.SetVar(0, this->beta_)` 编译失败。参考实现：smooth_l1_loss_grad_v2 和 clipped_swiglu 使用 `SetScalar<float>()`。
**原因**: ElewiseBaseTiling 和 BroadcastBaseTiling 没有 SetVar() 方法。
**修复**: 使用 `brcBaseTiling.SetScalar<float>(this->beta_)`，按 DAG 中 Placeholder::Var 的声明顺序调用。
