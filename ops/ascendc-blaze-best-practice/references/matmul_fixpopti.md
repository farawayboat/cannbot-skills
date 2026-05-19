# Matmul FixpOpti 模板（AIC+AIV 混合 Fixpipe→UB→MTE3）

> **适用架构**：DAV_3510（CANN 9.0.0-beta.2）
>
> **实现状态**：本文为设计文档，FixpOpti 工程模板（`matmul_fusion_kernel/`）尚未交付，需按 §5 关键改造表自行从 `matmul_custom/` 演进。
>
> 前置阅读：[`matmul_pattern.md`](matmul_pattern.md) §0 模式总览、§10 三模板体系。

## 1. 适用判据

FixpOpti 的核心红利：**AIC 和 AIV 流水重叠**。AIC 完成 MMA + Fixpipe（L0C→UB）后立即进入下一 tile 的搬运+计算；AIV 在后台通过 MTE3 写回上一 tile 的结果。AIC 计算与 AIV 写回并行，隐藏 MTE3 写回延迟。

| 条件 | 说明 |
|------|------|
| 需要 Pipeline overlap | MTE3 写回成为瓶颈时收益最大 |
| 多 tile 场景 | 单个 tile 无 overlap 余地 |
| epilogue 可定制 | AIV 侧可插入 cast/quant/格式转换 |
| 非纯 Cube kernel | 需从 `__cube__` 切换到 MIX 模式 |

**反向不适用**：单 tile 场景（AIC/AIV 无法 overlap）；纯 AIC 已跑满带宽无需 overlap。

## 2. 与纯AIC 模板的核心差异

| 维度 | 纯AIC | FixpOpti |
|------|-------|----------|
| **Kernel 属性** | `__global__ __aicore__ __cube__` | `__aicore__` (MIX) |
| **AIV 行为** | `if ASCEND_IS_AIV return` | `WaitFlag(AIC→AIV) → epilogue() → SetFlag(AIV→AIC)` |
| **数据路径** | AIC: L0C→Fixpipe→GM | AIC: L0C→Fixpipe→UB；AIV: UB→MTE3→GM |
| **同步** | 仅 MTE/MTE1/M/Fixpipe | + `CrossCoreSetFlag/WaitFlag` AIC↔AIV 双向 |
| **代码结构** | AIC-only `operator()` | `if ASCEND_IS_AIC {...} if ASCEND_IS_AIV {...}` 统一循环 |
| **epilogue** | 无 | 可选：identity（纯写回）/ cast / quant / 格式转换 |

## 3. 架构与数据流

```
AIC 核                                AIV 核
                                      
GM → L1 → L0 → MMAD → L0C             
                         │            
                    Fixpipe L0C→UB     
                         │            
              CrossCoreSetFlag ────────▶ WaitFlag(AIC→AIV)
                         │                │
                         │          Epilogue:
                         │            - Cast (可选)
                         │            - Quant (可选)
                         │            - DataCopyPad UB→GM
                         │                │
              ◀─────── CrossCoreSetFlag ──┘ (AIV→AIC，背压)
                         │
              (AIC 继续下一 tile)
```

### 3.1 与纯AIC 的数据路径对比

```
纯AIC:  L0C → Fixpipe L0C2GM ──▶ GM[C]         (AIC 一条龙)
FixpOpti: L0C → Fixpipe L0C2UB ──▶ UB → MTE3 → GM[C]  (AIC→AIV 分流)
```

关键点：Fixpipe 目标从 GM 改为 UB，使得 AIC 写完 UB 即可释放去做下一 tile，AIV 接管写回。

### 3.2 Fixpipe SPLIT_M：双 AIV 分发机制

Fixpipe 将 L0C 数据搬运到 UB 时，根据输出 dtype 决定分发策略：

| 输出 dtype | 分发模式 | fixpipe 指令数 | 说明 |
|-----------|---------|---------------|------|
| **fp32** | DUAL_DST | 1 条指令 | 硬件自动将同一份数据同时广播给 AIV0 和 AIV1 |
| **非 fp32**（fp16/bf16/fp8 等）| **SPLIT_M** | **2 条指令** | 按 M 维度对半切分，分两条指令分别发给 AIV0 和 AIV1 |

**SPLIT_M 数据布局**：

```
curM = 128, curN = 256
halfM = CeilDiv(curM, 2) = 64

UB 布局:
┌────────────────────────────┐
│ rows 0..63    (AIV0 负责)    │ ← offset = 0
│ rows 64..127  (AIV1 负责)    │ ← offset = halfM * curN * sizeof(CType)
└────────────────────────────┘

Fixpipe 指令 1: L0C rows[0..63]  → UB offset 0        → SetFlag(AIC→AIV, flag + countId)
Fixpipe 指令 2: L0C rows[64..127] → UB offset halfM*N  → SetFlag(AIC→AIV, flag + countId + FLAG_ID_MAX)
```

**为什么非 fp32 不能 DUAL_DST**：DUAL_DST 要求单条 fixpipe 指令的目标数据量不超过 UB 容量约束。fp32 输出时数据量小（4B/元素），DUAL_DST 可行；fp16/bf16 等输出时 fixpipe 搬运的数据 layout 不同（涉及 NZ→ND/DN 分形转换），DUAL_DST 硬件不支持，必须用 SPLIT_M 拆成两条指令分别路由到 AIV0 和 AIV1。

**Kernel 侧配套**：
- `halfM = CeilDiv(curM, 2)` 必须在 tiling 中计算并传入
- AIV0 和 AIV1 的 `gmOffset` 不同：AIV0 写 `mPos * N + nPos`，AIV1 写 `(mPos + halfM) * N + nPos`
- Epilogue 的 `Init` 需按 `(halfM, curN)` 规划 UB buffer，不是 `(curM, curN)`
- CV flag 必须双份：`AIC_SYNC_AIV_FLAG + countId` 给 AIV0，`+ countId + FLAG_ID_MAX` 给 AIV1

### 3.3 CV 同步协议

```
Tile 循环:
  count = 0
  for each tile:
    AIC:
      WaitFlag(AIV→AIC, count-1)  // 等上一轮 AIV 写完（背压）
      MMA + Fixpipe L0C→UB
      SetFlag(AIC→AIV, count)     // 通知 AIV 数据就绪
    
    AIV:
      WaitFlag(AIC→AIV, count)    // 等 AIC Fixpipe 完成
      epilogue(tile)              // UB→GM 写回
      SetFlag(AIV→AIC, count)     // 通知 AIC 可以覆写 UB
    
    count++
  
  AIC drain:
    WaitFlag(AIV→AIC, last_count) // 等最后一轮 AIV 完成
```

**flag id 取值**：`countId = (count / COUNT_ID_MAX) % COUNT_FLAG`，AIV0 用 `flag + countId`，AIV1（SPLIT_M）用 `flag + countId + FLAG_ID_MAX`。

## 4. Kernel 层模板结构

FixpOpti 使用 `MatmulKernelFused<ProblemShape, BlockMmad, BlockScheduler, Epilogue>` 模板（参考 `matmul_kernel_fused.h`）：

```cpp
template <class ProblemShape, class BlockMmad, class BlockScheduler, class Epilogue>
class MatmulKernelFused {
    // AIC 和 AIV 共享同一个 operator() 循环
    // 通过 ASCEND_IS_AIC / ASCEND_IS_AIV 在循环体内分发
    // CV 同步由 Kernel 层统一管理（不在 BlockMmad/Epilogue 内部）
    // BlockMmad: 仅负责计算 + FixPipe (L0C→UB)
    // Epilogue:  仅负责融合计算 + 写出 GM
};
```

### 4.1 Epilogue 三接口合约

任何自定义 Epilogue 类必须满足：

| 接口 | 签名 | 职责 |
|------|------|------|
| 1 | `using Params = ...` | 成员类型，TilingData → epilogue 参数 |
| 2 | `void Init(const Params&, baseM, baseN, problemShape4)` | 初始化 UB 布局、计算偏移 |
| 3 | `void operator()(BlockShape, gmOffset, aivAicFlagId)` | 逐 tile 处理 + 写出 + SetFlag |

### 4.2 最简单的 Epilogue：IdentityEpilogue

```cpp
struct IdentityEpilogue {
    struct Params {};  // 无额外参数
    
    __aicore__ void Init(const Params&, uint32_t baseM, uint32_t baseN,
                         const Shape<int64_t, int64_t, int64_t, int64_t>& shape) {
        // 计算 UB 偏移、MTE3 配置
    }
    
    __aicore__ void operator()(const Shape<int64_t, int64_t, int64_t, int64_t>& singleShape,
                               int64_t gmOffset, int16_t aivAicFlagId) {
        // DataCopyPad UB→GM
        // SetFlag(AIV→AIC)
    }
};
```

## 5. 从纯AIC 升级到 FixpOpti 的关键改造

| 改造项 | 纯AIC | FixpOpti |
|--------|-------|----------|
| Kernel 模板 | `MatmulKernel`（AIC-only） | `MatmulKernelFused`（AIC+AIV 统一循环） |
| Kernel 属性 | `__aicore__ __cube__` | `__aicore__`（去掉 `__cube__`） |
| AIV 分支 | `if ASCEND_IS_AIV return` | `if ASCEND_IS_AIV { epilogue(); }` |
| BlockMmad | 计算 + Fixpipe GM→L1→L0→MMAD→L0C→Fixpipe→GM | 计算 + Fixpipe L0C→UB（去掉 Fixpipe→GM） |
| CV 同步 | 无 | count 管理 + CrossCoreSetFlag/WaitFlag 配对 |
| Epilogue | 无 | 实现三接口合约 |
| 背压 | 无 | AIC 等 AIV 完成再覆写 UB |
| Tiling | 无 AIC/AIV 分工 | 可能需要 `halfM = CeilDiv(curM, 2)` 分配双 AIV |

## 6. 常见陷阱

| # | 现象 | 根因 | 修复 |
|---|------|------|------|
| P1 | AIC hang | AIC 忘了 drain 末轮 WaitFlag(AIV→AIC) | 循环结束后补 WaitFlag |
| P2 | AIV hang | AIC 空闲核未发 flag | 空闲核 return 前补发 CrossCoreSetFlag |
| P3 | 写回数据错乱 | AIC 和 AIV 使用同一 UB 区且未同步 | count 错开：AIC tile N 写 UB_A，AIV tile N-1 读 UB_B |
| P4 | 精度偏差 | Fixpipe→UB 的 `unitFlag` 未设 `FINAL_ACCUMULATION` | 末次 MMA 必须 `FINAL_ACCUMULATION` |
| P5 | 仅一半 rows 有正确值 | 非 fp32 输出误用 DUAL_DST | 非 fp32 输出必须 SPLIT_M：2 条 fixpipe 指令分别发给 AIV0 和 AIV1 |
| P6 | AIV1 读到乱数据 | SPLIT_M 时 AIV1 的 UB offset 未加 `halfM*N` 偏移 | `halfM = CeilDiv(curM, 2)`；AIV1 offset = `halfM * curN * sizeof(CType)` |

## 7. 与 StreamK 的区分

| 维度 | StreamK | FixpOpti |
|------|---------|----------|
| **混合目的** | 填满空闲核（K 切分） | AIC/AIV 流水重叠 |
| **AIV 工作** | 跨段累加归约 + cast | epilogue + MTE3 写回 |
| **Workspace** | 必需（HBM） | 不需要（UB 中转） |
| **适用瓶颈** | 核利用率低 | MTE3 写回延迟 |
| **Kernel 属性** | `__aicore__` MIX | `__aicore__` MIX |

## 8. 参考

- Kernel 模板：`matmul_fusion_kernel/include/kernel/matmul_kernel_fused.h`
- Epilogue 示例：`matmul_fusion_kernel/include/epilogue/`（identity_epilogue / div_epilogue）
- 返回入口：[`matmul_pattern.md`](matmul_pattern.md) §10
