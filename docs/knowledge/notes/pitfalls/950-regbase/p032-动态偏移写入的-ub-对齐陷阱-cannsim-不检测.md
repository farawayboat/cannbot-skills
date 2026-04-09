---
type: pitfall
platform: 950-regbase
verified: true
tags: [pitfall, verified]
related_apis: [DataCopy, DataCopyUnAlign]
note_id: pit_p032-动态偏移写入的-ub-对齐陷阱-cannsim-不检测
aliases: [pit_p032-动态偏移写入的-ub-对齐陷阱-cannsim-不检测]
---

# P032: 动态偏移写入的 UB 对齐陷阱 -- cannsim 不检测

**平台**: ascend950 regbase
**来源**: `draft/950/regbase/pitfalls_structure.md` §1.4
**症状**: cannsim 仿真通过但真机报 UB 非对齐错误。
**case**: 当 offset 来自运行时参数（如 520, 520%32=8）时，`DataCopy(ubAddr + offset, regTensor, mask)` 在真机上报错。必须改用 `StoreUnAlign` + `StoreUnAlignPost`。cannsim 功能仿真器不校验此约束。
**原因**: DataCopy 的 UB 端地址必须 32B 对齐，运行时计算的偏移可能不满足。
**修复**: offset 依赖运行时参数时，使用 StoreUnAlign/DataCopyUnAlign 等非对齐 API。

## Related

- [[oc_dynamic_mx_quant]] — shared: DataCopy, DataCopyUnAlign
