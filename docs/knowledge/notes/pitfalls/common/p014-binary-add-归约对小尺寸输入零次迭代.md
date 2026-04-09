---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: [ReduceSum]
note_id: pit_p014-binary-add-归约对小尺寸输入零次迭代
aliases: [pit_p014-binary-add-归约对小尺寸输入零次迭代]
---

# P014: Binary-Add 归约对小尺寸输入零次迭代

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_api.md` §4.4, `draft/910b/pitfalls_api.md` §4.4
**症状**: 不崩溃、不报错，但输出数值完全错误（与预期值无任何关联）。
**case**: 当输入列数 numColAlign < 4*V_LENGTH (256 for float) 时，归约循环迭代次数为 0，不执行任何计算。影响范围：所有使用 Binary-Add 归约的算子（rms_norm、layer_norm、softmax 等），hidden_size < 256 for float 时触发。
**原因**: 循环终止条件 `loopNum = (count/2 - VL) / VL`，当 count < 2*VL 时 loopNum 为 0，使用 UB 中未初始化残值作为归约输出。
**修复**: 在 Binary-Add 归约前添加 fallback 路径，小尺寸输入使用 ReduceSum 单步完成。

## Related

- [[api_ReduceSum]] — related_apis references ReduceSum
