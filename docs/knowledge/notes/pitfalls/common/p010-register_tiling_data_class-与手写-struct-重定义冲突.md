---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p010-register_tiling_data_class-与手写-struct-重定义冲突
aliases: [pit_p010-register_tiling_data_class-与手写-struct-重定义冲突]
---

# P010: REGISTER_TILING_DATA_CLASS 与手写 struct 重定义冲突

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §18
**症状**: 编译错误（redefinition, 100% reproducible）。
**case**: `REGISTER_TILING_DATA_CLASS(L2Loss, L2LossTilingData)` 在 host 端注册后，CANN 构建系统自动生成 kernel 端头文件，与 `op_kernel/l2loss_tiling_data.h` 中手写的同名 struct 冲突。
**原因**: 双重定义，auto-generated + manual。
**修复**: 使用 REGISTER_TILING_DATA_CLASS 后删除 op_kernel/ 下的手写 tiling data header，kernel 端通过 GET_TILING_DATA 访问。
