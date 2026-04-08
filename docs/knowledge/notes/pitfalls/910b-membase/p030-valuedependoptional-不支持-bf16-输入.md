---
type: pitfall
platform: 910b-membase
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p030-valuedependoptional-不支持-bf16-输入
aliases: [pit_p030-valuedependoptional-不支持-bf16-输入]
---

# P030: ValueDepend(OPTIONAL) 不支持 BF16 输入

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_api.md` §29
**症状**: gen_aclnn 编译错误。
**case**: 错误信息：`Error: ValueDepend input '<name>' type DT_BF16 is not supported. Supported types: DT_FLOAT, DT_FLOAT16, DT_DOUBLE, DT_BOOL, DT_INT8, ...`。
**原因**: ValueDepend 机制支持的类型集不包含 DT_BF16。
**修复**: 对包含 BF16 的输入不声明 SetValueDependInput。ValueDepend 仅用于整数类 shape/size 输入。
