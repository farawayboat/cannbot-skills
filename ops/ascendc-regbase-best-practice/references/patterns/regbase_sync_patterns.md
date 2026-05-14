---
title: RegBase 同步模式
purpose: 按层组织 RegBase 同步模式，避免把 VF 内 `LocalMemBar`、MemBase event、queue handoff 或跨核 flag 混用。
read_when:
  - 设计涉及 stage 交接、overlap、barrier 或跨 core 协调。
  - 审查怀疑存在同步缺陷。
not_for:
  - 纯 API arithmetic 选择。
keywords:
  - sync
  - flag
  - barrier
next_reads:
  - ../api/regbase_api_sync.md
  - regbase_kernel_dataflow_patterns.md
  - ../pitfalls/symptom_to_cause.md
depth: foundation
topic_type: pattern
---

# RegBase 同步模式

同步必须按层设计。大多数 RegBase 算子的默认顺序来自 UB pipeline 的 stage 顺序，而不是显式事件 flag。

## 1. 层级模式

| 层 | 典型机制 | 用途 |
|---|---|---|
| UB pipeline | `EnQue` / `DeQue` 或显式 stage 顺序 | `CopyIn`、`Compute`、`CopyOut` 交接 |
| VF 有效通道 | `MaskReg` | 控制有效通道，不是同步 |
| VF 本地 memory 顺序 | `LocalMemBar<MemType::..., MemType::...>` | 本地 scratch 被 VF store 后再 load、非对齐 VF load/store 辅助状态复用 |
| 手工 overlap | `SetFlag` / `WaitFlag` + `HardEvent::*` | 手工 overlap MTE/vector work |
| Pipe 顺序 | `PipeBarrier<PIPE_*>` | 对单个 pipe 或本地 pipe set 加 fence |
| 强 barrier | `SyncAll` | 需要更强同步点时使用 |
| 跨核 | `CrossCoreSetFlag` / `CrossCoreWaitFlag` | 真实跨 core 生产者/消费者 |

## 2. 默认路径

- 先尝试用 stage ordering 表达本地顺序。
- VF 内只有本地 memory 访问顺序风险时才考虑 `LocalMemBar`。
- 只有参考实现或设计证明需要手工 overlap 时才引入 flag。
- `MaskReg` 只说明有效通道，有效性不等于同步。
- cross-core flag 不能修复本地 UB 顺序问题。

## 3. 审查问题

- 问题是否其实是 tail mask，而不是同步。
- 问题是否由 missing `EnQue` / `DeQue` ownership 导致。
- `LocalMemBar` 是否能对应真实的 store/load 或 scalar/vector 访问顺序。
- 事件 flag 的方向是否和生产者/消费者 pipe 匹配。
- `SyncAll` 是否过重，是否能用更小范围机制替代。

## 相关文档

- [[../api/regbase_api_sync]]
- [[regbase_kernel_dataflow_patterns]]
- [[../pitfalls/symptom_to_cause]]
