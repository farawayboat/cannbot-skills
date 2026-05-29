# AddCustom — SPEC 自审报告

**状态**: ✅通过

**spec.yaml 路径**: operators/add_custom/docs/spec.yaml
**REQUIREMENTS.md 路径**: operators/add_custom/docs/REQUIREMENTS.md

## 13 条 SPEC-* 条款评审

| 条款 ID | 状态 | spec 字段值 | REQUIREMENTS 来源 | 证据 / 备注 |
|---------|------|-------------|------------------|------------|
| SPEC-CHIP-1 | ✓ | `supported_chips: [Ascend910B]` | §2 运行环境: "芯片号: Ascend910B" | 单元素集合相等，字段值与需求完全对齐 |
| SPEC-DAV-1 | ⚠ | v1 暂缓 — `dav_macros` 尚未纳入 schema | §2 编译宏架构: DAV_2201 | DAV 宏由 REQUIREMENTS / DESIGN 承载，不在 spec schema 范围内 |
| SPEC-DTYPE-1 | ✓ | `supported_combinations` 中出现的输入 dtype 集: {float16, bfloat16, float32} | §4.3 数据类型支持: [x] float16, [x] float32, [x] bfloat16 | 输入 dtype 集合相等 ({float16, bfloat16, float32}) |
| SPEC-DTYPE-2 | ✓ | `input1.dtype_set`: [float16, bfloat16, float32]; `input2.dtype_set`: [float16, bfloat16, float32] | §4.3 数据类型支持: float16 / bfloat16 / float32 | 两个输入的 dtype_set 均覆盖全部需求数据类型 |
| SPEC-IO-1 | ✓ | inputs: [input1, input2]; outputs: [output] | §5.1 ACLNN 接口: `aclnnAddCustomGetWorkspaceSize(const aclTensor* input1, const aclTensor* input2, aclTensor* output, ...)` | 2 输入 1 输出，名称对齐 |
| SPEC-ARG-1 | ⚠ | v1 暂缓 — `interface_binding.arg_order` 尚未纳入 schema | §5.1 参数列表 | 接口绑定尚未纳入 spec schema，待扩展后启用 |
| SPEC-ERROR-1 | ✓ | `error_codes`: [null_input, shape_mismatch] | §8 约束与要求: 无显式错误码定义 | REQUIREMENTS §8 未定义错误码集合 (∅)；spec 错误码 ⊇ ∅ 成立。null_input 和 shape_mismatch 与 §5.3 边界约束 (空 tensor 支持、numpy 广播规则) 语义一致 |
| SPEC-PERF-1 | ⚠ | v1 暂缓 — `performance_baseline` 尚未纳入 schema | §7 性能要求: 无特殊要求 | 性能基线尚未纳入 spec schema，待扩展后启用 |
| SPEC-RES-1 | ⚠ | v1 暂缓 — `performance_budget` 尚未纳入 schema | §8.2 资源约束: 无特殊资源约束 | 资源预算尚未纳入 spec schema，待扩展后启用 |
| SPEC-FORMULA-1 | ✓ | `formula`: "output = input1 + input2" | §4.1 数学公式: output = input1 + input2 | formula 引用了所有 input name (input1, input2) |
| SPEC-PARADIGM-1 | ✓ | `category`: elementwise; `paradigms`: [Elementwise, Broadcast] | §4.1: "element-wise add, with broadcast" | category=elementwise 隐含 Elementwise 范式；REQUIREMENTS 描述"with broadcast" 暗示 Broadcast 修饰范式。paradigms 与 category 对齐 |
| SPEC-LIFECYCLE-1 | ✓ | spec 未设置 lifecycle 字段（缺失时 schema 默认视为 "stable"） | REQUIREMENTS 全文无 experimental/deprecated 标记 | 无冲突，算子为基本元素级加法，按 schema 默认视为 "stable" |
| SPEC-INTERFACE-1 | ⚠ | v1 暂缓 — `interface_binding.*` 尚未纳入 schema | §5 ACLNN / §6 GE IR 定义 | 接口绑定尚未纳入 spec schema，待扩展后启用 |

## 问题清单

无 — 全 13 条条款均 ✓ 或 ⚠（暂缓），无 ❌。

---

## 评审结论

| 维度 | 值 |
|------|----|
| **状态** | ✅通过 |
| **条款总数** | 13 |
| ✓ 通过 | 8 条 (SPEC-CHIP-1, SPEC-DTYPE-1, SPEC-DTYPE-2, SPEC-IO-1, SPEC-ERROR-1, SPEC-FORMULA-1, SPEC-PARADIGM-1, SPEC-LIFECYCLE-1) |
| ⚠ 暂缓(v1) | 5 条 (SPEC-DAV-1, SPEC-ARG-1, SPEC-PERF-1, SPEC-RES-1, SPEC-INTERFACE-1) |
| ❌ 失败 | 0 条 |

spec.yaml 已通过 13 条 SPEC-* 条款级评审。所有机器可判项与 REQUIREMENTS.md 一致，无冲突。建议直接进入方案设计阶段。
