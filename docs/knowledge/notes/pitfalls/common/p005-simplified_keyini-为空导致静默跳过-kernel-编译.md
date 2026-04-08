---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p005-simplified_keyini-为空导致静默跳过-kernel-编译
aliases: [pit_p005-simplified_keyini-为空导致静默跳过-kernel-编译]
---

# P005: simplified_key.ini 为空导致静默跳过 kernel 编译

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §30
**症状**: build.sh 返回 0（成功），无 kernel binary（.o 文件缺失）。部署后 `STC_OPERATOR_NOT_FOUND`。
**case**: 诊断命令 `wc -c op_host/config/ascend950/*_simplified_key.ini` 返回 0 字节。
**原因**: 空 simplified_key.ini 导致 OPC 认为无 kernel 需要编译，静默跳过。
**修复**: 文件必须至少包含 `[ClassName]\ndefault=0`，ClassName 与 OP_ADD 一致。
