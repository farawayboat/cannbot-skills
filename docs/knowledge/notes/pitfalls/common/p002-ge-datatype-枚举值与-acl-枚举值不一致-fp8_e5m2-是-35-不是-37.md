---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p002-ge-datatype-枚举值与-acl-枚举值不一致-fp8_e5m2-是-35-不是-37
aliases: [pit_p002-ge-datatype-枚举值与-acl-枚举值不一致-fp8_e5m2-是-35-不是-37]
---

# P002: ge::DataType 枚举值与 ACL 枚举值不一致 -- FP8_E5M2 是 35 不是 37

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_dtype.md` §27, `draft/910b/pitfalls_dtype.md` §27
**症状**: `aclnnXxxGetWorkspaceSize` 返回 161002 错误（找不到匹配的 kernel binary）。
**case**: 实测确认的枚举值（从 binary.json 的 simplifiedKey 中提取）：FP8_E5M2=35, FP8_E4M3=36, FP8_E8M0=37。常见错误：把 37 当成 FP8_E5M2（实际是 float8_e8m0）。
**原因**: 框架用 output tensor 的 dtype 匹配 binary.json 的 simplifiedKey，dtype 值错误则无法匹配。
**修复**: 使用 `ge::DT_*` 枚举宏，不硬编码数字。可从已编译 binary.json 的 simplifiedKey 中验证真实值。
