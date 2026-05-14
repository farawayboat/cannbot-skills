---
title: 需求分析模式
purpose: 把用户需求转成 RegBase 设计所需的 shape、dtype、平台、路由、数据流和验证问题。
read_when:
  - Step 2 设计前需要梳理需求。
  - 用户只给了自然语言目标。
keywords:
  - requirements
  - analysis
  - route
next_reads:
  - complexity_and_route_selection.md
  - ../patterns/kernel_design_patterns.md
  - ../reference-ops/open_source_operator_table.md
depth: practice
topic_type: experience
---

# 需求分析模式

## 1. 需要提取的信息

- 算子数学公式。
- 输入输出 shape、dtype、layout。
- 目标架构，是否 `DAV_3510`。
- 是否明确要求 RegBase / `RegTensor` / `asc_vf_call` / `__simd_vf__`。
- 是否逐元素、融合链路、reduction、broadcast 或特殊 layout。
- 精度标准和参考输出。

## 2. RegBase 路由判断

如果用户明确提到 RegBase 关键词，进入 RegBase 设计分支，并检查真实参考实现和 API 依据。如果没有关键词，但目标架构是 `DAV_3510` 且核心是 vector/逐元素/融合链路，可作为 RegBase 候选，并在 DESIGN.md 记录触发依据。

## 3. 设计前问题清单

- 是否能找到相似参考实现。
- tail 是否存在，mask 如何处理。
- dtype route 是否需要 fp32 中间计算。
- UB 是否能容纳 tile 和 scratch。
- 是否需要高级同步。

## 相关文档

- [[complexity_and_route_selection]]
- [[../patterns/kernel_design_patterns]]
- [[../reference-ops/open_source_operator_table]]
