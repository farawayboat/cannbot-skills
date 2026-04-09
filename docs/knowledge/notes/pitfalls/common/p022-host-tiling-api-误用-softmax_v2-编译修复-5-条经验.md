---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p022-host-tiling-api-误用-softmax_v2-编译修复-5-条经验
aliases: [pit_p022-host-tiling-api-误用-softmax_v2-编译修复-5-条经验]
---

# P022: Host Tiling API 误用 -- softmax_v2 编译修复 5 条经验

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_tiling.md` §34, `draft/910b/pitfalls_tiling.md` §34
**症状**: 多种编译错误。
**case**: 来自 softmax_v2 算子编译修复过程的具体错误：
1. `has no member named 'RunTiling'; did you mean 'DoTiling'?` -- 使用 DoTiling() 替代
2. `'virtual bool IsCapable()' is protected within this context` -- 不直接调用，让 DoTiling() 内部判断
3. `'const class gert::RuntimeAttrs' has no member named 'GetArraySize'` -- 用 GetAttrPointer<T>(index) + nullptr 检查
4. `'ops' has not been declared` -- ops::CeilDiv 是 __aicore__ 限定，host 侧自定义 CeilDiv 函数
5. `Attr key:[dtype] is not exist in json` -- binary.json attrs 用 "dtype"+"value" 而非 "type"+"defaultValue"
**原因**: API 签名误记、host/kernel 编译隔离、JSON 字段名规范。
**修复**: 见各子项修复方案。
