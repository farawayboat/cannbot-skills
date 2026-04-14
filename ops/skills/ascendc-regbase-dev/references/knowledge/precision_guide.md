---
name: Operator Precision Guide
description: Direct-invoke 算子的精度与数值稳定性指南，覆盖中间类型、累加顺序、cast 时机与常见数值风险
type: knowledge_card
platform: common
patterns: [operator, precision, numerical_stability, direct_invoke]
tags: [precision, fp16, bf16, fp32, accumulation, reduce, softmax, rsqrt, cast]
---

# Ascend C Regbase Precision Guide

本卡片面向 direct-invoke 算子开发。算子把多个步骤放进单个 kernel 后，中间态常停留在寄存器或 UB，精度风险通常高于拆分实现。

## 1. 中间类型

规则：

- reduce、sum、mean、variance 一类累加过程优先使用 fp32
- 含 `exp`、`log`、`rsqrt`、`div` 的链路优先使用 fp32
- 最终输出再根据接口要求 cast 回 fp16 或 bf16

## 2. Cast 时机

规则：

- 尽早提升关键中间态精度
- 不要在已经可能溢出的低精度中间值上继续做指数、倒数或归一化
- 只有在接口或落盘需要时才做降精度 cast

## 3. 累加顺序

规则：

- 优先使用平台支持的 reduce API
- 避免手写长链线性累加
- 长归约轴要关注分段归并和误差传播

## 4. 典型高风险场景

- softmax
- rms_norm / layer_norm
- 大规模 reduce
- 低精度输入上的多步非线性链路

## 5. 使用方法

设计或调试时建议按以下顺序检查：

1. 输入输出 dtype 是否合理
2. 中间关键节点是否已提升到 fp32
3. reduce 与 broadcast 是否保持稳定
4. cast 是否发生在正确位置
5. 平台 API 是否与目标 `kernel_mode` 一致

## 关联资料

- `regbase_operator_patterns.md`
- `ops/teams/ops-direct-invoke/workflows/development-guide.md`
- `/ascendc-api-best-practices`
