---
title: 精度指南
purpose: 设计 RegBase 精度策略时使用，覆盖 dtype route、cast、mask、tail 和 accumulation。
read_when:
  - 设计涉及 fp16/bf16/fp32 转换。
  - 需要判断 atol/rtol 或数值稳定策略。
keywords:
  - precision
  - cast
  - accumulation
next_reads:
  - precision_failures.md
  - ../api/precision_and_runtime.md
  - ../patterns/reduction_patterns.md
depth: foundation
topic_type: pitfall
---

# 精度指南

## 1. 设计必须显式说明

- 输入 dtype、输出 dtype、VF 内部计算 dtype。
- cast 发生在 load 后、计算中还是 store 前。
- mask 是否覆盖所有可能越界或 padding 通道。
- reduce / norm 的 accumulation dtype。
- 比较、select 和近似公式的误差来源。

## 2. 常见策略

| 场景 | 策略 |
|---|---|
| activation | fp16/bf16 输入可升 fp32 做近似，再 cast 回输出 |
| RMSNorm / LayerNorm | sum/mean/variance 使用更高精度 accumulation |
| compare/select | mask 与两个分支 dtype 保持一致 |
| quant | 记录 scale、rounding、saturate 和输出范围 |
| tail | 无效通道不参与数学，也不写回有效输出 |

## 3. 验收建议

- 构造含 tail 的 shape。
- 覆盖正负值、零、极值、NaN/Inf 相关输入（如算子语义需要）。
- 对 fp16/bf16 明确 atol/rtol。
- 对 fusion 链路比较拆分参考实现。

## 相关文档

- [[precision_failures]]
- [[../api/precision_and_runtime]]
- [[../patterns/reduction_patterns]]
