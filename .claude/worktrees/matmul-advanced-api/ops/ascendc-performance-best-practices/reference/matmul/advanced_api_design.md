# Matmul 高阶 API 综合优化设计

## 1. 优化目标

Matmul 是 Ascend 算子中最核心的计算模式。手写 L0/L1 缓冲管理、Mmad/Fixpipe 流水线代码量巨大（约 160 行），且难以充分利用框架自动优化能力（L1 多缓冲预取、K 维重排、模板调度等）。本优化通过 Matmul 高阶 API（MatmulImpl / Iterate 异步 / IBShare / 片上缓存 / 内部数据通路调优 / 手动 Mmad 时序控制）将代码量减少 70-80%，同时获得框架级或手动的流水线优化收益。

| 指标 | naive（手写） | optimized（高阶 API + 调优） | 收益 |
|------|--------------|---------------------------|------|
| 代码量 | ~160 行手写流水线 | ~10 行 API 调用 | 减少 70-80% |
| L1 缓冲管理 | 静态配置，无动态优化 | 自动多缓冲预取 + K 维重排 | 带宽提升 20-30% |
| 核间同步 | 每次 Iterate 触发 AIV→AIC 消息 | 异步接口仅首次发消息 | 同步开销大幅降低 |
| 共享数据搬运 | 每个 AIV 独立从 GM 搬运 | IBShare 共享 L1 缓存 | MTE2 次数减半 |
| 片上缓存 | 从 GM 读取 | TSCM / L1 Carry 预加载 | 消除 GM→L1 搬运延迟 |
| MMAD-FIXPIPE 重叠 | 串行等待 | UnitFlag 细粒度同步 / 手动 unitFlag 融合 | 流水重叠度提升 |

> 适用算子族：`matmul`、`grouped_matmul`、`ffn`、`quant_matmul`、`flash_attention` 等所有包含 Cube 矩阵乘的算子。

## 2. 架构概览

### 2.1 高阶 API 分层架构

```
Host 侧 Tiling
  │
  ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  Matmul 高阶 API 层 (MatmulImpl / Matmul<...>)                              │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────────┐  │
│  │ 模板调度    │  │ 异步接口    │  │ IBShare     │  │ 片上缓存路径    │  │
│  │ (MDL/NBuf33│  │ Iterate<false│  │ L1 共享    │  │ (TSCM/L1Carry) │  │
│  │ /Preload)  │  │ SetWorkspace │  │             │  │                 │  │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └────────┬────────┘  │
│         │                │                │                   │           │
│         └────────────────┴────────────────┴───────────────────┘           │
│                                    │                                       │
│  ┌─────────────────────────────────▼───────────────────────────────────┐  │
│  │  内部数据通路层 (GM→L1→L0→Cube→L0C→GM)                              │  │
│  │  - L1 多缓冲预取 (depthA1/depthB1)                                   │  │
│  │  - K 维重排加载 (enableKdimReorderLoad)                              │  │
│  │  - UnitFlag 细粒度 MMAD-FIXPIPE 同步                                 │  │
│  │  - 基本块放大提升计算访存比                                           │  │
│  └─────────────────────────────────────────────────────────────────────┘  │
│                                    │                                       │
│  ┌─────────────────────────────────▼───────────────────────────────────┐  │
│  │  手动 Mmad 层（可选，绕过 Matmul 库）                                │  │
│  │  - L0 双缓冲 + HardEvent 同步                                        │  │
│  │  - 多级 K 切分 (kL1/kL0) + 7-buffer L1                               │  │
│  │  - unitFlag 驱动的 Mmad-Fixpipe 融合                                 │  │
│  │  - 条件性 PipeBarrier（按矩阵规模）                                    │  │
│  └─────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
  │
  ▼
AIC (Cube) + AIV (Vector) 混合执行
```

### 2.2 数据流与同步模型

| 路径 | 数据流 | 同步机制 |
|------|--------|---------|
| GM → L1 | MTE2 大块搬运 | MTE2_V HardEvent |
| L1 → L0A/L0B | MTE1 LoadData | MTE1_M HardEvent |
| L0A × L0B → L0C | MMAD (Cube) | unitFlag / PipeBarrier |
| L0C → GM | Fixpipe + MTE3 | V_MTE3 HardEvent |
| AIV → AIC | 消息通知 | Iterate<true> 每次发 / Iterate<false> 仅首次 |

### 2.3 核心数学

Matmul 核心计算不变：$C = A \times B + bias$

高阶 API 不改变数学逻辑，只改变执行路径和调度方式。量化场景下：

$$C = dequant(A_{quant} \times B_{quant}) \times scale + bias$$

硬件反量化通过 `SetQuantVector` 将 scale 注入 Cube 流水线，零 Vector 开销。

## 3. 关键参数配置

```cpp
// Host 侧 MatmulConfig 配置示例
struct MatmulConfig {
    // 模板选择
    ScheduleType schedule;      // NORM / MDL / N_BUFFER_33 / PRELOAD

    // L1 缓冲深度
    uint32_t depthA1;           // A 矩阵 L1 缓冲深度（如 8）
    uint32_t depthB1;           // B 矩阵 L1 缓冲深度（如 8）

    // K 维加载策略
    uint32_t stepKa;            // K 维 A 方向分步加载
    uint32_t stepKb;            // K 维 B 方向分步加载
    bool enableKdimReorderLoad; // 多核 K 轴错峰访问

    // 同步粒度
    bool enUnitFlag;            // MMAD-FIXPIPE 细粒度同步

    // IBShare
    bool ibShareA;              // A 矩阵 L1 共享
    bool ibShareB;              // B 矩阵 L1 共享
};

// Kernel 侧 API 调用模式
matmul::MatmulImpl<aT, bT, cT, BiasT, CFG_MDL> mm;
REGIST_MATMUL_OBJ(&tPipe, GetSysWorkSpacePtr(), mm, &mmTilingData_);
mm.SetOrgShape(m, n, k);
mm.SetSingleShape(curSingleM, curSingleN, k);
mm.SetTensorA(xGm[xOffset]);
mm.SetTensorB(weightGm[wOffset]);
mm.IterateAll<true>(yGm[yOffset], false);
```

### 3.1 模板选择对照表

| 模板 | 适用场景 | 核心机制 | 约束 |
|------|---------|---------|------|
| NORM | 通用场景 | 标准调度 | 无特殊约束 |
| MDL | MTE2 Bound 大 K | 大包搬运减少 MTE2 次数 | 头开销大，需 shape 足够 |
| N_BUFFER_33 | 纯 Cube，需平衡带宽 | 3x3 错开搬运 | 依赖 MDL，仅纯 Cube |
| PRELOAD | MTE2 间隙可预取 | 间隙中预取下一轮 | 需 K 全载 + DoubleBuffer |

### 3.2 基本块配置原则

| 参数 | 保守值 | 优化值 | 说明 |
|------|--------|--------|------|
| baseM | 64 | 128 / 256 | 更大 block 提升计算访存比 |
| baseN | 64 | 128 / 256 | 需对齐 Cube 粒度（16 或 32） |
| baseK | 自动推导 | 自动推导 | 由 tiling 根据 L1 容量计算 |

```cpp
// 反例：小基本块，计算访存比低
int32_t baseM = 64;
int32_t baseN = 64;
tilingApi.SetFixSplit(baseM, baseN, -1);

// 正例：更大的基本块
int32_t baseM = 128;
int32_t baseN = 256;
tilingApi.SetFixSplit(baseM, baseN, -1);
```

## 4. 核心计算循环

### 4.1 naive 版本（手写流水线，优化前）

```cpp
// ~160 行手写代码，静态 L1_PREFETCH=3
for (uint32_t mIdx = 0; mIdx < mLoops; mIdx++) {
    for (uint32_t nIdx = 0; nIdx < nLoops; nIdx++) {
        // 1. MTE2: GM → L1
        LoadNdGmToNzL1(l1BufA, aGm, mIdx, loadParams);
        LoadNdGmToNzL1(l1BufB, bGm, nIdx, loadParams);

        // 2. MTE1: L1 → L0A/L0B
        LoadNzL1ToZzL0A(l0aBuf, l1BufA, loadParams);
        LoadNzL1ToZzL0B(l0bBuf, l1BufB, loadParams);

        // 3. Cube: MMAD
        Mmad(l0cBuf, l0aBuf, l0bBuf, mmadParams);

        // 4. MTE3: L0C → GM
        FixpipeNzL0cToNdGm(cGm, l0cBuf, fixpipeParams);
    }
}
// 无动态优化，无 K 维重排，无模板切换
```

### 4.2 optimized 版本 A：MatmulImpl 高阶 API

```cpp
// ~10 行 API 调用，框架自动管理 L1/L0 缓冲
matmul::MatmulImpl<aT, bT, cT, BiasT, CFG_MDL> mm;
REGIST_MATMUL_OBJ(&tPipe, GetSysWorkSpacePtr(), mm, &mmTilingData_);
mm.SetOrgShape(m, n, k);
mm.SetSingleShape(curSingleM, curSingleN, k);
mm.SetTensorA(xGm[xOffset]);
mm.SetTensorB(weightGm[wOffset]);
mm.IterateAll<true>(yGm[yOffset], false);

// 大 K 场景深度优化配置
// depthA1=8, depthB1=8: L1 八缓冲预取
// stepKa=4, stepKb=4: K 维分步加载
// enableKdimReorderLoad=true: DDR 访问优化
```

### 4.3 optimized 版本 B：Iterate 异步接口

```cpp
// 同步方式（反例）：每次 Iterate 都发送消息
matmulObj.Iterate<true>(cGlobal);  // 每次触发 AIV→AIC 消息

// 异步方式（正例）：仅第一次发送消息
matmulObj.SetWorkspace(workspace);
matmulObj.Iterate<false>(cGlobal);  // 仅首次发送消息
```

### 4.4 optimized 版本 C：IBShare L1 共享

```cpp
// 设置 B 矩阵的 IBSHARE 参数为 true
using B_TYPE = AscendC::MatmulType<AscendC::TPosition::GM, CubeFormat::ND,
    BType, false, LayoutMode::NONE, true>;  // 最后一个参数 true 使能 IBShare

AscendC::Matmul<A_TYPE, B_TYPE, C_TYPE, BIAS_TYPE, CFG_IBSHARE_NORM> matmulObj;
// Benefit: MTE2 搬运次数减半，aic_mte2_time 提升 15.46%
```

### 4.5 optimized 版本 D：片上缓存加速

```cpp
// Variant A: TSCM 矩阵缓存（训练 FAE）
struct FaTscmArray {
    TBuf<TPosition::TSCM> tscmBuf[TSCM_BUF_NUM];
    void InitTscmBuffer(TPipe* pipe) {
        pipe->InitBuffer(tscmBuf[Q_VEC1_INDEX], tscmSize);
        pipe->InitBuffer(tscmBuf[K_V_INDEX], tscmSize);
    }
};
if (mmPolicyType == MmPolicyType::UNSPLITK) {
    mm1.SetAType(TPosition::TSCM, CubeFormat::NZ);
    mm1.SetBType(TPosition::TSCM, CubeFormat::NZ);
    mm1LoadData(tscmBuf[Q_VEC1_INDEX], qGm);
}

// Variant B: L1 Carry Matmul（推理 Decode）
constexpr int L1_Q_SIZE = 8 * 1024;
constexpr int L1_K_SIZE = 500 * 1024;
Nd2Nz(l1QBuf, qGm, nd2nzParams);
Nd2Nz(l1KBuf, kGm, nd2nzParams);
mmL1Carry.SetAType(TPosition::TSCM, CubeFormat::NZ);
mmL1Carry.SetBType(TPosition::TSCM, CubeFormat::NZ);
mmL1Carry.IterateAll(l1QBuf, l1KBuf, outGm);
```

### 4.6 optimized 版本 E：内部数据通路调优

```cpp
// UnitFlag 细粒度 MMAD-FIXPIPE 同步
__aicore__ inline constexpr MatmulConfig GetCustomMDLCFG() {
    auto mmCfg = CFG_MDL;
    mmCfg.enUnitFlag = true;
    return mmCfg;
}
constexpr static MatmulConfig CUSTOM_CFG_MDL = GetCustomMDLCFG();
AscendC::Matmul<A_TYPE, B_TYPE, C_TYPE, BIAS_TYPE, CUSTOM_CFG_MDL> matmulObj;

// K 轴错峰访问
constexpr MatmulConfig GetMDLKDimReorderConfig() {
    auto CFG = CFG_MDL;
    CFG.enableKdimReorderLoad = true;
    return CFG;
}
```

### 4.7 optimized 版本 F：手动 Mmad 流水线时序控制

```cpp
// L0 双缓冲 + HardEvent 手动流水
TBuf<TPosition::A1> l0aBuf;  // 32K * 2
TBuf<TPosition::B1> l0bBuf;  // 32K * 2
TBuf<TPosition::C1> l0cBuf;  // 64K * 2

for (int k = 0; k < kLoops; k++) {
    int pp = k % 2;
    WaitFlag(HardEvent::M_MTE1, L0AB_EVENT + pp);
    LoadData(l0a[pp], l1Key[kvIdx], load3DParams);
    LoadData(l0b[pp], l1Query[qpIdx], load2DParams);
    SetFlag(HardEvent::MTE1_M, L0AB_EVENT + pp);
    WaitFlag(HardEvent::MTE1_M, L0AB_EVENT + pp);

    MmadParams mmadParams;
    mmadParams.unitFlag = (k == kLoops - 1) ? 0b11 : 0b10;
    Mmad(l0c[pp], l0a[pp], l0b[pp], mmadParams);
    SetFlag(HardEvent::M_MTE1, L0AB_EVENT + pp);
}
```

## 5. 从 naive 到高阶 API 的关键修改点

| 修改项 | naive（手写） | optimized（高阶 API + 调优） |
|--------|--------------|---------------------------|
| 代码量 | ~160 行手写流水线 | ~10 行 API 调用 |
| L1 缓冲管理 | 静态配置，手动分配 | 框架自动多缓冲预取 |
| K 维加载 | 顺序加载 | K 维重排，多核错峰 |
| 核间同步 | 每次 Iterate 发消息 | 异步接口仅首次发消息 |
| 共享数据 | 每个 AIV 独立搬运 | IBShare 共享 L1 缓存 |
| 片上缓存 | 从 GM 读取 | TSCM / L1 Carry 预加载 |
| MMAD-FIXPIPE | 串行等待 | UnitFlag 细粒度同步 |
| 手动时序 | 无 | L0 双缓冲 + HardEvent + unitFlag |
| 寄存器压力 | 无优化 | 寄存器复用 + 指令双发射 |

## 6. 注意事项 / 约束

1. **模板互斥性**。MDL、NBuffer33、Preload 等模板有前置条件和互斥关系，错误组合可能无收益甚至退化。NBuffer33 依赖 MDL 且仅适合纯 Cube 场景。

2. **IBShare 约束**。仅适用于 MIX 场景；A 和 B 同时使能 IBShare 时只支持 IterateAll 输出到 GM；共享矩阵必须在 L1 上全载。

3. **异步接口 Workspace**。Iterate<false> 需要额外分配 Workspace 空间（singleCoreM * singleCoreN * sizeof(float)）。

4. **TSCM / L1 Carry 容量限制**。TSCM 和 L1 容量有限，大 headDim 场景可能放不下。需额外 Nd2Nz 预处理步骤。

5. **UnitFlag 适用范围**。Matmul 库内部的 `enUnitFlag` 仅支持 Norm/IBShare/MDL 模板；手动 Mmad 的 `unitFlag` 需自行管理条件判断。

6. **基本块放大限制**。更大基本块需要更高片上资源预算，仅在 shape 足够大时收益稳定。小 shape 容易被头开销抵消。

7. **手动 Mmad 复杂度**。绕过 Matmul 库后需手动管理 L0 buffer 生命周期、HardEvent、unitFlag 和同步点，代码复杂度和维护成本极高。

8. **条件性 PipeBarrier 阈值**。基于矩阵规模的条件性 `PipeBarrier<PIPE_M>()` 阈值是经验值，迁移到不同硬件或 CANN 版本需 profiling 复核。

9. **寄存器压力与双发射平衡**。循环展开暴露双发射机会会增加 RegTensor 使用量，需确保 RegTensor ≤ 32。建议先确保寄存器不超限，再尝试 2x 展开。

10. **量化模式限制**。硬件反量化 `SetQuantVector` 仅支持特定量化模式（A8W8/A8W4）。

11. **K 维错峰访问限制**。`enableKdimReorderLoad` 仅支持 MDL 模板且要求 K 轴非全载。

## 7. 选型决策与自检清单

### 7.1 选型决策

```
if (算子包含 Cube Matmul):
    → 优先使用 MatmulImpl 高阶 API 替代手写流水线
    
    if (MIX 场景 && 多次 Iterate 调用):
        → 使用 Iterate<false> + SetWorkspace
    
    if (MIX 场景 && 多个 AIV 共享 A/B 矩阵):
        → 使能 IBShare（矩阵需在 L1 全载）
    
    if (MTE2 Bound && 大 K 场景):
        → 选择 MDL 模板 + 放大 base block
        → 考虑 enableKdimReorderLoad（多核 K 冲突）
    
    if (BMM1/BMM2 输入可放入 TSCM/L1):
        → 使用 TSCM 路径（训练）或 L1 Carry（推理 decode）
    
    if (需要精确控制 L0 时序 || 同一 kernel 多形状 Matmul):
        → 回退到手动 Mmad + L0 双缓冲 + HardEvent
        → 使用 unitFlag 控制 Mmad-Fixpipe 融合
    
    if (MMAD-FIXPIPE 串行 && 使用 Matmul 库):
        → 使能 enUnitFlag（Norm/IBShare/MDL 模板）
else:
    → 纯 Vector 算子，无需 Matmul API
```

### 7.2 自检清单

- [ ] MatmulImpl 替代手写流水线，代码量减少 70%+
- [ ] MDL 模板下 depthA1/depthB1 根据 K 大小配置（如 K≥1024 配 8）
- [ ] 异步接口已分配 Workspace（singleCoreM * singleCoreN * sizeof(float)）
- [ ] IBShare 矩阵在 L1 上可全载（singleCoreN=baseN*stepN, singleCoreK=baseK*stepKb）
- [ ] TSCM/L1 Carry 预加载后调用 Nd2Nz 转换格式
- [ ] UnitFlag / unitFlag 配置与模板类型匹配
- [ ] 手动 Mmad 场景：L0 双缓冲索引正确（k % 2）
- [ ] 手动 Mmad 场景：unitFlag 条件与 K 轴切分层级严格匹配
- [ ] 条件性 PipeBarrier 阈值经 profiling 验证
- [ ] 寄存器使用 RegTensor ≤ 32，MaskReg ≤ 8
- [ ] 精度校验通过：与 naive 实现对比，误差 < 1e-5（FP32）或 < 1e-3（FP16）
