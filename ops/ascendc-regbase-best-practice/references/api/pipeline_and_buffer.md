---
title: Pipeline 与 Buffer
purpose: 解释 queue、buffer 和交接在 RegBase 设计中的位置，并把兼容路径与 RegBase 主路径区分开。
read_when:
  - 需要比较 `TQue` / `TBuf` fallback 语义。
  - 需要说明 UB buffer、queue 交接或分阶段搬运。
not_for:
  - 单个 VF arithmetic API 选择。
keywords:
  - pipeline
  - buffer
  - TQue
  - TBuf
next_reads:
  - regbase_api_sync.md
  - datacopy_best_practices.md
  - ../patterns/regbase_buffer_partitioning.md
depth: foundation
topic_type: api
---

# Pipeline 与 Buffer

真实 RegBase kernel 可以同时拥有 queue/buffer 外壳和 VF/寄存器计算核心。不要因为看到 `TQue`、`TBuf` 或 `LocalTensor` 就判定它不是 RegBase；关键是 compute core 是否进入 `__VEC_SCOPE__` 并使用寄存器级 API。

## 1. 三类 buffer

| 层 | 常见对象 | 职责 |
|---|---|---|
| GM | `GlobalTensor` | 输入、输出、workspace、tiling packet |
| UB | `TQue`、`TBuf`、`LocalTensor`、`__ubuf__` address | tile staging、copy handoff、临时存储 |
| 寄存器 | `RegTensor`、`MaskReg` | VF 计算、mask、短生命周期中间值 |

## 2. Queue 交接的含义

`EnQue` / `DeQue` 表示本地 stage readiness：

- `CopyIn` 准备好当前 UB tile。
- `Compute` 等待并消费该 tile。
- `CopyOut` 等待结果 tile 并写回。

这只是 UB pipeline 层的局部顺序，不是 VF 有效通道控制，也不是跨核同步。

## 3. 何时需要兼容路径说明

如果参考实现使用 queue-backed UB staging，应在设计中说明：

- queue 数量和每个 queue 的 buffer 大小。
- 是否双缓冲或 ping-pong。
- `CopyIn -> Compute -> CopyOut` 的 ownership 转移。
- VF body 从哪个 UB address load，结果 store 到哪里。

## 4. 设计禁区

- 不要把 `TQue` 当作 RegBase 的反例。
- 不要把 `RegTensor` 跨 tile 或跨 stage 长期保存。
- 不要让 UB buffer 规划和寄存器临时变量规划混在一张表里却不区分域。

## 相关文档

- [[regbase_api_sync]]
- [[datacopy_best_practices]]
- [[arithmetic_and_reduce]]
- [[../patterns/regbase_buffer_partitioning]]
