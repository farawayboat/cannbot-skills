---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p007-ops-infojson-被覆盖导致-find_kernel_error
aliases: [pit_p007-ops-infojson-被覆盖导致-find_kernel_error]
---

# P007: ops-info.json 被覆盖导致 FIND_KERNEL_ERROR

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_runtime.md` §23.1
**症状**: `ACLNN_ERR_INNER_FIND_KERNEL_ERROR`，前一个算子精度测试通过，后续算子安装后前者测试变为失败（100% 复现）。
**case**: 关键路径：`{cann_path}/opp/vendors/custom_nn/op_impl/ai_core/tbe/config/{soc}/aic-{soc}-ops-info.json`。precision_test.py 已内置 `_backup_ops_info()` + `_merge_ops_info()` 备份合并机制。
**原因**: 每次执行 .run 安装包时，安装脚本覆盖整个 vendor 目录，导致之前安装的算子的 ops-info.json 注册条目丢失。
**修复**: 安装前备份 ops-info.json，安装后合并旧条目回新文件（新条目优先）。
