---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p024-pytorch-todevice-静默连续化陷阱
aliases: [pit_p024-pytorch-todevice-静默连续化陷阱]
---

# P024: PyTorch .to(device) 静默连续化陷阱

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_runtime.md` §28
**症状**: 测试假通过（名义上测了非连续场景，实际测的是连续场景）。
**case**: 适用场景：PagedAttention KV Cache（block_num 维度非连续）、IgnoreContiguous 算子、Scatter/Gather 类算子。示例代码展示了 CPU 上构造非连续 view 后 .to("npu:0") 导致连续化。
**原因**: PyTorch .to(device) 对非连续 tensor 做 contiguous copy，返回连续的新 tensor。
**修复**: 先搬后切 -- 先把完整连续 buffer 搬到 device，再在 device 上做 view。
