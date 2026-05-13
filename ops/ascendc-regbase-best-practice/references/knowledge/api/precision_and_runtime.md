---
title: 精度与运行时
purpose: 把 RegBase 中的 cast、精度策略、Host launch 和运行时护栏放到同一个检查路径中。
read_when:
  - 设计涉及 fp16/bf16 到 fp32 的计算链。
  - 需要确认 tail、mask、dtype route 或 Host launch 是否会导致运行时问题。
not_for:
  - 只检查 API 名称拼写。
keywords:
  - precision
  - runtime
  - cast
  - tail
next_reads:
  - regbase_api_reference.md
  - regbase_api_whitelist.md
  - ../pitfalls/precision_guide.md
depth: foundation
topic_type: api
---

# 精度与运行时

RegBase 精度问题通常不是单个 API 的问题，而是 dtype route、寄存器 cast、tail mask 和 Host launch 参数共同作用的结果。

## 1. dtype route 必须显式

设计中至少说明：

- 输入 dtype 和输出 dtype。
- VF 内部计算 dtype。
- 是否需要 fp16/bf16 -> fp32 扩展。
- 何时 cast 回输出 dtype。
- tail 通道的 mask 是否与 cast/store 使用同一有效长度。

## 2. 常见精度策略

| 场景 | 策略 |
|---|---|
| fp16/bf16 激活函数 | load 后扩展到 fp32，完成近似或多项式计算，再 cast 回窄类型 |
| compare/select | compare 使用明确 mask，select 两侧 dtype 保持一致 |
| reduce | 明确 partial accumulation dtype 和最终 cast 点 |
| quant/dequant | 说明 scale、zero point、rounding 和 saturate 策略 |

## 3. 运行时护栏

Host/tiling 层必须保证：

- `TILING_KEY` 与 dtype route 一致。
- blockDim 和每核工作量不会产生空分支或越界。
- UB buffer 大小覆盖对齐长度。
- VF loop count 与 tail count 都可解释。
- workspace 或临时 buffer 的生命周期清晰。

## 4. 审查信号

看到以下情况要回到设计阶段：

- 伪代码没有说明 cast 方向。
- tail mask 与 store 长度不一致。
- Host 侧 shape/stride 假设没有进入 tiling packet。
- 精度策略只写“使用 fp32 提高精度”，没有说明输入输出转换。

## 相关文档

- [[regbase_api_reference]]
- [[regbase_api_whitelist]]
- [[arithmetic_and_reduce]]
- [[../pitfalls/precision_guide]]
