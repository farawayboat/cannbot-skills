---
type: pitfall
platform: 910b-membase
verified: true
tags: [pitfall, verified]
related_apis: [DataCopyPad]
note_id: pit_p034-localtensor-非对齐偏移访问-未定义行为
aliases: [pit_p034-localtensor-非对齐偏移访问-未定义行为]
---

# P034: LocalTensor 非对齐偏移访问 -- 未定义行为

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_api.md` §4.5.1
**症状**: 静默产生错误结果或硬件异常。
**case**: `LocalTensor[offset]` 的字节地址 = 原始地址 + offset * sizeof(T)，必须满足 32B 对齐。fp16/bf16 的 offset 需为 16 的倍数，fp32 需为 8 的倍数，int8 需为 32 的倍数。反模式：`Duplicate(buf[N], float(0), count)` 当 N 不对齐时为未定义行为。
**原因**: 所有向量 API 要求操作的 LocalTensor 起始地址 32B 对齐。
**修复**: 使用 DataCopyPad 搬运时填充、整块预填充后覆盖、或 tiling 阶段保证分片大小满足对齐要求。

## Related

- [[api_DataCopyPad]] — related_apis references DataCopyPad
