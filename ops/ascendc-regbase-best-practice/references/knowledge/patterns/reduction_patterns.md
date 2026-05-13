---
title: Reduction 模式
purpose: 说明 RegBase 中 reduction 维度、partial result、mask 和 dtype accumulation 的设计方式。
read_when:
  - 算子包含 sum、max、min、mean、norm 或类似聚合。
  - 不清楚 reduce 在 VF 内完成还是跨 tile 合并。
not_for:
  - 纯 elementwise unary 算子。
keywords:
  - reduction
  - partial
  - accumulation
next_reads:
  - regbase_operator_patterns.md
  - ../pitfalls/precision_guide.md
  - ../api/arithmetic_and_reduce.md
depth: foundation
topic_type: pattern
---

# Reduction 模式

Reduction 在 RegBase 中需要同时考虑 reduce 维度、tile 切分、partial result 和 dtype accumulation。不要只写一个 `ReduceSum` 名称就结束设计。

## 1. 先回答四个问题

1. reduce 维度是哪一个，内存是否连续。
2. 一个 tile 能否覆盖完整 reduce 维度。
3. partial result 存在 register、UB 还是 GM。
4. accumulation dtype 是什么，最终何时 cast。

## 2. 常见方案

| 场景 | 方案 |
|---|---|
| reduce 维度在一个 tile 内 | VF 内 reduce，结果写回 UB |
| reduce 维度跨多个 tile | 每 tile 生成 partial，再在 UB 或后续 pass 合并 |
| reduce 后继续 elementwise | 尽量在寄存器或 UB 中保留 partial，减少 GM 往返 |
| mean / variance | sum 与 count 要同时明确，除法和 epsilon 在精度策略里说明 |

## 3. tail 与 mask

- reduce tail 必须用 `MaskReg` 控制无效通道。
- padding 值必须符合 reduce 语义，例如 max 的 padding 不能影响结果。
- partial result 合并时要说明是否包含 tail count。

## 4. 审查红线

- 没有说明 reduce 是否跨 tile。
- accumulation dtype 不明确。
- padding 值可能改变 max/min/sum 语义。
- 把 reduction API 当作已存在但没有文档依据。

## 相关文档

- [[../api/arithmetic_and_reduce]]
- [[../pitfalls/precision_guide]]
- [[regbase_operator_patterns]]
