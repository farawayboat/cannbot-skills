---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p019-shape-和-hostdata-大小不匹配导致-driver-错误
aliases: [pit_p019-shape-和-hostdata-大小不匹配导致-driver-错误]
---

# P019: Shape 和 hostData 大小不匹配导致 driver 错误

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §5.1
**症状**: aclrtMemcpy 越界，driver 错误。
**case**: 错误信息 `Get_user_pages_fast fail, error 107017`。示例：shape={128,8,8,8} 需要 32768 元素但 hostData 只分配了 2048。
**原因**: aclCreateTensor 中 shape 决定设备内存需求，hostData 大小必须匹配。
**修复**: 验证 `GetShapeSize(shape) == hostData.size()`。
