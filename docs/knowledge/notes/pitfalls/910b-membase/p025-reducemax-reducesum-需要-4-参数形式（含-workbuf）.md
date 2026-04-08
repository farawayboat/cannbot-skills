---
type: pitfall
platform: 910b-membase
verified: true
tags: [pitfall, verified]
related_apis: [ReduceMax, ReduceSum]
note_id: pit_p025-reducemax-reducesum-需要-4-参数形式（含-workbuf）
aliases: [pit_p025-reducemax-reducesum-需要-4-参数形式（含-workbuf）]
---

# P025: ReduceMax/ReduceSum 需要 4 参数形式（含 workBuf）

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_api.md` §4.6
**症状**: 编译错误。
**case**: 错误写法 `ReduceMax(dst, src, count, false)` 编译失败。正确写法 `ReduceMax(dst, src, workBuf, count)`。注意 regbase 使用不同的 3 参数形式 `ReduceSum(regDst, regSrc, mask)`。
**原因**: ascend910b membase 的 ReduceMax/ReduceSum API 需要额外的 workBuf 参数。
**修复**: 使用 4 参数形式，UB 内存规划中为 workBuf 额外分配空间。

## Related

- [[kc_kernel_code_patterns_910b]] — shared: ReduceMax, ReduceSum
- [[kc_operator_classification_common]] — shared: ReduceMax, ReduceSum
- [[kc_performance_patterns_910b]] — shared: ReduceMax, ReduceSum
- [[kc_reduce_kernel_patterns_910b]] — shared: ReduceMax, ReduceSum
- [[kc_reduction_optimization_910b]] — shared: ReduceMax, ReduceSum
