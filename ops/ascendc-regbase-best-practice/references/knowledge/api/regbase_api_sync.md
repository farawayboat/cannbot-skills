---
title: RegBase API 同步
purpose: 区分队列交接、VF 有效通道控制、本地事件标志、pipe barrier、强 barrier 和跨 core 协调，避免把所有同步混成一个概念。
read_when:
  - 任务需要同步决策树，而不是单个同步答案。
  - 需要设计或调试 RegBase kernel 周围的交接边界。
not_for:
  - 顶层算子分类。
  - 纯构建失败。
keywords:
  - sync
  - 队列交接
  - VF
  - overlap
next_reads:
  - ../patterns/regbase_sync_patterns.md
  - ../pitfalls/symptom_to_cause.md
  - regbase_api_whitelist.md
depth: foundation
topic_type: api
---

# RegBase API 同步

RegBase kernel 周围常见的同步概念包括：

- UB stage 交接。
- VF 内部有效通道控制。
- 本地定向事件同步。
- pipe-local barrier。
- 更强的 whole-kernel / all-core barrier。
- 跨核协调。

不要把这些都叫“同步”后混用。

## 1. 同步类型与典型原语

| 同步类型 | 协调对象 | 典型原语 | 使用场景 | 不应误认为 |
|---|---|---|---|---|
| 队列交接 | `CopyIn`、`Compute`、`CopyOut` 之间的 UB tile 就绪关系 | `EnQue`、`DeQue` | stage 等待当前 UB tile 就绪 | VF 内部事件同步 |
| VF 有效通道控制 | `__VEC_SCOPE__` 内有效通道与 load/store 语义 | `MaskReg`、`LoadDist`、`StoreDist` | 描述 VF body 如何 load、compute、store | barrier、flag 或队列同步 |
| 本地定向事件同步 | 手工 overlap 时 local pipe 的生产者/消费者顺序 | `SetFlag`、`WaitFlag` | 参考实现已使用 event flag 且确实 overlap MTE/vector | 简单 RegBase kernel 的默认要求 |
| Pipe-local barrier | 一个 pipe 或本地 pipe set 的顺序保证 | `PipeBarrier<PIPE_V>`、`PipeBarrier<PIPE_M>`、`PipeBarrier<PIPE_ALL>` | 特定 pipe 需要显式 barrier | 跨核或队列交接 |
| 全局/强 barrier | 更强的 block-wide 或 all-used-core 同步 | `SyncAll()` 或 workspace-backed `SyncAll` | 确实需要比 local flag 更强的同步点 | 普通 VF 顺序 |
| 跨核协调 | 不同 core 或 sub-block 的依赖 | `CrossCoreSetFlag`、`CrossCoreWaitFlag` | 一个 core 需要等待另一个 core 的进度 | 本地 UB 顺序的补丁 |

## 2. 默认判断

多数 RegBase 算子中：

- outer shell 可使用基于队列的 stage 交接。
- VF body 通常不需要显式事件同步。
- `SetFlag` / `WaitFlag` 是高级手工 overlap 特例。
- `PipeBarrier` 和 `SyncAll` 比普通 stage 顺序更重，只有排除轻量模型后才加入。

## 3. 决策路径

1. 判断问题属于 UB stage 就绪、VF 通道语义、显式 overlap、本地 pipe 顺序、更强 barrier 还是跨核依赖。
2. UB stage 就绪优先从 queue 生命周期或显式 stage 顺序处理。
3. VF body 内把 `MaskReg`、`LoadDist`、`StoreDist` 归为寄存器语义，不归为同步原语。
4. 手工 overlap pipe 时，先确认真实参考实现使用的 `HardEvent::*` 方向，再使用 `SetFlag` / `WaitFlag`。
5. 只有一个 local pipe 确实需要 fence 时才加 `PipeBarrier<PIPE_*>`。
6. 只有确实需要强同步时才用 `SyncAll`。
7. 只有真实跨 core 依赖才用跨核 flag。

## 相关文档

- [[../regbase_development_guide]]
- [[../patterns/regbase_sync_patterns]]
- [[../patterns/regbase_kernel_dataflow_patterns]]
- [[pipeline_and_buffer]]
- [[precision_and_runtime]]
