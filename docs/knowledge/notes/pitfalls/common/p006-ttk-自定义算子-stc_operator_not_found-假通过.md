---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p006-ttk-自定义算子-stc_operator_not_found-假通过
aliases: [pit_p006-ttk-自定义算子-stc_operator_not_found-假通过]
---

# P006: TTK 自定义算子 STC_OPERATOR_NOT_FOUND 假通过

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_runtime.md` §17
**症状**: TTK 报 `PRECISION_STATUS: PASS` 但实际未执行任何精度对比。
**case**: result CSV 中 `stc_precision = STC_OPERATOR_NOT_FOUND`，所有四列精度值均为占位字符串而非数值。precision_test.py 已内置 `_has_real_precision()` 检查和 UNTESTED 状态防护。
**原因**: stc 路径仅搜索 CANN 内置算子（built-in），不搜索 vendor 目录。自定义算子 stc 返回 NOT_FOUND，TTK 的 `_filter_fake_fail()` 将其视为非真实失败。
**修复**: 对自定义算子必须同时开启 stc 和 dyn 模式（`-s -d`），让 TTK 回退到 dyn 路径。
