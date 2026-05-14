---
title: RegBase Buffer 划分
purpose: 按 GM、UB、寄存器域规划数据驻留，避免把 buffer 与寄存器生命周期混在一起。
read_when:
  - tile buffer、scratch 或寄存器临时变量放置不清楚。
  - 需要评估 UB 使用量。
not_for:
  - 纯 API 签名查询。
keywords:
  - GM
  - UB
  - RegTensor
next_reads:
  - regbase_kernel_dataflow_patterns.md
  - ../api/pipeline_and_buffer.md
  - ../dev-experience/regbase_kernel_case_notes.md
depth: foundation
topic_type: pattern
---

# RegBase Buffer 划分

RegBase buffer 规划应按域写清楚：GM 保存全局数据，UB 保存当前 tile 和临时 scratch，寄存器保存 VF 内短生命周期值。

## 1. 域表

| 域 | 常见对象 | 用途 |
|---|---|---|
| GM | `GlobalTensor`、workspace、tiling | 输入、输出、全局临时数据 |
| UB | `TQue`、`TBuf`、`LocalTensor`、raw `__ubuf__` pointer | tile staging、copy、临时 scratch |
| 寄存器 | `RegTensor<T>`、`MaskReg` | VF 操作数、mask、cast/compare/select 中间值 |

## 2. 规划顺序

1. 先确定每个 tile 的输入和输出 UB 大小。
2. 再确认中间 UB scratch 是否真的需要。
3. 再列出 VF 内 `RegTensor` 临时变量。
4. 最后计算总 UB 使用量和对齐方式。

## 3. 何时放 UB

- 值需要跨多个 VF loop 复用。
- 值需要在 `CopyOut` 前以 tile 形式存在。
- 值太大，不能只靠寄存器链表达。

## 4. 何时放寄存器

- 值只在一个 VF 链内使用。
- cast、compare、select、fused arithmetic 的中间结果。
- tail mask 或 compare mask。

## 5. 常见错误

- 把每个数学中间值都物化为 UB buffer，导致 UB 爆掉。
- 让 `RegTensor` 跨 `__VEC_SCOPE__` 或跨 tile 保存。
- UB 大小按有效长度算，但 offset 按对齐长度走，二者不一致。
- 没有把 ping-pong buffer 的双份开销算进去。

## 相关文档

- [[regbase_kernel_dataflow_patterns]]
- [[../api/pipeline_and_buffer]]
- [[../dev-experience/regbase_kernel_case_notes]]
