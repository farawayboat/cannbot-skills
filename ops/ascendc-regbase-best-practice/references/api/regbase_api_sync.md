---
title: RegBase API 同步
purpose: 说明 RegBase/VF 内部真实可用的同步接口，并把它与 UB pipeline、MemBase event 和跨核同步分层。
read_when:
  - 需要判断 VF body 内是否需要同步或 memory barrier。
  - 代码中出现 `LocalMemBar`、`MemType`、非对齐 VF load/store 或本地 scratch 复用。
  - 审查中发现把 `SetFlag`、`WaitFlag`、`PipeBarrier` 写进 RegBase/VF 内部链路。
not_for:
  - 顶层算子分类。
  - 纯构建失败。
keywords:
  - sync
  - LocalMemBar
  - MemType
  - VF
next_reads:
  - ../patterns/regbase_sync_patterns.md
  - ../pitfalls/symptom_to_cause.md
  - regbase_api_whitelist.md
  - datacopy_best_practices.md
depth: foundation
topic_type: api
---

# RegBase API 同步

本卡片只记录 RegBase/VF 内部的同步接口和边界。`SetFlag`、`WaitFlag`、`PipeBarrier`、`CrossCoreSetFlag`、`CrossCoreWaitFlag` 属于普通 kernel-side / MemBase pipeline / 跨核协调层，不是 `AscendC::Reg::*` VF 内部 API。

CANN 9.0.0 `reg_compute` 头文件中，VF 内部可见的同步类接口是 `LocalMemBar`。它是本地 memory barrier，不是 event、queue handoff 或跨核同步。

## 1. 结论

- 普通连续 `RegTensor` 计算不需要默认插入同步。
- `MaskReg` 只控制 active lanes，不是同步 primitive。
- `LoadDist` / `StoreDist` 只描述 UB 与 register 之间的 load/store 分布策略，不是 barrier。
- `LocalMemBar` 只在 VF 内部存在本地 memory access 顺序风险时使用。
- 如果问题是 `CopyIn -> Compute -> CopyOut` 的 stage ownership，优先检查 `EnQue` / `DeQue` 或 kernel shell 的 stage 顺序；不要把它写成 VF 内同步问题。

## 2. VF 内部同步接口

来源：CANN 9.0.0 `basic_api/reg_compute/kernel_reg_compute_membar_intf.h`。

```cpp
template <MemType src, MemType dst>
__simd_callee__ inline void LocalMemBar();
```

`MemType` 定义在 `kernel_reg_compute_utils.h`：

```cpp
enum class MemType {
    VEC_STORE,
    VEC_LOAD,
    SCALAR_STORE,
    SCALAR_LOAD,
    VEC_ALL,
    SCALAR_ALL
};
```

真实代码中同一接口也常写成 `AscendC::MicroAPI::LocalMemBar`，因为 `MicroAPI` 是 `Reg` 的 SDK alias。

## 3. 支持的 MemType 组合

当前 header 通过 `static_assert` 限定组合。常用组合包括：

| 组合 | 典型含义 |
|---|---|
| `LocalMemBar<MemType::VEC_STORE, MemType::VEC_LOAD>()` | VF store 写本地 scratch 后，后续 VF load 重新读取 |
| `LocalMemBar<MemType::VEC_LOAD, MemType::VEC_STORE>()` | VF load 后，后续 VF store 复用相关本地地址或非对齐辅助状态 |
| `LocalMemBar<MemType::VEC_STORE, MemType::VEC_STORE>()` | 多次 VF store 之间需要固定本地写入顺序 |
| `LocalMemBar<MemType::VEC_STORE, MemType::SCALAR_LOAD>()` | VF store 后，标量路径读取同一本地数据 |
| `LocalMemBar<MemType::VEC_STORE, MemType::SCALAR_STORE>()` | VF store 与后续 scalar store 存在本地顺序依赖 |
| `LocalMemBar<MemType::VEC_LOAD, MemType::SCALAR_STORE>()` | VF load 后，标量写路径依赖该顺序 |
| `LocalMemBar<MemType::SCALAR_STORE, MemType::VEC_LOAD>()` | scalar store 后，VF load 读取本地数据 |
| `LocalMemBar<MemType::SCALAR_STORE, MemType::VEC_STORE>()` | scalar store 与后续 VF store 需要顺序 |
| `LocalMemBar<MemType::SCALAR_LOAD, MemType::VEC_STORE>()` | scalar load 与后续 VF store 需要顺序 |
| `LocalMemBar<MemType::VEC_ALL, MemType::VEC_ALL>()` | VF load/store 全量本地顺序 |
| `LocalMemBar<MemType::VEC_ALL, MemType::SCALAR_ALL>()` | VF 访问到 scalar 访问的全量本地顺序 |
| `LocalMemBar<MemType::SCALAR_ALL, MemType::VEC_ALL>()` | scalar 访问到 VF 访问的全量本地顺序 |

写代码前仍以当前 SDK header 的 `LocalMemBarImpl` 约束为准；不要猜新的 `MemType` 组合。

## 4. 何时使用

只有存在本地 memory 复用或访问类别切换时才考虑 `LocalMemBar`。常见场景：

- VF store 把中间结果写入 UB / local scratch，随后又通过 VF load 读回做二阶段归约。
- `LoadUnAlignPre` / `LoadUnAlign` / `StoreUnAlign` / `StoreUnAlignPost` 这类非对齐搬运辅助状态之间需要固定访问顺序。
- VF scatter / gather 更新本地表或计数区后，后续 VF 或 scalar 路径立刻读取同一片本地数据。
- reduction、prefix、histogram、topk 等算法复用同一 scratch 区，存在 `store -> load` 或 `load -> store` 顺序风险。

不需要 `LocalMemBar` 的常见场景：

- `Add -> Mul -> Exp` 这类全部停留在 `RegTensor` 上的寄存器计算链。
- 单次 `LoadAlign -> compute -> StoreAlign`，中间没有本地 scratch 复用。
- tail 控制、select 控制或 compare 结果传递；这些应靠 `MaskReg` 表达。
- `CopyIn` 和 `Compute` 之间的 UB buffer ownership；这属于 kernel shell 的 queue / stage ordering。

## 5. 非可编译结构示例

```cpp
__VEC_SCOPE__ {
    using namespace AscendC::Reg;

    RegTensor<float> tmp;
    RegTensor<float> acc;
    MaskReg mask = UpdateMask<float>(count);

    // 第一阶段：RegTensor -> 本地 scratch。
    StoreAlign<float, StoreDist::DIST_NORM_B32>(scratch, tmp, mask);

    // 本地 scratch 被重新作为 VF load 输入时，插入本地 memory barrier。
    LocalMemBar<MemType::VEC_STORE, MemType::VEC_LOAD>();

    // 第二阶段：本地 scratch -> RegTensor。
    LoadAlign<float, LoadDist::DIST_NORM>(acc, scratch);
}
```

具体使用时，`scratch` 的地址空间、load/store API 名称和模板参数必须以当前 SDK header 与参考实现为准。

## 6. 与 MemBase 同步的边界

| 层级 | 典型机制 | 是否 VF 内 API |
|---|---|---|
| RegBase VF 内部本地 memory 顺序 | `AscendC::Reg::LocalMemBar<src, dst>()` / `AscendC::MicroAPI::LocalMemBar<src, dst>()` | 是 |
| RegBase VF lane 控制 | `MaskReg`、`CreateMask`、`UpdateMask` | 是，但不是同步 |
| Kernel shell / UB pipeline | `EnQue` / `DeQue`、固定 stage 顺序 | 否 |
| MemBase / MTE 与 V overlap | `SetFlag` / `WaitFlag`、`PipeBarrier<PIPE_*>` | 否 |
| 跨核协调 | `CrossCoreSetFlag` / `CrossCoreWaitFlag` | 否 |

不要因为 RegBase kernel 的外壳用了 `TQue`、`DataCopyPad` 或事件 flag，就把这些 API 放进 `__simd_vf__` 的可调用面。

## 7. 审查检查项

- VF 内同步是否只使用 `LocalMemBar`。
- 每个 `LocalMemBar<src, dst>` 是否能对应真实的本地 memory 生产者和消费者。
- `MemType` 方向是否匹配：例如 store 后 load 应写 `VEC_STORE -> VEC_LOAD`。
- 是否把 `MaskReg`、`LoadDist`、`StoreDist` 误写成同步。
- 是否在 `__simd_vf__` 里混入 `SetFlag`、`WaitFlag`、`PipeBarrier` 或 `CrossCore*`。
- 如果只是普通寄存器计算链，是否删除了无依据的 barrier。

## 相关文档

- [[../regbase_development_guide]]
- [[../patterns/regbase_sync_patterns]]
- [[../patterns/regbase_kernel_dataflow_patterns]]
- [[datacopy_best_practices]]
- [[pipeline_and_buffer]]
