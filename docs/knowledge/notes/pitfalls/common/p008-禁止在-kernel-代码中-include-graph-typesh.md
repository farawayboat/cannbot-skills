---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p008-禁止在-kernel-代码中-include-graph-typesh
aliases: [pit_p008-禁止在-kernel-代码中-include-graph-typesh]
---

# P008: 禁止在 kernel 代码中 include graph/types.h

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §11.2
**症状**: 编译错误（237+ errors, 100% reproducible）。
**case**: 在 op_kernel/ 文件中 `#include "graph/types.h"` 后使用 `ge::DT_FLOAT` 导致大量编译失败。
**原因**: op_kernel/ 下的文件由 ccec 编译器编译，不能引用 host 端头文件。
**修复**: 通过 TilingData 传递类型标识整数值，kernel 端使用 `if (tilingData.dtype == 0)` 判断。
