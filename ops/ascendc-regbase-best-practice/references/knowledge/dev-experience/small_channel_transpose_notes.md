---
title: 小通道转置笔记
purpose: 记录小 channel、transpose 或 layout 敏感场景下的 RegBase 判断经验。
read_when:
  - shape 中 channel 很小或 layout 转换占主要成本。
  - 需求类似 transpose、reorder、pack/unpack。
keywords:
  - channel
  - transpose
  - layout
next_reads:
  - complexity_and_route_selection.md
  - ../patterns/broadcast_patterns.md
  - ../patterns/regbase_buffer_partitioning.md
depth: practice
topic_type: experience
---

# 小通道转置笔记

小 channel 或 transpose 类场景容易把问题误判成纯 VF 计算。实际上瓶颈可能在 layout、stride 和 copy。

## 1. 先看 layout

- 输入是否连续。
- 输出是否连续。
- channel 维是否在内层。
- 每个 tile 是否能形成规则 load/store。

## 2. RegBase 适合的情况

- 每个 tile 内有稳定、规则的通道映射。
- pack/unpack 能在寄存器内完成。
- 中间值不需要大量 UB scratch。
- tail mask 简单。

## 3. 谨慎情况

- 每个通道对应的 GM/UB offset 高度不规则。
- 转置导致大量非合并 copy。
- 为了 RegBase 引入复杂 gather/scatter。
- Host 侧必须预处理输入 tensor，这通常不符合直接调用设计原则。

## 相关文档

- [[complexity_and_route_selection]]
- [[../patterns/broadcast_patterns]]
- [[../patterns/regbase_buffer_partitioning]]
