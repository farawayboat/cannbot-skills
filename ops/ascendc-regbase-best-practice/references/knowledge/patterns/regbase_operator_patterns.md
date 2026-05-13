---
title: RegBase 算子模式
purpose: 总结常见 RegBase 算子形态，帮助从需求选择 kernel / VF 结构。
read_when:
  - 需要判断算子属于 unary、binary、activation、fusion、reduction 或 broadcast。
  - 需要为 DESIGN.md 写分支场景。
not_for:
  - 单个 API 文档查询。
keywords:
  - operator
  - fusion
  - route
next_reads:
  - kernel_design_patterns.md
  - regbase_kernel_dataflow_patterns.md
  - reduction_patterns.md
depth: foundation
topic_type: pattern
---

# RegBase 算子模式

不同算子形态对应不同 VF 链和 buffer 压力。先分类，再写 API 映射。

## 1. 常见形态

| 形态 | 特征 | 设计重点 |
|---|---|---|
| Unary elementwise | 一个输入，一个输出 | `RegTensor` load -> 一元 API -> store，tail mask 简单 |
| Binary elementwise | 两个输入，一个输出 | 两个输入 tile 对齐，mask 一致 |
| Activation | GELU、SiLU、ReLU 等 | fp32 中间计算、近似公式、cast 回输出 dtype |
| Norm / RMSNorm | reduce + scale + elementwise | partial reduce、epsilon、scale dtype、UB scratch |
| Fusion chain | 多个 elementwise 合并 | 尽量把短生命周期中间值留在寄存器 |
| Reduction | 一个或多个维度聚合 | reduce 维度、partial result、跨 tile 合并 |
| Broadcast | shape 扩展或 scalar 输入 | broadcast 维度、stride、重复 load 策略 |

## 2. 分类后要写清

- 输入输出 tensor 形状和 dtype。
- 是否逐元素、是否有 reduce/broadcast。
- 是否适合 `ascend950 / RegBase` VF 链。
- 是否需要参考已有融合算子。
- 是否存在 MemBase fallback 或兼容路径。

## 3. 融合链路建议

- 把数学公式拆成寄存器级子操作。
- 尽量减少 UB 中间结果。
- 对每个中间 `RegTensor` 写生命周期。
- 对 tail mask 只生成一次并复用，除非不同阶段有效长度不同。

## 相关文档

- [[kernel_design_patterns]]
- [[regbase_kernel_dataflow_patterns]]
- [[reduction_patterns]]
- [[broadcast_patterns]]
