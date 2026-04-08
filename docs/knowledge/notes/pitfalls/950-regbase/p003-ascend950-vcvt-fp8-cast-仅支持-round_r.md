---
type: pitfall
platform: 950-regbase
verified: true
tags: [pitfall, verified]
related_apis: [Cast]
note_id: pit_p003-ascend950-vcvt-fp8-cast-仅支持-round_r
aliases: [pit_p003-ascend950-vcvt-fp8-cast-仅支持-round_r]
---

# P003: Ascend950 vcvt FP8 Cast 仅支持 ROUND_R

**平台**: ascend950 regbase
**来源**: `draft/950/regbase/pitfalls_dtype.md` §24
**症状**: 编译器 static_assert 失败。
**case**: 错误信息：`static assertion failed: The 4th argument of this vcvt (f322e4m3) can only be: ROUND_R`。f32->f8e4m3 和 f32->f8e5m2 仅支持 ROUND_R，使用 CAST_FLOOR 或 CAST_ROUND 触发此断言。
**原因**: 硬件限制，FP8 Cast 路径只支持 rint 舍入模式。
**修复**: FP8 输出 + round_mode 非 rint 时在 host tiling 阶段返回 GRAPH_FAILED。
