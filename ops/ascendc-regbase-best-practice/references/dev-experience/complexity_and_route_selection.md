---
title: 复杂度与路由选择
purpose: 判断任务是否适合 RegBase，以及是否需要拆分 route、分阶段实现或回退到兼容路径。
read_when:
  - 用户需求同时包含多个 shape、dtype 或融合链路。
  - 不确定 RegBase 是否比 MemBase 更合适。
keywords:
  - route
  - complexity
  - RegBase
next_reads:
  - requirements_analysis_patterns.md
  - ../patterns/kernel_design_patterns.md
  - ../pitfalls/regbase_vs_membase_confusions.md
depth: practice
topic_type: experience
---

# 复杂度与路由选择

RegBase 适合寄存器级 vector 计算、逐元素融合链路和 `DAV_3510` 上能从 VF/寄存器链获益的场景。并非所有算子都应该进入 RegBase。

## 1. 适合 RegBase 的信号

- 用户明确提到 RegBase、`RegTensor`、`__simd_vf__`、`asc_vf_call`。
- 目标架构是 `DAV_3510`，且计算形态适合 VF / 寄存器链。
- 核心计算是 elementwise、activation、轻量 fusion 或可局部化到 tile 的 vector 计算。
- 中间值生命周期短，适合放在寄存器。
- tail/mask 可用 `MaskReg` 清晰表达。

## 2. 需要谨慎的信号

- 大规模 reduction 跨 tile 或跨 core。
- 数据 layout 非连续且 offset 复杂。
- 需要大量 UB scratch 或多 pass。
- 同时要求多平台同一代码路径。
- 参考实现中没有类似实现，API 也不明确。

## 3. 路由建议

| 情况 | 建议 |
|---|---|
| `DAV_3510` 上的逐元素或 activation，且 API / 参考实现明确 | 优先作为 RegBase 候选 |
| 多 dtype 但数学一致 | 用 dtype route 区分 VF 链 |
| shape 差异大 | 拆 simple / general route |
| 复杂 reduction | 先设计 partial result，再决定是否 RegBase |
| API 不确定 | 先读白名单和真实参考实现，不要编造 |

## 相关文档

- [[requirements_analysis_patterns]]
- [[../patterns/kernel_design_patterns]]
- [[../pitfalls/regbase_vs_membase_confusions]]
