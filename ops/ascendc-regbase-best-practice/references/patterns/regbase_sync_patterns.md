---
title: RegBase 同步模式
purpose: 说明 RegBase VF 内同步模式以 `LocalMemBar` 为核心，外层 pipeline / event / cross-core 只作为边界识别。
read_when:
  - 设计涉及 VF local scratch 复用、非对齐 VF load/store 或 local memory barrier。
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

RegBase VF 内同步优先看 `AscendC::Reg::LocalMemBar<src, dst>()`。它只解决 VF / scalar 对本地 memory 的访问顺序，不解决 GM/UB MTE 搬运、TQue ownership 或跨核协同。

## 1. VF 内同步模式

| 场景 | 推荐接口 | 检查点 |
|---|---|---|
| VF store 后 VF load 读取同一片 local scratch | `LocalMemBar<MemType::VEC_STORE, MemType::VEC_LOAD>()` | 是否确实存在 `Store* -> Load*` 的本地 memory 生产者 / 消费者关系 |
| VF store 后 scalar load 读取相关本地数据 | `LocalMemBar<MemType::VEC_STORE, MemType::SCALAR_LOAD>()` | 是否来自真实参考实现或当前 SDK 内部模式 |
| 多个 VF store 之间需要顺序 | `LocalMemBar<MemType::VEC_STORE, MemType::VEC_STORE>()` | 是否是同一 scratch / 辅助状态复用，而不是普通输出 store |
| VF / scalar 全量访问顺序 | `LocalMemBar<MemType::VEC_ALL, MemType::VEC_ALL>()` 等 `_ALL` 组合 | 是否能证明小范围组合不够 |

完整组合表见 [[../api/regbase_api_sync]]。不要猜未在当前 SDK header 中支持的 `MemType` 组合。

## 2. 默认判断顺序

- 先确认问题是否真在 VF 内 local memory，而不是 tail mask、dtype cast 或 UB buffer ownership。
- VF 内只有本地 memory 访问顺序风险时才考虑 `LocalMemBar`。
- 普通 `LoadAlign -> Add/Mul/Exp -> StoreAlign` 的寄存器链不需要 barrier。
- `MaskReg` 只说明有效通道，有效性不等于同步。
- 如果必须加 `LocalMemBar`，设计里要写清楚生产者、消费者和 `MemType` 方向。

## 3. 外层边界

这些机制可以出现在 RegBase kernel 的 outer shell，但不是 VF 内同步 API：

| 层 | 典型机制 | 边界说明 |
|---|---|---|
| UB pipeline | `EnQue` / `DeQue` 或显式 stage 顺序 | `CopyIn`、`Compute`、`CopyOut` 交接 |
| 手工 overlap | `SetFlag` / `WaitFlag` + `HardEvent::*` | 只在设计证明需要 overlap 时引入 |
| Pipe 顺序 | `PipeBarrier<PIPE_*>` | 约束 pipe，不表达 `RegTensor` / local scratch 顺序 |
| 强 barrier | `SyncAll` | 更大范围同步，不能替代 VF 内 `LocalMemBar` |
| 跨核 | `CrossCoreSetFlag` / `CrossCoreWaitFlag` | 真实跨 core 生产者 / 消费者 |

## 4. 审查问题

- 是否把 outer shell 的 flag / pipe barrier 写进了 `__simd_vf__`。
- `LocalMemBar` 是否能对应真实的 VF store/load 或 scalar/vector 访问顺序。
- `MemType` 方向是否匹配真实生产者和消费者。
- `MaskReg` 只说明有效通道，有效性不等于同步。
- 问题是否其实是 tail mask、missing `EnQue` / `DeQue` ownership 或跨核消费者，而不是 VF 内同步。

## 相关文档

- [[../api/regbase_api_sync]]
- [[regbase_kernel_dataflow_patterns]]
- [[../pitfalls/symptom_to_cause]]
