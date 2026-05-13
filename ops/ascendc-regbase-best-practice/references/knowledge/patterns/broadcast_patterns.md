---
title: Broadcast 模式
purpose: 说明 RegBase 中 scalar、row/column broadcast 和 shape 扩展的设计方式。
read_when:
  - 算子输入 shape 不一致。
  - 需要处理 scalar、逐通道或逐行参数。
not_for:
  - 完全同 shape 的 elementwise 算子。
keywords:
  - broadcast
  - scalar
  - stride
next_reads:
  - regbase_operator_patterns.md
  - regbase_buffer_partitioning.md
  - ../api/arithmetic_and_reduce.md
depth: foundation
topic_type: pattern
---

# Broadcast 模式

Broadcast 的核心不是“复制数据”，而是决定每个 VF 通道从哪里取对应输入。设计时必须说明 broadcast 维度、stride 和重复 load 策略。

## 1. 常见形态

| 形态 | 处理方式 |
|---|---|
| scalar broadcast | 使用 scalar helper，或先 `Duplicate` 到 `RegTensor` |
| 逐通道 | Host tiling 传 channel stride，VF 中按通道或 tile 读取 |
| per-row / per-col | 明确 row/col 主维和内存连续性 |
| shape 扩展 | 设计 GM/UB offset 映射，避免真实复制大 tensor |

## 2. 设计要求

- 写清楚 broadcast 发生在哪个维度。
- 写清楚每个输入的 GM/UB offset 计算。
- 如果某个值在 tile 内复用，说明放 UB 还是寄存器。
- tail mask 要同时覆盖 broadcast 输入和输出 store。

## 3. 常见错误

- 只写“支持 broadcast”，没有 stride 公式。
- 把 scalar 当成每个通道都从 GM load。
- 忽略非连续 broadcast 维度，导致 offset 错。
- broadcast 与 dtype cast 顺序不清楚。

## 相关文档

- [[regbase_operator_patterns]]
- [[regbase_buffer_partitioning]]
- [[../api/arithmetic_and_reduce]]
