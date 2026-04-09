---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p012-ops-nn-cv-transformer-禁止使用-add_all_modules_sources
aliases: [pit_p012-ops-nn-cv-transformer-禁止使用-add_all_modules_sources]
---

# P012: ops-nn/cv/transformer 禁止使用 add_all_modules_sources

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §10.5
**症状**: CMake error: unknown macro (100% reproducible)。
**case**: 在 ops-nn 中使用 `add_all_modules_sources(...)` 报错。该宏仅 ops-math 独有。
**原因**: 宏不存在于 ops-nn/cv/transformer 的 cmake 定义中。
**修复**: 其他仓库使用 `add_modules_sources()` 并带 `HOSTNAME` 参数。
