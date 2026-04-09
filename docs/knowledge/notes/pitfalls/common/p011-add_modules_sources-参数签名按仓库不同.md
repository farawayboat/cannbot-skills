---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p011-add_modules_sources-参数签名按仓库不同
aliases: [pit_p011-add_modules_sources-参数签名按仓库不同]
---

# P011: add_modules_sources 参数签名按仓库不同

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §20
**症状**: CMake configuration failure, 100% reproducible。
**case**: ops-math 只接受 OPTYPE + ACLNNTYPE；ops-nn 需要 HOSTNAME, DIR, COMPUTE_UNIT 等；ops-transformer 有 ACLNN_EXTRA_VERSION 等。跨仓库复制 CMakeLists 模板必定失败。
**原因**: 各仓库的 cmake 宏定义完全不同。
**修复**: 生成 CMakeLists.txt 前确认目标仓库，参考同仓库已有算子的格式。
