---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p009-kernel-side-tilingdata-使用-begin_tiling_data_def-宏
aliases: [pit_p009-kernel-side-tilingdata-使用-begin_tiling_data_def-宏]
---

# P009: Kernel-side TilingData 使用 BEGIN_TILING_DATA_DEF 宏

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §11.4
**症状**: 编译错误（100% reproducible）。
**case**: `BEGIN_TILING_DATA_DEF(MyTilingData)` 在 op_kernel/ 下使用时产生 private: 访问说明符和序列化方法，ccec 无法编译。
**原因**: 这些宏是 host-side only（op_host/），kernel 端必须用 plain C struct。
**修复**: op_kernel/ 中使用 `struct MyTilingData { uint32_t totalLength; ... };`。
