<!-- @file: api_reference_sync.md
     @topic: api, kernel, sync, multicore, ascend950
     @agents: implementer, compile_debugger
     @platform: ascend950 -->
# ascend950 同步与多核 API 参考

> 本文件覆盖多核同步、事件管理、Cache 一致性等 API。
> 消费者：implementer（混合核/多核算子）、compile_debugger
> 触发条件：design.md 中出现 AIC、CrossCore 或多核同步

---

<!-- @keywords: PipeBarrier, PIPE_V, PIPE_MTE2, PIPE_MTE3, PIPE_MTE1, PIPE_M, PIPE_FIX, PIPE_ALL, 流水线屏障, 同步 -->
## §1 PipeBarrier [MR]

### 完整 PIPE 类型

`PipeBarrier<PIPE_X>()` 用于在当前核（AIV 或 AIC）内部插入流水线屏障，确保指定流水线的所有前序指令完成后再继续执行。

| PIPE 类型 | 含义 | 典型场景 |
|-----------|------|---------|
| `PIPE_V` | 等待 Vector 单元完成 | 纯 AIV 算子中两次向量计算之间的依赖 |
| `PIPE_MTE2` | 等待 MTE2（GM->UB 搬运）完成 | DataCopy 后再对 UB 数据做计算前 |
| `PIPE_MTE3` | 等待 MTE3（UB->GM 搬运）完成 | CopyOut 后确保数据落入 GM 再触发下一次读 |
| `PIPE_MTE1` | 等待 MTE1（GM->L1）完成 | LoadData 到 L1 之后再触发 M 核计算 |
| `PIPE_M` | 等待 M（Cube）单元完成 | Matmul 后 L0C 数据准备好 |
| `PIPE_FIX` | 等待 FIX（Fixpipe/标量后处理）单元完成 | AIC 侧 FixPipe 完成后通知 AIV |
| `PIPE_ALL` | 等待所有流水线完成 | 跨 UB bank 复用、协同多路计算之间 |

### 典型用法

```cpp
// 来源：ops-nn/activation/leaky_relu/op_kernel/arch35/leaky_relu_regbase.h
DataCopy(dst, src, len);
PipeBarrier<PIPE_MTE2>();   // 等 GM->UB 搬入完成
Mul(dst, dst, scalar);
PipeBarrier<PIPE_V>();      // 等向量运算完成
DataCopy(gmOut, dst, len);
PipeBarrier<PIPE_MTE3>();   // 等 UB->GM 搬出完成
```

```cpp
// 来源：ops-nn/norm/rms_norm/op_kernel/rms_norm_whole_reduce_sum.h
// PIPE_MTE3 用于等待 workspace 写出完成后再触发 SyncAll
PipeBarrier<PIPE_MTE3>();
SyncAll();
```

```cpp
// 来源：ops-nn/experimental/activation/silu_mul/op_kernel/silu_mul.h
// PIPE_ALL 用于需要同时等待多路流水线时（场景：UB 复用）
PipeBarrier<PIPE_ALL>();
```

```cpp
// 来源：ops-nn/matmul/common/cmct/block/block_mmad_mx.h
// PIPE_MTE1 用于 LoadData 到 L0A/L0B 之后
AscendC::LoadData(l0a[i * m1 * BLOCK_CUBE * C0_SIZE], al1Local, loadDataParams);
PipeBarrier<PIPE_MTE1>();
```

---

<!-- @keywords: HardEvent, SetFlag, WaitFlag, V_MTE2, MTE2_V, V_MTE3, MTE3_V, MTE3_MTE2, M_FIX, 事件同步, event_t -->
## §2 HardEvent 枚举 [MR]

`HardEvent` 枚举定义了两个硬件单元之间的流水线依赖关系。命名规则为 `触发方_等待方`（即"A 写完数据，B 可以开始读"的语义）。

### 完整枚举表

| 枚举值 | 触发方 | 等待方 | 含义 | 典型示例算子 |
|--------|--------|--------|------|------------|
| `V_MTE2` | Vector | MTE2 | V 完成写 UB，MTE2 可以搬出 | softmax, lstm_grad |
| `MTE2_V` | MTE2 | Vector | MTE2 搬入完成，V 可以开始计算 | softmax, pse |
| `V_MTE3` | Vector | MTE3 | V 完成运算，MTE3 可以搬出到 GM | batch_norm_grad, pse |
| `MTE3_V` | MTE3 | Vector | MTE3 搬出完成，V 可以复用 UB | batch_norm_grad |
| `MTE3_MTE2` | MTE3 | MTE2 | MTE3 完成，MTE2 可以使用空 L1 | softmax |
| `MTE2_MTE3` | MTE2 | MTE3 | MTE2 搬入完成，MTE3 可以处理 | thnn_fused_lstm |
| `V_S` | Vector | Scalar | V 完成，S 可以读取 UB 结果 | gelu_quant, apply_fused_ema_adam |
| `S_V` | Scalar | Vector | S 完成控制流，V 可以继续 | gelu_quant, adaptive_max_pool3d |
| `S_MTE2` | Scalar | MTE2 | S 计算完索引，MTE2 可以搬运 | adaptive_avg_pool3d |
| `MTE2_S` | MTE2 | Scalar | MTE2 搬入完成，S 可以读取数据 | adaptive_avg_pool3d, moe_permute |
| `S_MTE3` | Scalar | MTE3 | S 写好 UB，MTE3 可以搬出 | rms_norm_grad |
| `MTE3_S` | MTE3 | Scalar | MTE3 搬出完成，S 可以继续 | rms_norm_grad, pse |
| `M_MTE1` | Matmul | MTE1 | M 释放 L0A/L0B，MTE1 可以重新加载 | block_mmad_iterbatch |
| `MTE1_M` | MTE1 | Matmul | MTE1 完成，M 可以开始计算 | block_mmad_iterbatch |
| `MTE1_MTE2` | MTE1 | MTE2 | L1 准备好，MTE2 可以读取 | block_mmad_iterbatch |
| `MTE2_MTE1` | MTE2 | MTE1 | MTE2 释放 L1，MTE1 可以重新加载 | bidirection_lstm |
| `M_FIX` | Matmul | Fixpipe | M 输出到 L0C，Fixpipe 可以处理 | block_mmad_iterbatch |
| `V_M` | Vector | Matmul | V 写好 UB，M 可以使用 | bidirection_lstm |
| `M_V` | Matmul | Vector | M 输出完成，V 可以读取结果 | bidirection_lstm |

### 典型用法（SetFlag / WaitFlag 配对）

```cpp
// 来源：ops-nn/pooling/adaptive_avg_pool3d/op_kernel/adaptive_avg_pool3d_common.h
// 标准 FetchEventID + SetFlag + WaitFlag 模式
__aicore__ inline void SToMTE2Sync()
{
    event_t eventIDSToMTE2 = static_cast<event_t>(GetTPipePtr()->FetchEventID(HardEvent::S_MTE2));
    SetFlag<HardEvent::S_MTE2>(eventIDSToMTE2);
    WaitFlag<HardEvent::S_MTE2>(eventIDSToMTE2);
}

__aicore__ inline void MTE3ToSSync()
{
    event_t eventIDMTE3ToS = static_cast<event_t>(GetTPipePtr()->FetchEventID(HardEvent::MTE3_S));
    SetFlag<HardEvent::MTE3_S>(eventIDMTE3ToS);
    WaitFlag<HardEvent::MTE3_S>(eventIDMTE3ToS);
}
```

```cpp
// 来源：ops-nn/activation/softmax/op_kernel/softmax.h
// 固定 EVENT_ID0 模式（单路流水无需动态分配）
SetFlag<HardEvent::MTE2_V>(EVENT_ID0);
WaitFlag<HardEvent::MTE2_V>(EVENT_ID0);
// ... 向量计算 ...
SetFlag<HardEvent::V_MTE3>(EVENT_ID0);
WaitFlag<HardEvent::V_MTE3>(EVENT_ID0);
// ... 搬出 ...
SetFlag<HardEvent::MTE3_MTE2>(EVENT_ID0);
WaitFlag<HardEvent::MTE3_MTE2>(EVENT_ID0);
```

```cpp
// 来源：ops-nn/matmul/common/cmct/block/block_mmad_iterbatch.h
// AIC 侧 M_FIX 事件：等 Fixpipe 完成 L0C -> UB -> GM 的 CopyOut
AscendC::SetFlag<AscendC::HardEvent::M_FIX>(l0CEventID_ & 0x1);
AscendC::WaitFlag<AscendC::HardEvent::M_FIX>(l0CEventID_ & 0x1);
```

---

<!-- @keywords: GetTPipePtr, FetchEventID, AllocEventID, ReleaseEventID, 事件管理, 双缓冲, event_t -->
## §3 GetTPipePtr() 事件管理 [R*]

### 三种方法

| 方法 | 说明 | 典型场景 |
|------|------|---------|
| `FetchEventID(HardEvent::X_Y)` | 动态申请并立即使用，调用者不保存 | 函数内一次性同步 |
| `AllocEventID<HardEvent::X_Y>()` | 申请后保存到成员变量，可多次复用 | 对象初始化阶段，后续循环复用 |
| `ReleaseEventID<HardEvent::X_Y>(id)` | 释放 AllocEventID 申请的事件 ID | 对象析构或清理阶段 |

### FetchEventID 用法

```cpp
// 来源：ops-nn/norm/batch_norm_grad/op_kernel/arch35/batch_norm_grad_full_load_regbase.h
// FetchEventID 返回 event_t，直接配合 SetFlag/WaitFlag 使用
event_t V_MTE3_EVENT   = static_cast<event_t>(GetTPipePtr()->FetchEventID(HardEvent::V_MTE3));
event_t MTE3_MTE2_EVENT = static_cast<event_t>(GetTPipePtr()->FetchEventID(HardEvent::MTE3_MTE2));

// 循环中使用 bufferIdx 实现双缓冲
WaitFlag<HardEvent::MTE3_MTE2>(MTE3_MTE2_EVENT + bufferIdx);
// ... 计算 ...
SetFlag<HardEvent::V_MTE3>(V_MTE3_EVENT + bufferIdx);
WaitFlag<HardEvent::V_MTE3>(V_MTE3_EVENT + bufferIdx);
SetFlag<HardEvent::MTE3_MTE2>(MTE3_MTE2_EVENT + bufferIdx);
```

### FetchEventID 泛型模板用法

```cpp
// 来源：ops-nn/matmul/quant_matmul_reduce_sum/op_kernel/quant_matmul_reduce_sum_init_output.h
// 另一种写法：模板参数形式（等价）
TEventID eventId = GetTPipePtr()->FetchEventID<HardEvent::MTE2_MTE3>();
SetFlag<HardEvent::MTE2_MTE3>(eventId);
WaitFlag<HardEvent::MTE2_MTE3>(eventId);
```

### AllocEventID + ReleaseEventID 用法

```cpp
// 来源：ops-nn/rnn/bidirection_lstm/op_kernel/lstm_bidir_fp16.cpp
// 在对象初始化函数中批量分配所有需要的事件 ID
__aicore__ inline void LstmBidirFP16::InitEventId()
{
    eventIdVToMTE2[0]    = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::V_MTE2>());
    eventIdVToMTE2[1]    = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::V_MTE2>());
    eventIdVToMTE3[0]    = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::V_MTE3>());
    eventIdVToMTE3[1]    = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::V_MTE3>());
    eventIdMTE2ToV[0]    = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::MTE2_V>());
    eventIdMTE2ToV[1]    = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::MTE2_V>());
    eventIdMTE3ToV[0]    = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::MTE3_V>());
    eventIdMTE3ToV[1]    = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::MTE3_V>());
    eventIdMTE2ToMTE3[0] = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::MTE2_MTE3>());
    eventIdMTE2ToMTE3[1] = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::MTE2_MTE3>());
    eventIdMTE3ToMTE2[0] = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::MTE3_MTE2>());
    eventIdMTE3ToMTE2[1] = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::MTE3_MTE2>());
    eventIdMTE2ToS       = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::MTE2_S>());
    eventIdMTE3ToS       = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::MTE3_S>());
    eventIdSToMTE3       = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::S_MTE3>());
    eventIdSToMTE2       = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::S_MTE2>());
    eventIdMToV          = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::M_V>());
    eventIdVToM          = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::V_M>());
    eventIdMTE1ToM       = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::MTE1_M>());
    eventIdMToMTE1       = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::M_MTE1>());
    eventIdMTE1ToMTE2[0] = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::MTE1_MTE2>());
    eventIdMTE1ToMTE2[1] = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::MTE1_MTE2>());
    eventIdMTE2ToMTE1[0] = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::MTE2_MTE1>());
    eventIdMTE2ToMTE1[1] = static_cast<event_t>(GetTPipePtr()->AllocEventID<HardEvent::MTE2_MTE1>());
}
```

```cpp
// 来源：ops-transformer/moe/moe_token_permute_with_routing_map/op_kernel/moe_permute_prob.h
// 对象清理时释放
void MoePermuteProb::ReleaseEvent()
{
    GetTPipePtr()->ReleaseEventID<HardEvent::S_MTE2>(eventIdICopyin);
    GetTPipePtr()->ReleaseEventID<HardEvent::S_MTE2>(eventIdPCopyin);
    GetTPipePtr()->ReleaseEventID<HardEvent::S_MTE3>(eventIdPCopyOut);
    GetTPipePtr()->ReleaseEventID<HardEvent::MTE2_S>(eventIdGetI);
    GetTPipePtr()->ReleaseEventID<HardEvent::MTE2_S>(eventIdGetP);
    GetTPipePtr()->ReleaseEventID<HardEvent::MTE3_S>(eventIdSetP);
}
```

### 注意事项

- `FetchEventID` 是一次性申请（调用后立即 Set/Wait，不保存返回值），适合局部函数。
- `AllocEventID` 分配的 ID 在整个对象生命周期内有效，必须配合 `ReleaseEventID` 释放，避免 ID 耗尽。
- 双缓冲场景常用 `eventID & 0x1` 或 `eventID + bufferIdx` 来区分乒乓 buffer。
- 事件 ID 类型为 `event_t`，需要从 `GetTPipePtr()` 返回值显式 `static_cast<event_t>`。

---

<!-- @keywords: CrossCoreSetFlag, CrossCoreWaitFlag, SYNC_MODE0, SYNC_MODE2, SYNC_MODE4, AIC, AIV, 跨核同步, flagId -->
## §4 CrossCoreSetFlag / CrossCoreWaitFlag [MR]

用于 AIC（Cube 核）和 AIV（Vector 核）之间的跨核同步。两个模板参数分别是同步模式和流水线类型。

### 函数签名

```cpp
template <uint16_t MODE, uint16_t PIPE>
__aicore__ void CrossCoreSetFlag(uint16_t flagId);

template <uint16_t MODE, uint16_t PIPE>
__aicore__ void CrossCoreWaitFlag(uint16_t flagId);

// 无模板参数版本（等待对端 SetFlag）
__aicore__ void CrossCoreWaitFlag(uint16_t flagId);
```

### SYNC_MODE 类型

| MODE 常量 | 数值/类型 | 含义 | 典型场景 |
|-----------|----------|------|---------|
| `SYNC_MODE0` | 整数值 | AIV 内部同步（纯 AIV 间 flag） | AIV 子核间的数据就绪通知 |
| `SYNC_MODE2` | 整数值 | AIV->AIC 或 AIC->AIV 单向通知 | 标准 AIC/AIV 流水协同 |
| `SYNC_MODE4` | 整数值 | AIC/AIV 双向同步（高性能模式） | MatMul + 后处理紧密协同 |
| `SyncMode::SYNC_MODE4` | 枚举 | 同上，枚举命名空间形式 | dual_level_quant_batch_matmul |
| `AIC_SYNC_AIV_MODE_4` | `constexpr uint16_t = 4` | 等价于 SYNC_MODE4，局部定义 | block_mmad_iterbatch |
| `QBMM_AIC_SYNC_AIV_MODE` | 自定义常量 | 同步模式，局部命名 | quant_batch_matmul |

### PIPE 参数搭配规则

| 场景 | SetFlag 方的 PIPE | WaitFlag 方的 PIPE | 说明 |
|------|-----------------|------------------|------|
| AIV 搬出数据后通知 AIC | `PIPE_MTE3` | `PIPE_FIX` 或 `PIPE_MTE2` | AIV 侧写出 GM，AIC 侧等其完成 |
| AIV 计算结果后通知 AIC | `PIPE_V` | `PIPE_FIX` | AIV 完成向量计算，AIC 开始处理 |
| AIC 完成计算后通知 AIV | `PIPE_FIX` | `PIPE_V` 或 `PIPE_MTE2` | AIC Matmul/Fixpipe 完成，AIV 可读结果 |
| AIV MTE1 加载完通知 AIC | `PIPE_MTE1` | `PIPE_M` | L1 准备就绪，Cube 可以 Matmul |
| AIV 内部 AIV 间同步 | `PIPE_MTE2` 或 `PIPE_MTE3` | - | 纯 AIV 内同步 |

### 完整典型用法

```cpp
// 来源：ops-nn/matmul/dual_level_quant_batch_matmul/op_kernel/arch35/dual_level_quant_batch_matmul_basic_block.h
// AIC 侧等待 AIV 准备就绪，然后启动 Matmul，再通知 AIV 可以读结果
if ASCEND_IS_AIC {
    CrossCoreWaitFlag<SyncMode::SYNC_MODE4, PIPE_FIX>(AIV_TO_AIC_ID);
    CrossCoreWaitFlag<SyncMode::SYNC_MODE4, PIPE_FIX>(AIV_TO_AIC_ID + AIV_SYNC_FLAG_DIST);
    cubeCompute_.LaunchMatmul(...);
    CrossCoreSetFlag<SyncMode::SYNC_MODE4, PIPE_FIX>(AIC_TO_AIV_ID);
    CrossCoreSetFlag<SyncMode::SYNC_MODE4, PIPE_FIX>(AIC_TO_AIV_ID + AIV_SYNC_FLAG_DIST);
}
if ASCEND_IS_AIV {
    CrossCoreWaitFlag<SyncMode::SYNC_MODE4, PIPE_V>(AIC_TO_AIV_ID);
    vecCompute_.AntiQuantCompute(...);
    CrossCoreSetFlag<SyncMode::SYNC_MODE4, PIPE_V>(AIV_TO_AIC_ID);
}
```

```cpp
// 来源：ops-nn/experimental/matmul/weight_quant_batch_matmul_experiment/...msd_controller.h
// MSD 模式下的 AIV/AIC 流水协同
if ASCEND_IS_AIV {
    CrossCoreWaitFlag(SYNC_AIV_ONLY_AMAX_FLAG);          // 无模板参数，等待 AIC 写好 Amax
    // ... 处理 UnfoldA ...
    CrossCoreSetFlag<SYNC_MODE0, PIPE_MTE3>(SYNC_AIV_ONLY_A_UNFOLD_FLAG);  // AIV 内部自同步
    CrossCoreWaitFlag(SYNC_AIV_ONLY_A_UNFOLD_FLAG);
    CrossCoreSetFlag<SYNC_MODE2, PIPE_MTE3>(SYNC_AIV_AIC_FLAG);            // 通知 AIC
    CrossCoreWaitFlag(SYNC_AIC_AIV_FLAG);                                   // 等 AIC 反馈
    // ... MergeY ...
    CrossCoreSetFlag<SYNC_MODE0, PIPE_MTE2>(SYNC_AIV_ONLY_AMAX_FLAG);     // 重置 Amax flag
} else { // AIC
    CrossCoreWaitFlag(SYNC_AIV_AIC_FLAG);                                   // 等 AIV 就绪
    cubeCompute_.LaunchMatmul(...);
    CrossCoreSetFlag<SYNC_MODE0, PIPE_MTE2>(SYNC_AIC_ONLY_AUNFOLD_FLAG);
    CrossCoreWaitFlag(SYNC_AIC_ONLY_AUNFOLD_FLAG);
    CrossCoreSetFlag<SYNC_MODE2, PIPE_FIX>(SYNC_AIC_AIV_FLAG);            // 通知 AIV 结果就绪
}
```

```cpp
// 来源：ops-nn/matmul/common/cmct/prologue/block_prologue_b_antiquant_scmc_nd_kn.h
// AIV 通知 AIC 权重 B 已加载完毕
void WaitAicToAiv() {
    AscendC::CrossCoreWaitFlag<SYNC_MODE4, PIPE_MTE3>(SYNC_AIV_AIC_FLAG);
}
void SetAivToAic() {
    AscendC::CrossCoreSetFlag<SYNC_MODE4, PIPE_MTE3>(SYNC_AIC_AIV_FLAG);
}
```

```cpp
// 来源：ops-nn/matmul/common/cmct/block/block_mmad_b_prologue_mx.h
// 双缓冲/四缓冲场景的跨核同步
CrossCoreSetFlag<SYNC_MODE4, PIPE_MTE1>(SYNC_AIV_AIC_FLAG + FLAG_ID_MAX);
CrossCoreSetFlag<SYNC_MODE4, PIPE_MTE1>(SYNC_AIV_AIC_FLAG);
```

### 关键规则

- `CrossCoreSetFlag` 和 `CrossCoreWaitFlag` 必须成对出现，一方 Set 另一方才能 Wait 返回。
- `flagId` 由双方约定，通常是全局常量（如 `SYNC_AIV_AIC_FLAG = 0`，`SYNC_AIC_AIV_FLAG = 1`）。
- 无模板参数的 `CrossCoreWaitFlag(flagId)` 仅用于等待对端的 Set，不指定本地流水线屏障。
- 不能在同一核内同时 Set 和 Wait 同一个 flagId，会导致死锁。

---

<!-- @keywords: GetSubBlockIdx, GetSubBlockNum, GetBlockIdx, GetBlockNum, 子核, sub-block, arch35 -->
## §5 GetSubBlockIdx / GetSubBlockNum [R*]

用于在 arch35（ascend950）regbase 范式中区分同一 AIC/AIV 组内的子核（sub-block）。

### 说明

在 ascend950 的 arch35 架构中，一个 AI Core 由多个子核组成（如 AIV 可能有 vec0 和 vec1 两个子核）。`GetSubBlockIdx()` 返回当前子核在组内的编号，`GetBlockIdx()` 返回整个 AI Core 在所有核中的编号。

| API | 返回值 | 说明 |
|-----|--------|------|
| `GetSubBlockIdx()` | 0, 1, ... | 当前子核在本组内的编号 |
| `GetSubBlockNum()` | 整数 | 每组内子核总数 |
| `GetBlockIdx()` | 0 ~ N-1 | 当前核（AI Core）在所有核中的编号 |
| `GetBlockNum()` | N | 总 AI Core 数量 |

### 典型用法

```cpp
// 来源：ops-nn/matmul/common/cmct/prologue/block_prologue_b_antiquant_scmc_nd_kn.h
// 用 GetSubBlockIdx() 将 K 维度拆分给两个子核并行处理
uint64_t mte2RealK = AscendC::GetSubBlockIdx() == 0
    ? min(kMte2BaseSize_, l1RealExternalLen_)
    : l1RealExternalLen_ > kMte2BaseSize_ ? l1RealExternalLen_ - kMte2BaseSize_ : 0;
uint64_t kAivOffset = kMte2Offset + AscendC::GetSubBlockIdx() * kMte2BaseSize_;
```

```cpp
// 来源：ops-nn/matmul/common/cmct/prologue/block_prologue_b_antiquant_scmc_nd_nk_nz_kn.h
// 用 GetSubBlockIdx() 将 N 维度拆分给两个子核
uint64_t l1RealN = AscendC::GetSubBlockIdx() == 0 ? vec0Mte2RealN : nL1Size_ - vec0Mte2RealN;
l1SplitVecOffset_ = AscendC::GetSubBlockIdx() * vec0Mte2RealN;
```

```cpp
// 来源：ops-nn/matmul/common/cmct/prologue/block_prologue_b_antiquant_scmc_nd_kn.h
// 同一 AI Core 的两个子核分别处理 L1 的不同偏移区域
uint64_t offset = tensorL1.GetLayout()(AscendC::MakeCoord(
    AscendC::MakeCoord(_, CeilDiv(nOffset, 16UL)),
    AscendC::MakeCoord(_, CeilDiv(kOffset + AscendC::GetSubBlockIdx() * kMte2BaseSize_, 16UL))));
```

### GetSubBlockIdx vs GetBlockIdx 对比

| | `GetBlockIdx()` | `GetSubBlockIdx()` |
|-|----------------|--------------------|
| 粒度 | AI Core 级别 | 子核级别（AI Core 内部） |
| 范围 | `[0, GetBlockNum())` | `[0, GetSubBlockNum())` |
| 使用场景 | Tiling 分配工作到核 | 在核内进一步分工给子核 |
| 典型平台 | ascend910b 和 ascend950 通用 | ascend950 arch35 专用 |

---

<!-- @keywords: DataCacheCleanAndInvalid, CacheLine, DcciDst, CACHELINE_OUT, CACHELINE_ALL, CACHELINE_ATOMIC, L2 Cache, SyncAll, 缓存一致性 -->
## §6 DataCacheCleanAndInvalid [MR]

用于刷新 L2 Cache，确保原子操作或 SetValue 写入的数据对所有核可见。常与 `SyncAll()` 配合使用实现真正的多核一致性。

### 函数签名

```cpp
// 3 参数版本（推荐，含 DcciDst）
template <typename T, CacheLine CACHE_LINE, DcciDst DCCI_DST>
__aicore__ void DataCacheCleanAndInvalid(GlobalTensor<T> tensor);

// 2 参数版本（仅 CacheLine，省略 DcciDst）
template <typename T, CacheLine CACHE_LINE>
__aicore__ void DataCacheCleanAndInvalid(LocalTensor<T> or GlobalTensor<T> tensor);
```

### CacheLine 枚举

| 枚举值 | 含义 | 典型场景 |
|--------|------|---------|
| `CacheLine::SINGLE_CACHE_LINE` | 仅刷新一条 cache line（64 字节）| 单个标量/计数器原子写后 |
| `CacheLine::ENTIRE_DATA_CACHE` | 刷新整个数据 cache | LocalTensor 或大块 GM 区域写入后 |

### DcciDst 枚举

| 枚举值 | 含义 | 典型场景 |
|--------|------|---------|
| `DcciDst::CACHELINE_OUT` | 仅清除本核 cache，数据写回 GM | 原子加/max/min 后让其他核读 |
| `DcciDst::CACHELINE_ALL` | 清除所有核的 cache | 多核写同一地址，强制全局一致 |
| `DcciDst::CACHELINE_ATOMIC` | 原子方式刷新（适用于计数器/偏移量） | SetValue 写计数后通知其他核 |

### 典型用法

```cpp
// 来源：ops-math/experimental/math/reduce_max_v2/op_kernel/reduce_max_v2.h
// 多核规约：原子 max 后等所有核可见全局最大值
AscendC::SetAtomicMax<float>();
AscendC::DataCopy(workGm[0], tmpBuf, 8);
AscendC::SetAtomicNone();
// 刷新 L2，让所有核可以读到最新值
AscendC::DataCacheCleanAndInvalid<float,
    AscendC::CacheLine::SINGLE_CACHE_LINE,
    AscendC::DcciDst::CACHELINE_OUT>(workGm[0]);
AscendC::SyncAll();
float globalMax = workGm.GetValue(0);
```

```cpp
// 来源：ops-math/random/random_uniform_v2/op_kernel/arch35/random_uniform_v2.h
// 更新全局 offset 计数器后通知其他核
if (blockIdx_ == 0) {
    offsetGm_.SetValue(0, offsetValue);
    DataCacheCleanAndInvalid<int64_t, CacheLine::SINGLE_CACHE_LINE,
                             DcciDst::CACHELINE_ATOMIC>(offsetGm_);
}
```

```cpp
// 来源：ops-nn/norm/rms_norm_grad/op_kernel/rms_norm_grad_common.h
// 标量 S 核写入 UB 后，强制刷新整个 cache，再由 MTE3 搬出
DataCacheCleanAndInvalid<T, CacheLine::ENTIRE_DATA_CACHE>(dstTensor);
PipeBarrier<PIPE_ALL>();
SetFlag<HardEvent::S_MTE3>(EVENT_ID0);
WaitFlag<HardEvent::S_MTE3>(EVENT_ID0);
```

```cpp
// 来源：ops-nn/index/scatter_add/op_kernel/arch35/scatter_add_deterministic.h
// 原子加计数器后，清除所有核的 cache 以保证全局一致
AscendC::AtomicAdd((__gm__ uint32_t *)(workspaceMaxValueCount_[maxCountsOffset].GetPhyAddr()), uint32_t(1));
DataCacheCleanAndInvalid<uint32_t, CacheLine::SINGLE_CACHE_LINE,
                         DcciDst::CACHELINE_ALL>(workspaceMaxValueCount_[maxCountsOffset]);
```

```cpp
// 来源：ops-nn/loss/nll_loss/op_kernel/arch35/nll_loss_empty.h
// 2 参数版本（省略 DcciDst），用于 GM 输出的整体刷新
DataCacheCleanAndInvalid<T, CacheLine::ENTIRE_DATA_CACHE>(yGm_);
DataCacheCleanAndInvalid<T, CacheLine::ENTIRE_DATA_CACHE>(totalWeightGm_);
```

### 使用规则

- `SINGLE_CACHE_LINE` + `CACHELINE_OUT`：最常用组合，适用于单点原子写后的刷新。
- `SINGLE_CACHE_LINE` + `CACHELINE_ATOMIC`：适用于需要原子性更新计数器/偏移量的场景。
- `SINGLE_CACHE_LINE` + `CACHELINE_ALL`：适用于多核共享写同一小区域，需全局失效。
- `ENTIRE_DATA_CACHE`：通常省略 DcciDst 参数，用于 LocalTensor 或大块写出。
- 调用后通常跟 `SyncAll()` 确保所有核都完成各自的刷新后再继续。

---

<!-- @keywords: AIC, AIV, 流水线协同, 双缓冲, AllReduce, SyncAll, CrossCoreSetFlag, 跨核协同 -->
## §7 典型跨核协同模式速查

### 模式 1：AIC（Cube）+ AIV（Vector）流水线

```
AIV: DataCopy(UB -> GM) -> CrossCoreSetFlag<SYNC_MODE2, PIPE_MTE3>(FLAG_AIV_TO_AIC)
AIC: CrossCoreWaitFlag<SYNC_MODE2, PIPE_FIX>(FLAG_AIV_TO_AIC) -> Matmul -> CrossCoreSetFlag<SYNC_MODE2, PIPE_FIX>(FLAG_AIC_TO_AIV)
AIV: CrossCoreWaitFlag(FLAG_AIC_TO_AIV) -> 处理结果
```

### 模式 2：双缓冲乒乓同步

```cpp
// bufferIdx 在 0/1 之间切换，实现生产者消费者双缓冲
WaitFlag<HardEvent::MTE3_MTE2>(MTE3_MTE2_EVENT + bufferIdx);
// ... 计算第 bufferIdx 帧 ...
SetFlag<HardEvent::V_MTE3>(V_MTE3_EVENT + bufferIdx);
WaitFlag<HardEvent::V_MTE3>(V_MTE3_EVENT + bufferIdx);
SetFlag<HardEvent::MTE3_MTE2>(MTE3_MTE2_EVENT + bufferIdx);
bufferIdx ^= 1;  // 切换缓冲区
```

### 模式 3：多核 AllReduce（SyncAll + DCCI）

```cpp
// 每核局部计算完毕，原子写 workspace，刷 cache，全局同步
SetAtomicAdd<float>();
DataCopy(workGm, localResult, 8);
SetAtomicNone();
DataCacheCleanAndInvalid<float, CacheLine::SINGLE_CACHE_LINE, DcciDst::CACHELINE_OUT>(workGm[0]);
SyncAll();
// 此后所有核可安全读取 workGm[0]
float result = workGm.GetValue(0);
```
