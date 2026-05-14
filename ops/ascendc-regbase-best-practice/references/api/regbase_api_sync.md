---
title: RegBase API 同步
purpose: 区分 queue handoff、VF lane control、overlap event 和 cross-core coordination，确保同步选择留在正确层级。
read_when:
  - 任务需要同步决策树，而不是单个泛化同步答案。
  - 正在设计或调试 RegBase kernel 周围的 handoff boundary。
not_for:
  - 顶层算子分类。
  - 纯构建失败。
keywords:
  - sync
  - queue handoff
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

本卡片记录 RegBase kernel 周围常见的同步决策。需要区分：

- UB-stage handoff
- VF-internal lane control
- explicit event-driven overlap
- cross-core coordination

不要把这些都压成一个“sync”概念。

## 1. 默认理解

多数 RegBase operator 中：

- outer kernel shell 仍可使用 queue-based stage handoff。
- VF body 通常不需要显式 event synchronization。
- 高级 `SetFlag` / `WaitFlag` pattern 是特例，不是默认路径。

## 2. Queue-Based Stage Handoff

kernel 使用 queue-backed UB staging 时：

- `EnQue` 标记一个 UB tile 已 ready，可以给下一 stage。
- `DeQue` 让下一 stage 等到该 tile ready。

这是 kernel shell 内合法的 local stage ordering。它不表示任务自动离开 RegBase 路径。

这个模型用于回答：

- `CopyIn` 是否已经准备好当前 UB tile？
- `Compute` 现在能否消费它？
- `CopyOut` 现在能否写出完成的 UB tile？

## 3. VF Lane Control 不是 Event Sync

在 `__VEC_SCOPE__` 内：

- `MaskReg` 控制 active lanes。
- `LoadDist` 控制 UB data 如何 load 到 register object。
- `StoreDist` 控制 register result 如何写回 UB。

这些属于 VF execution model，不替代：

- queue lifecycle
- event flags
- cross-core coordination

## 4. 显式事件标志

只有设计确实手工 overlap movement 和 compute 时才使用 explicit flags。

典型 family：

- `SetFlag`
- `WaitFlag`
- `PipeBarrier`

典型用途：

- vector work 与 MTE work 之间的 ping-pong overlap。
- 证明 bug 是否由 stage ordering 缺失导致。
- 多个 concurrent UB slice 的高级 kernel。

不要给简单 RegBase kernel 加 explicit flags，除非真实参考算子证明需要。

## 5. Cross-Core Coordination

只有存在真实 inter-core dependency 时才使用 cross-core flags：

- `CrossCoreSetFlag`
- `CrossCoreWaitFlag`

它们不是 local UB stage ordering 的替代品。

## 6. RegBase Lane / Mask 代表接口

CANN 9.0.0 `reg_compute` header 中，mask 相关 VF-side 接口包括：

这里的 `__simd_callee__` 是 SDK RegBase primitive / helper 的声明形态。新算子的 VF 入口仍应写成 `__simd_vf__` 并通过 `asc_vf_call` 从 UB `Compute` 层进入。

```cpp
template <typename T, const RegTrait& regTrait = RegTraitNumOne>
__simd_callee__ inline MaskReg UpdateMask(uint32_t& scalarValue);

template <typename T, MaskPattern mode = MaskPattern::ALL,
          const RegTrait& regTrait = RegTraitNumOne>
__simd_callee__ inline MaskReg CreateMask();

__simd_callee__ inline void And(MaskReg& dst, MaskReg& src0, MaskReg& src1, MaskReg& mask);
__simd_callee__ inline void Or(MaskReg& dst, MaskReg& src0, MaskReg& src1, MaskReg& mask);
__simd_callee__ inline void Select(MaskReg& dst, MaskReg& src0, MaskReg& src1, MaskReg& mask);
```

这些接口描述 lane / mask 语义，不应写成 barrier 或 event primitive。

## 7. 实用决策路径

1. 判断问题是 UB-stage readiness、VF lane semantics、explicit overlap，还是 cross-core dependency。
2. UB-stage readiness 从 queue lifecycle 或稳定 stage ordering 开始。
3. VF body 内，把 `MaskReg` 和 `LoadDist` / `StoreDist` 放进“register semantics”桶，不放进“sync primitive”桶。
4. 引入 explicit flags 前，先检查使用它们的真实参考算子。
5. 只有设计确实跨 core 时才使用 cross-core flags。

## 相关文档

- [[../regbase_development_guide]]
- [[../patterns/regbase_sync_patterns]]
- [[../patterns/regbase_kernel_dataflow_patterns]]
- [[pipeline_and_buffer]]
- [[precision_and_runtime]]
