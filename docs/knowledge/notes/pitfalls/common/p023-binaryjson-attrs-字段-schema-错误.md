---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p023-binaryjson-attrs-字段-schema-错误
aliases: [pit_p023-binaryjson-attrs-字段-schema-错误]
---

# P023: binary.json attrs 字段 Schema 错误

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §13.1
**症状**: OPC tool failure 编译错误。
**case**: 错误信息 `parameter[rows]'s type should be [<class 'int'>], but actually is [str]`。错误写法用 "type"+"defaultValue"，正确写法用 "dtype"+"value"，且 value 必须是原生 JSON 类型（false 不是 "false"，[] 不是 "[]"）。
**原因**: attrs 字段名和值类型不符合规范。
**修复**: 使用 `{"name": "xxx", "dtype": "list_int", "value": []}` 格式。
