---
type: pitfall
platform: 950-regbase
verified: true
tags: [pitfall, verified]
related_apis: [DataCopyGather]
note_id: pit_p016-api-层次混淆-白名单名称不等于可用于-regtensor
aliases: [pit_p016-api-层次混淆-白名单名称不等于可用于-regtensor]
---

# P016: API 层次混淆 -- 白名单名称不等于可用于 RegTensor

**平台**: ascend950 regbase
**来源**: `draft/950/regbase/pitfalls_api.md` §4.8A
**症状**: 编译错误或逻辑错误。
**case**: 已知混淆对：`CreateVecIndex` 白名单存在但 RegTensor 版本不存在（应用 `Arange`）；`Gather` 白名单存在但纯 Reg->Reg 版本不存在（应用 `DataCopyGather`）。concat 算子 GenGatherIndex 的实际用法展示了正确的 MicroAPI 调用方式。
**原因**: api_whitelist.md 只确认"API 名称存在"，不确认"能用在什么数据结构上"。同名 API 可能有 LocalTensor 版本和 RegTensor 版本，签名完全不同。
**修复**: 推荐 RegTensor API 前，搜索 ops-* 仓库中 arch35/regbase 代码的实际调用确认兼容性。
