---
type: pitfall
platform: 910b-membase
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p031-tiling-代码使用-op_logd-op_check-宏缺少头文件
aliases: [pit_p031-tiling-代码使用-op_logd-op_check-宏缺少头文件]
---

# P031: Tiling 代码使用 OP_LOGD/OP_CHECK 宏缺少头文件

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_tiling.md` §34.6
**症状**: 编译错误。
**case**: `'OP_CHECK_NULL_WITH_CONTEXT' was not declared in this scope` 或 `'OP_LOGD' was not declared in this scope`。参考已有算子（如 add_layer_norm）的 tiling 文件。
**原因**: _tiling.cpp 中使用了 OP_LOGD/OP_LOGE/OP_CHECK_NULL_WITH_CONTEXT 等宏但缺少 include。
**修复**: 在 _tiling.cpp 的 include 区域添加 `#include "log/log.h"`。
