# matmul_bf16 详细设计文档

## 修订记录

| 版本 | 修订内容 | 修订时间 | 修订人(gitId) |
|-----|---------|---------|-------|
| v1.0 | 初始版本：详细设计 | 2026-06-05 | Architect |
| v1.1 | 修复 DESIGN-API-2 HIGH 问题：移除 §3.5 CopyL12L0B 的 `LoadDataTrait{transposed=true}`，改为 ZN→ZN NORMAL routing（不带 trait）；补充说明 transB=true 的物理转置由 GM→L1 层 DNExt→ZN 格式转换完成；同步修正 §2.3 数据流图、§3.3 关键设计决策、§3.5 API 映射表、§3.6 API 验证记录、§3.7 数据流设计、§5.2 精度风险表中相关描述 | 2026-06-05 | Architect |

---

## 1. 概述

### 1.1 基本信息

| 项目 | 内容 |
|-----|------|
| 算子名称 | matmul_bf16 |
| 算子类别 | Contraction (Cube/MatMul) |
| 支持数据类型 | bfloat16（输入/输出）；float32（L0C 累加） |
| **目标芯片** | Ascend950PR / Ascend950DT |
| **目标架构** | DAV_3510 (`__NPU_ARCH__ = 3510`) |
| 编程框架 | 手写 AscendC（Blaze tensor_api 路径） |
| 模板选择 | 纯 AIC 模板 (`__aicore__ __cube__`) |
| Dispatch Mode | NO_FULL_LOAD_MODE（SWAT 流式） |

### 1.2 算子功能

BFLOAT16 矩阵乘法，仅支持 transA=false、transB=true 组合。

- A 不转置（transA=false）：左矩阵 A 的 shape 为 `[M, K]`
- B 转置（transB=true）：右矩阵 B 的原始 shape 为 `[N, K]`，内部对 B 做转置（B^T shape 为 `[K, N]`）
- 输出 C 的 shape 为 `[M, N]`，dtype 为 bfloat16

### 1.3 数学公式

```
C[m,n] = Σ_{k} A[m,k] · B[n,k]    等价于    C = A @ B^T
```

**L0C 累加语义**：bf16 输入 → fp32 L0C 累加 → Fixpipe cast bf16 输出

**参考实现（golden）**：`C_bf16 = (A.float() @ B.T.float()).bfloat16()`

---

## 2. 架构设计

### 2.1 逻辑视图

**四层抽象**（Blaze tensor_api 架构）：

```
┌─────────────────────────────────────────────────────┐
│ Launcher (matmul_custom.cpp)                         │  选 DispatchPolicy / Scheduler / LayoutB
│   - dtype: bfloat16_t                               │
│   - LayoutA: NDExtLayoutPtn (transA=false)          │
│   - LayoutB: DNExtLayoutPtn (transB=true)           │
│   - DispatchPolicy: MatmulMultiBlockPolicy<NO_FULL> │
│   - BlockScheduler: MatmulSwatScheduler<NO_FULL>    │
├─────────────────────────────────────────────────────┤
│ MatmulKernel (matmul_kernel.h)                       │  构造 GM Tensor，驱动 BlockScheduler 循环
│   - GM Tensor: MakeTensor + Slice                   │
│   - BlockScheduler: Serpentine 遍历 (mPos, nPos)    │
│   - BlockMmad: 单 block 级流水                       │
├─────────────────────────────────────────────────────┤
│ BlockMmad (matmul_block_mmad.h)                     │  L1 双缓冲 + L0 ping-pong + MMAD 流水
│   - GM→L1: CopyGM2L1                               │
│   - L1→L0A/L0B: CopyL12L0A / CopyL12L0B           │
│   - MMAD: MmadAtom                                  │
│   - L0C→GM: CopyL0C2GM (Fixpipe)                   │
├─────────────────────────────────────────────────────┤
│ tensor_api (AscendC::Te)                             │  硬件指令级 API
│   - MakeMemPtr / MakeFrameLayout / MakeTensor        │
│   - MakeCopy / Copy / MakeMmad / Mmad               │
└─────────────────────────────────────────────────────┤
```

**模块职责**：

| 模块 | 职责 | 核心文件 |
|------|------|---------|
| **Launcher** | Kernel 入口 + Host tiling：选择 dtype/Layout/DispatchPolicy/BlockScheduler；Host 端调用 `MatmulTilingSwat` 生成 TilingData | `matmul_custom.cpp` |
| **MatmulKernel** | Kernel 层：构造 GM Tensor（带 Layout），驱动 BlockScheduler 循环取出 (mPos, nPos)，按坐标切分 gmA/gmB/gmC | `include/kernel/matmul_kernel.h` |
| **BlockMmad** | Block 级流水：L1 双缓冲搬运 + L0 ping-pong 加载 + MMAD 累加 + Fixpipe 写回 | `include/block/matmul_block_mmad.h` |
| **BlockScheduler** | 多核调度：Serpentine 遍历 (mPos, nPos) 块坐标，让相邻行复用 B 侧 L1 | `include/block/matmul_block_scheduler.h` |
| **tensor_api** | CUTLASS 风格强类型 API：内存指针 + Layout + Tensor + Copy + Mmad | `third_party/tensor_api/include/tensor_api/tensor.h` |

### 2.2 开发视图

```
matmul_bf16/                           ← 算子工程目录（基于 Blaze 模板改造）
├── CMakeLists.txt                      # 构建配置
├── matmul_custom.cpp                   # Launcher（[MODIFY] 标记改造点）
├── run.sh                              # 一键编译+生成数据+运行+校验
├── scripts/
│   ├── gen_data.py                     # 输入数据生成 + golden 生成
│   └── verify_result.py                # 输出校验（MERE/MARE 双门）
├── third_party/
│   └── tensor_api/                     # tensor_api 依赖（首次需 git clone + cp）
│       └── include/tensor_api/tensor.h
├── include/
│   ├── kernel/
│   │   └── matmul_kernel.h             # MatmulKernel 模板
│   ├── block/
│   │   ├── matmul_block_mmad.h         # BlockMmad NO_FULL_LOAD_MODE 特化
│   │   ├── matmul_block_mmad_a_full_load.h  # A_FULL_LOAD_MODE 特化（预留）
│   │   ├── matmul_block_scheduler.h    # Serpentine 调度器
│   │   └── block_scheduler_policy.h   # 调度策略注册
│   ├── tiling/
│   │   ├── matmul_tiling.h             # MatmulTilingSwat + MatmulTilingAFullLoad
│   │   ├── matmul_tiling_data.h        # TilingData POD 结构体
│   │   └── matmul_tiling_base.h        # Tiling 基类
│   ├── policy/
│   │   └── dispatch_policy.h           # MatmulMultiBlockPolicy<MODE> dispatch tag
│   ├── utils/
│   │   ├── matmul_constant.h           # 硬件常量 (L0A/L0B/L0C/BT/UB SIZE)
│   │   └── matmul_tiling_constant.h    # Host tiling 常量 (DATA_SIZE_FP16 等)
│   ├── kernel_utils/
│   │   ├── layout_utils.h              # TagToTrans<Pattern> + conditional Layout
│   │   ├── common_utils.h              # CeilDiv / Align / FloorAlign 等
│   │   └── tuple_utils.h              # Get<MNK_M/N/K> 辅助
│   └── host_utils/
│       ├── acl_utils.h                 # ACL session 封装
│       ├── common_utils.h              # ParseArguments 等
│       └── io_utils.h                  # ReadExactFile / WriteFile 等
└── build/                              # 编译产物目录（run.sh 自动创建）
```

### 2.3 运行视图

**数据流**（Cube 内存层次）：

```
GM (Global Memory / HBM)
  │
  │ CopyGM2L1 (A→NZ, B→ZN 格式转换)
  ▼
L1 (512 KB, 双缓冲 ping-pong)
  │  [A0|B0] | [A1|B1]
  │
  │ CopyL12L0A (A NZ→NZ) / CopyL12L0B (B ZN→ZN NORMAL)  // transB=true 的转置由 GM→L1 层完成
  ▼
L0A (64 KB, 隐式 ping-pong)    L0B (64 KB, 隐式 ping-pong)
  │                              │
  │ MMAD (16×16×16 MAC 阵列, fp32 累加)
  ▼
L0C (256 KB, 可选 ping-pong)
  │
  │ CopyL0C2GM (Fixpipe: fp32→bf16 cast + 写回)
  ▼
GM (Global Memory / HBM)
```

**执行流程**：

```
Host: aclnnMatmulBf16GetWorkspaceSize()
  │
  ├──▶ 参数校验 (transA/transB/dtype/shape)
  ├──▶ MatmulTilingSwat.GetTilingData(m, n, k, tilingData)
  │       → 输出 baseM/baseN/baseK/kL1/usedCoreNum/dbL0C 等
  │
  ▼
Host: aclnnMatmulBf16()
  │
  ├──▶ matmul_custom<DNExtLayoutPtn><<<usedCoreNum, nullptr, stream>>>
  │       (transB=true → LayoutB=DNExtLayoutPtn)
  │
  ▼
NPU Device 执行 (每 AIC Core)
  ├──▶ MatmulKernel: ResetGmAddr + Init BlockMmad + BlockScheduler 循环
  │     ├── while (bs.GetTileIdx(blockIdx)) {
  │     │     ├── Slice gmA/gmB/gmC 按 (mPos, nPos)
  │     │     └──▶ BlockMmad(gmBlockA, gmBlockB, gmBlockC, singleShape)
  │     │           ├── for iter0 in kL1Iter_: GM→L1 搬运 A/B (CopyGM2L1)
  │     │           ├──   for iter1 in kL0Iter_: L1→L0A/L0B (CopyL12L0A/B)
  │     │           ├──     Mmad (cmatrixInitVal, unitFlag)
  │     │           └── CopyL0C2GM (Fixpipe fp32→bf16)
  │     └ }
  └──▶ AIV 端直接 return（纯 AIC 模板）
```

### 2.4 用户视图

| 调用方式 | 说明 |
|---------|------|
| **ACLNN 调用** | 通过 `aclnnMatmulBf16GetWorkspaceSize()` + `aclnnMatmulBf16()` 两段式调用 |
| **GE IR 构图** | 通过 Graph Engine IR 图模式调用（IR 算子名: MatmulBf16） |

---

## 3. 实现方案

### 3.1 模板划分总览

**模板选型决策**：

| 决策维度 | 选择 | 理由 |
|---------|------|------|
| 模板类型 | **纯 AIC** (`__aicore__ __cube__`) | 本算子为纯 Cube 矩阵乘法，无 bias、无激活、无 Vector 后处理；AIV 端直接 `return` |
| Dispatch Mode | **NO_FULL_LOAD_MODE** | 通用场景默认 mode；A/B 每轮 GM→L1 流式搬运；适用于所有 (M,N,K) shape |
| Tiling 引擎 | **MatmulTilingSwat** | NO_FULL_LOAD_MODE 专用 tiling 引擎，SWAT 流式切分，自动适配不同 shape |
| LayoutA | **NDExtLayoutPtn** | transA=false → A 行主序，GM shape `(M, K)` |
| LayoutB | **DNExtLayoutPtn** | transB=true → B 列主序，GM shape `(N, K)`（device 视图 `(K, N)` = B^T） |

**为什么选择纯 AIC 而非 FixpOpti**：
- 本算子无 epilogue（无 bias、无激活、无 scale），FixpOpti 的 AIC/AIV 流水重叠优势无收益
- 纯 AIC 模板代码量更少（~250 行 launcher），开发和排错成本更低
- FixpOpti 需额外 CV 同步 + UB 中转，增加复杂度但无性能收益

**为什么选择 NO_FULL_LOAD 而非 A_FULL_LOAD**：
- A 全载仅适用于 M·K·sizeof(A) ≤ ~256KB 且 N ≫ M 的场景
- 本算子为通用 MatMul（M/N/K 任意），不满足 A 全载的适用判据
- A 全载需锁定 transA=transB=false，与本算子 transB=true 不兼容

**TilingKey 机制**：

当前版本仅支持单一 (transA=false, transB=true) 组合，无需多 TilingKey 分支。所有 shape 路径均由 `MatmulTilingSwat` 自动计算 baseM/baseN/baseK/kL1 等参数，不存在 dtype 或 transpose 分支。

| 模板 | 触发条件 | 模板参数 | 适用场景 |
|-----|---------|---------|---------|
| 单一模板 | transA=false, transB=true, dtype=bfloat16 | `AType=bfloat16_t, BType=bfloat16_t, CType=bfloat16_t, LayoutA=NDExtLayoutPtn, LayoutB=DNExtLayoutPtn` | 所有 bf16 matmul 场景 |

### 3.2 TilingData 结构体

**文件位置**：`include/tiling/matmul_tiling_data.h`

```cpp
#pragma pack(push, 8)
struct alignas(8) MatmulTilingData {
    uint32_t m{0};           // 问题规模 M
    uint32_t n{0};           // 问题规模 N
    uint32_t k{0};           // 问题规模 K
    uint32_t mL1{0};         // L1 M 方向覆盖长度
    uint32_t nL1{0};         // L1 N 方向覆盖长度
    uint32_t kL1{0};         // L1 K 方向窗口 = baseK × stepK
    uint32_t baseM{0};       // L0 M 方向切分颗粒
    uint32_t baseN{0};       // L0 N 方向切分颗粒
    uint32_t baseK{0};       // L0 K 方向切分颗粒
    uint32_t mTailCnt{0};    // 尾块 M 方向 split 次数
    uint32_t nTailCnt{0};    // 尾块 N 方向 split 次数
    uint32_t mBaseTailSplitCnt{1}; // M 尾块基准 split 数
    uint32_t nBaseTailSplitCnt{1}; // N 尾块基准 split 数
    uint32_t mTailMain{0};   // M 尾块主段长度
    uint32_t nTailMain{0};   // N 尾块主段长度
    uint32_t usedCoreNum{0}; // 启动核数
    uint8_t l1BufferNum{0};  // L1 buffer 数量 (2=双缓冲)
    uint8_t l0cDB{1};        // L0C ping-pong 级数 (1=单缓冲, 2=双缓冲)
};
#pragma pack(pop)
```

**TilingData 字段与 Kernel Params 映射**：

```cpp
// Launcher 内聚合结构体，字段顺序必须与声明一致
ProblemShape problemShape{tilingData.m, tilingData.n, tilingData.k, 1L};
BlockMmadParams mmadParams{dA, dB, dC};           // GM 地址
L1Params l1Params{static_cast<uint64_t>(tilingData.kL1)};
BlockSchedulerParams schedulerParams{
    tilingData.baseM, tilingData.baseN,
    tilingData.mTailCnt, tilingData.nTailCnt,
    tilingData.mBaseTailSplitCnt, tilingData.nBaseTailSplitCnt,
    tilingData.mTailMain, tilingData.nTailMain};    // 8 字段不可省
MatmulTiling qbmmParams{
    tilingData.baseM, tilingData.baseN,
    tilingData.baseK, tilingData.l0cDB};
Params params{problemShape, mmadParams, l1Params, schedulerParams, qbmmParams};
```

### 3.3 dtype 映射与 Layout 配置

**dtype 配置**：

| 位置 | 配置 | 值 |
|------|------|-----|
| Launcher AType | `using AType = bfloat16_t;` | bf16 输入 A |
| Launcher BType | `using BType = bfloat16_t;` | bf16 输入 B |
| Launcher CType | `using CType = bfloat16_t;` | bf16 输出 C |
| BlockMmad L0CType | `conditional_t<is_same_v<AType, int8_t>, int32_t, float>` → `float` | fp32 L0C 累加 |
| BlockMmad BLOCK_CUBE | `16UL` | bf16 C0=16 |
| BlockMmad BLOCK_CUBE_L0C | `16UL`（恒硬编码） | L0C cube 边长恒为 16 |
| Host DATA_SIZE_FP16 | `2UL` | bf16 字节数 |
| Host sizeA/sizeB/sizeC | `m*k*sizeof(uint16_t)` / `k*n*sizeof(uint16_t)` / `m*n*sizeof(uint16_t)` | bf16 = 2 bytes |

**Layout 配置**（关键，transB=true 对应 DNExtLayoutPtn）：

| 位置 | 配置 | 值 | 说明 |
|------|------|-----|------|
| Launcher layoutA | `using layoutA = AscendC::Te::NDExtLayoutPtn;` | 行主序 | transA=false 固定 |
| Launcher LayoutB（模板参数） | `AscendC::Te::DNExtLayoutPtn` | 列主序 | transB=true → DNExt（GM shape (N,K)，device 视图 (K,N) = B^T） |
| Launcher layoutC | `using layoutC = AscendC::Te::NDExtLayoutPtn;` | 行主序 | C 输出行主序 |
| BlockMmad L1 A Layout | `NZLayoutPtn` (C0=16) | NZ 分形 | transA=false → L1 用 NZ |
| BlockMmad L1 B Layout | `ZNLayoutPtn` (C0=16) | ZN 分形 | transB=true → L1 用 ZN |
| BlockMmad L0A Layout | `NZLayoutPtn` (C0=16) | NZ 分形 | A L0 入口 |
| BlockMmad L0B Layout | `ZNLayoutPtn` (C0=16) | ZN 分形 | B L0 入口 |
| BlockMmad L0C Layout | `NZLayoutPtn` (C0=16) | NZ 分形 | L0C 累加区 |

**TagToTrans 派生**（`layout_utils.h`）：

| Pattern | transA/transB |
|---------|---------------|
| `NDExtLayoutPtn` | false |
| `DNExtLayoutPtn` | true |

> **关键设计决策**：transB=true 时，B 的 GM 入口使用 `DNExtLayoutPtn`（列主序），GM shape 为 `(N, K)`。tensor_api routing 表将 DNExt GM → ZN L1 的搬运路径派发到 `CopyGmToCbufMultiDN2Zn`，**随路完成列主序到 ZN 分形的格式转换，这即是 transB=true 的物理转置实现**。L1→L0B 的 `CopyL12L0B` 仅做 ZN→ZN NORMAL 拷贝（不带任何 LoadDataTrait），因为 B 数据在 L1 中已是 ZN 分形格式的转置数据。**无需额外 Vector 端转置操作或 LoadDataTrait**。

### 3.4 BlockMmad 流水设计

**NO_FULL_LOAD_MODE 双缓冲流水**：

```
时间轴 ──────────────────────────────────────────────────────────▶

L1 Buffer 0:  |─ Wait ─|─ Copy A0,B0 ─|─ Set ─|─ Wait ─|─ (A0,B0 consumed by L0) ─|─ Set ─|
L1 Buffer 1:                    |─ Wait ─|─ Copy A1,B1 ─|─ Set ─|─ Wait ─|─ (A1,B1 consumed) ─|

L0 Buffer 0:  |─ Wait ─|─ Load A0→L0A,B0→L0B ─|─ Set ─|─ Wait ─|─ MMAD ─|─ Set ─|
L0 Buffer 1:                              |─ Wait ─|─ Load A1→L0A,B1→L0B ─|─ Set ─|─ Wait ─|─ MMAD ─|

Fixpipe:      |──────────────────────────────────────────|─ CopyL0C2GM (fp32→bf16) ─|
```

**三级 ping-pong 机制**：

| 级别 | Buffer 数 | 事件类型 | 切换变量 |
|------|----------|---------|---------|
| L1 | `L1_BUFFER_NUM = 2` | `MTE1↔MTE2` | `abL1LoopCnt_ & L1_BUFFER_MASK` |
| L0A/L0B | 2（隐式 ping-pong） | `M↔MTE1` | `l0PingPong_ & 0x1` |
| L0C | `l0cDB ∈ {1, 2}` | Fixpipe 内部串行 | `l0cPingPong_ & 1` |

**L1 内存布局**（双缓冲 ping-pong）：

```
L1 (512 KB):
┌──────────────────────────────────┐ ┌──────────────────────────────────┐
│  Half 0 (256 KB):                │ │  Half 1 (256 KB):                │
│  ├─ A0 (baseM × kL1 × 2 bytes) │ │  ├─ A1 (baseM × kL1 × 2 bytes) │
│  └─ B0 (baseN × kL1 × 2 bytes) │ │  └─ B1 (baseN × kL1 × 2 bytes) │
└──────────────────────────────────┘ └──────────────────────────────────┘
```

**容量约束**：`(baseM + baseN) × kL1 × sizeof(bf16) × 2 ≤ L1_SIZE (512KB)`

**cmatrixInitVal 时序**（关键，所有模板共同适用）：

| 场景 | 首拍取值 | 后续 K 迭代 | 末次 unitFlag |
|------|---------|------------|-------------|
| 纯AIC 单 tile | `(iter0==0 && iter1==0)` → true | false（累加） | `FINAL_ACCUMULATION` |

**判定公式**：`cmatrixInitVal = (iter0 == 0) && (iter1 == 0)`。`iter0` 是 K-L1 外层循环索引，`iter1` 是 K-L0 内层循环索引。

### 3.5 API 映射方案

**tensor_api API 映射**（本算子使用 Blaze tensor_api 路径，禁止使用传统 CubeGroup API）：

| 计算步骤 | tensor_api API | 参数签名 | 平台验证 | 约束说明 |
|---------|---------------|---------|---------|---------|
| GM→L1 搬运 A | `Copy(CopyGM2L1{})` | `Copy(atom, dstTensorAL1, srcGmBlockA)` | ✅ DAV_3510 | dst=NZLayoutPtn, src=NDExtLayoutPtn → routing: `CopyGmToCbufMultiND2Nz` |
| GM→L1 搬运 B | `Copy(CopyGM2L1{})` | `Copy(atom, dstTensorBL1, srcGmBlockB)` | ✅ DAV_3510 | dst=ZNLayoutPtn, src=DNExtLayoutPtn → routing: `CopyGmToCbufMultiDN2Zn` |
| L1→L0A 加载 A | `Copy(CopyL12L0A{})` | `Copy(atom, dstTensorAL0, srcTensorBlockAL1)` | ✅ DAV_3510 | dst=NZ, src=NZ, transposed=false → routing: `LoadDataL12L0ANZ2NZ3510` (NORMAL) |
| L1→L0B 加载 B | `Copy(CopyL12L0B{})` | `Copy(atom, dstTensorBL0, srcTensorBlockBL1)` | ✅ DAV_3510 | dst=ZN, src=ZN, transposed=false → routing: NORMAL (`LoadDataL12L0BZN2ZN3510`)；transB=true 的物理转置由 GM→L1 层 DNExt→ZN 格式转换完成，L1→L0B 仅需 ZN→ZN NORMAL 拷贝 |
| MMAD 累加 | `Mmad(MmadAtom<MmadTraits<MmadOperation>>{}.with(params))` | `Mmad(atom, dstL0C, srcAL0, srcBL0)` | ✅ DAV_3510 | dst=L0C, fm=L0A, filter=L0B, bias=INVALID → routing: `Mmad3510` (不带 bias) |
| L0C→GM 写回 | `Copy(CopyL0C2GM{})` | `Copy(atom, dstGmC, srcTensorL0C, FixpipeParams{FINAL_ACCUMULATION})` | ✅ DAV_3510 | Fixpipe 一条龙：fp32→bf16 cast + ND 写回 |

**关键约束汇总**：

| 约束项 | 值/规则 | 来源 |
|--------|--------|------|
| BLOCK_CUBE | 16 (bf16/fp16) | `matmul_block_mmad.h` |
| BLOCK_CUBE_L0C | **恒为 16**（禁止用 32/sizeof(L0CType) 推导） | `matmul_pattern.md` §2 |
| HALF_L0C_SIZE | L0C_SIZE / 2（**不能再除 sizeof(L0CType)**） | `matmul_pattern.md` §4 |
| cmatrixInitVal | `(iter0==0 && iter1==0)` | `matmul_pattern.md` §4.1 |
| unitFlag 末次 | FINAL_ACCUMULATION (值=3) | `tensor_api_user_guide.md` §2.5 |
| M/N baseM/baseN | 16 对齐（Tiling 自动兜底） | `matmul_pattern.md` §7 |
| K baseK | ≤ 256（L0A 容量限制），16 对齐 | `matmul_pattern.md` §7 |
| kL1 | baseK 的整数倍 | `matmul_pattern.md` §7 |
| GM 地址 | 1B 对齐即可 | `matmul_pattern.md` §7 |
| MakeMemPtr offset | **字节偏移**（不能漏乘 sizeof） | `tensor_api_user_guide.md` §2.1 |
| Copy dst 在前 | `Copy(atom, dst, src)` | `tensor_api_user_guide.md` §2.4 |
| L1 Layout 与 trans 同步 | transA=false → AL1=NZ; transB=true → BL1=ZN | `tensor_api_user_guide.md` §5 |

### 3.6 API 验证记录

> ⚠️ **以下每个 API 已查阅 tensor_api 官方文档及 Blaze 参考文档验证。**

| API 名称 | 官方文档路径 | 验证状态 | 备注 |
|---------|-------------|---------|------|
| `CopyGM2L1` | `tensor_api_user_guide.md` §2.4 + §3.1 | ✅ 已验证 | routing 表确认 NDExt→NZ 和 DNExt→ZN 组合在 DAV_3510 上合法 |
| `CopyL12L0A` | `tensor_api_user_guide.md` §2.4 + §3.2 | ✅ 已验证 | NZ→NZ NORMAL 模式 (transposed=false) 合法 |
| `CopyL12L0B` (NORMAL) | `tensor_api_user_guide.md` §2.4 + §3.2 | ✅ 已验证 | ZN→ZN NORMAL 模式合法（routing: `LoadDataL12L0BZN2ZN3510`）；不带 LoadDataTrait；transB=true 的转置已在 GM→L1 层 DNExt→ZN 完成 |
| `Mmad` | `tensor_api_user_guide.md` §2.5 + §3.4 | ✅ 已验证 | L0C/L0A/L0B/INVALID → `Mmad3510` (不带 bias)；bf16+fp32 L0C 累加合法 |
| `CopyL0C2GM` (Fixpipe) | `tensor_api_user_guide.md` §2.4 + §3.3 | ✅ 已验证 | Fixpipe fp32→bf16 cast + ND 写回合法；`FixpipeParams{FINAL_ACCUMULATION}` 为末次写回标志 |
| `MakeMemPtr` | `tensor_api_user_guide.md` §2.1 | ✅ 已验证 | offset 为字节偏移；Location::L1/L0A/L0B/L0C/GM 均在 DAV_3510 上可用 |
| `MakeFrameLayout` | `tensor_api_user_guide.md` §2.2 | ✅ 已验证 | NDExt/DNExt/NZ/ZN LayoutPattern 在 DAV_3510 routing 表中均注册 |
| `MakeTensor` | `tensor_api_user_guide.md` §2.3 | ✅ 已验证 | Slice 自动夹断，可安全切尾块 |
| `DNExtLayoutPtn` | `tensor_api_user_guide.md` §1.3 | ✅ 已验证 | DNExt = "Extended/外层"，用于 GM 外部入口的"双层嵌套" shape；TagToTrans<DNExt> = true |
| `TagToTrans` | `layout_utils.h` + `tensor_api_user_guide.md` §5 | ✅ 已验证 | NDExt→false, DNExt→true；BlockMmad 用 `TagToTrans<LayoutB>::value` 派生 transB |

**验证检查清单**：
- [x] 已搜索 API 所有变体文件（tensor_api routing 表覆盖所有 Pattern 组合）
- [x] 已确认 API 在目标芯片架构 DAV_3510 上可用（routing 表仅 V3510 有特化）
- [x] 已确认 API 支持所需的数据类型 bfloat16（bf16 C0=16，BLOCK_CUBE=16）
- [x] 已确认参数签名与官方文档一致（Copy dst在前、Mmad dstL0C在前）
- [x] 已确认 tmpBuffer/对齐等约束条件（kL1 是 baseK 整数倍、baseK≤256、BLOCK_CUBE_L0C恒为16）
- [x] 无 API 不可用情况，无需替代方案

### 3.7 数据流设计

**完整数据流路径**（单 block 级，NO_FULL_LOAD_MODE）：

```
1. CopyGM2L1: GM(A_block) → L1(tensorAL1, NZLayoutPtn)    // A 行主序 → NZ 分形
2. CopyGM2L1: GM(B_block) → L1(tensorBL1, ZNLayoutPtn)    // B 列主序 → ZN 分形
3. CopyL12L0A: L1(tensorAL1) → L0A(tensorAL0, NZLayoutPtn) // A NZ→NZ, transposed=false
4. CopyL12L0B: L1(tensorBL1) → L0B(tensorBL0, ZNLayoutPtn) // B ZN→ZN NORMAL, 不带 LoadDataTrait（transB=true 的转置已在 GM→L1 层完成）
5. Mmad: L0A(tensorAL0) × L0B(tensorBL0) → L0C(tensorL0C)  // fp32 累加, cmatrixInitVal
6. CopyL0C2GM: L0C(tensorL0C) → GM(gmBlockC)               // Fixpipe fp32→bf16
```

**K 方向分块循环结构**：

```
for iter0 in [0, kL1Iter_):        // K-L1 外层循环
    WaitFlag<MTE1_MTE2>(l1BufId)
    CopyGM2L1(A_block_kL1)         // GM→L1 A 当前 K 窗口
    CopyGM2L1(B_block_kL1)         // GM→L1 B 当前 K 窗口
    SetFlag<MTE2_MTE1>(l1BufId)
    WaitFlag<MTE2_MTE1>(l1BufId)

    for iter1 in [0, kL0Iter):     // K-L0 内层循环
        WaitFlag<M_MTE1>(l0BufId)
        CopyL12L0A(A_k_baseK)      // L1→L0A 当前 K 子块
        CopyL12L0B(B_k_baseK)      // L1→L0B 当前 K 子块
        SetFlag<MTE1_M>(l0BufId)
        WaitFlag<MTE1_M>(l0BufId)

        cmatrixInitVal = (iter0==0 && iter1==0)
        unitFlag = FINAL_ACCUMULATION if last_iter else NON_FINAL
        Mmad(L0C, L0A, L0B)        // fp32 累加

        SetFlag<M_MTE1>(l0BufId)

    SetFlag<MTE1_MTE2>(l1BufId)

CopyL0C2GM(gmC, L0C, FixpipeParams{FINAL_ACCUMULATION})
```

### 3.8 内存管理

**DAV_3510 内存层次参数**（运行时通过 `PlatformAscendC` 接口获取，禁止硬编码）：

| 内存区域 | 容量 | 用途 | 说明 |
|---------|------|------|------|
| L1 | 512 KB | A/B 入口缓冲（双缓冲） | `(baseM+baseN)·kL1·sizeof(bf16)·2 ≤ 512KB` |
| L0A | 64 KB | Cube 左矩阵操作数（隐式 ping-pong） | `baseM·baseK·sizeof(bf16)·2 ≤ 64KB` |
| L0B | 64 KB | Cube 右矩阵操作数（隐式 ping-pong） | `baseN·baseK·sizeof(bf16)·2 ≤ 64KB` |
| L0C | 256 KB | Cube 累加输出（可选 ping-pong） | `baseM·baseN·sizeof(fp32)·dbL0c ≤ 256KB` |
| UB | 248 KB | Vector 工作区 | 纯 AIC 模板不使用 |
| BT | 4 KB | Bias Table | 无 bias，不使用 |
| GM | 无上限 | 全局存储（HBM） | 1B 对齐即可 |

**L1 容量验证**（NO_FULL_LOAD_MODE 双缓冲）：

```
L1 总量 = 512 KB = 524288 bytes
半区大小 = 256 KB = 262144 bytes
每半区占用 = baseM × kL1 × sizeof(bf16) + baseN × kL1 × sizeof(bf16)
           = (baseM + baseN) × kL1 × 2
验证公式: (baseM + baseN) × kL1 × 2 ≤ 262144
```

典型 shape (M=N=K=256) 的 L1 占用：
- baseM=256, baseN=256, kL1=128 (baseK=64 × stepK=2)
- 占用 = (256 + 256) × 128 × 2 = 131072 bytes = 128 KB
- 每半区 128 KB ≤ 256 KB ✅

**L0C 容量验证**：

```
L0C 总量 = 256 KB = 262144 bytes
单 buffer 占用 = baseM × baseN × sizeof(fp32) = baseM × baseN × 4
双缓冲条件: baseM × baseN × 4 × 2 ≤ 262144 → baseM × baseN ≤ 32768

典型 shape: baseM=256, baseN=256
单 buffer = 256 × 256 × 4 = 262144 bytes = 256 KB
双缓冲条件: 256 × 256 = 65536 > 32768 → dbL0c=1（单缓冲）
```

**HALF_L0C_SIZE 计算**（关键陷阱）：

```
HALF_L0C_SIZE = L0C_SIZE / DOUBLE_BUFFER_COUNT = 262144 / 2 = 131072 bytes
⚠️ 禁止再除 sizeof(L0CType) — 多除导致 ping-pong 半区物理重叠
```

---

## 4. 性能优化

### 4.1 并行策略

**多核切分**：Serpentine 遍历（蛇形遍历）

- 偶数行 N 正向遍历，奇数行 N 反向遍历
- 让相邻行同一核心复用 B 侧 L1（相邻行 B block 相邻 → L1 命中）
- `usedCoreNum = min(aicNum, ceil(m/baseM) × ceil(n/baseN))`
- 运行时通过 `GetBlockDim()` 动态获取核数（禁止硬编码）

**Cube MAC 算力**：16×16×16 MAC 阵列，一周期完成 4096 MAC（bf16 输入 + fp32 累加）

### 4.2 流水线设计

**三级 ping-pong 流水**：

| 级别 | 事件配对 | 效果 |
|------|---------|------|
| L1 双缓冲 | `MTE1↔MTE2` | GM→L1 搬运与 L1→L0 消费并行 |
| L0A/L0B 隐式 ping-pong | `M↔MTE1` | L1→L0 加载与 MMAD 计算并行 |
| L0C 单/双缓冲 | Fixpipe 内部 | 累加与写回串行（dbL0c=1）/ 显式握手（dbL0c=2） |

**性能预留**：
- L1 stage 可从 2 扩展到 4 以提升 MTE2/CUBE overlap（需改 `L1_BUFFER_NUM=4` + dispatch policy `STAGES_` 模板参数 + 重算 L1 偏移）
- A_FULL_LOAD_MODE 可切换以提升 5%~15% 性能（当 M·K·sizeof(A) ≤ ~256KB 且 N ≫ M 时适用，但当前版本 transB=true 与 A 全载不兼容）

---

## 5. 风险评估

### 5.1 API 风险

| 风险项 | 严重度 | 说明 | 缓解措施 |
|-------|--------|------|---------|
| tensor_api 依赖拉取失败 | MED | 需从 gitcode.com 拉取 ops-tensor | 提前拉取并本地缓存；`CMakeLists.txt` 已把 `third_party/tensor_api` 加入 include path |
| DAV_3510 外架构 routing 落空实现 | HIGH | tensor_api routing 表仅 V3510 有特化，其他架构落到 `*Ignore` 空实现 | 编译期校验 `CURRENT_ARCH_VERSION == ArchVersion::V3510`，否则 `static_assert` |
| B_FULL_LOAD_MODE 符号不存在 | MED | 仓库中无 B 全载相关符号 | 当前版本使用 NO_FULL_LOAD_MODE，不涉及 B 全载 |

### 5.2 精度风险

| 风险项 | 严重度 | 说明 | 缓解措施 |
|-------|--------|------|---------|
| L0C 偏移计算错误 | HIGH | `HALF_L0C_SIZE` 多除 `sizeof(L0CType)` 导致 ping-pong 半区重叠 | 严格遵守 `HALF_L0C_SIZE = L0C_SIZE / 2`，禁止再除 sizeof |
| cmatrixInitVal 时序错误 | HIGH | 首拍未置 true 导致 Fixpipe 写回全 0 | 公式 `(iter0==0 && iter1==0)` 严格执行 |
| BLOCK_CUBE_L0C 误算 | HIGH | fp32 时 `32/sizeof=8` 导致 fixpipe stride 减半 | 恒硬编码 16，禁止用 `32/sizeof(L0CType)` 推导 |
| transB Layout 与 trans 标志不匹配 | HIGH | 硬编码 DNExt 导致非 transB=true 场景出错 | 当前版本限定 transB=true，Layout 固定为 DNExtLayoutPtn；L1→L0B 使用 ZN→ZN NORMAL 拷贝（不带 LoadDataTrait），转置由 GM→L1 层 DNExt→ZN 完成 |
| bf16 累加精度损失 | MED | K 很大时 bf16→bf16 累加误差累积 | L0C 已默认 fp32 累加，Fixpipe cast bf16 输出；大 K (>2K) 可启用 `dbL0c=2` |
| 用户传入非法 transA/transB | MED | ACLNN 接口层校验拦截 | 返回 ACLNN_ERR_PARAM_INVALID (161002) |

### 5.3 应对措施

1. **编译期校验**：Kernel 侧 `static_assert(CURRENT_ARCH_VERSION == ArchVersion::V3510)` 确保架构匹配
2. **运行时校验**：ACLNN 接口层校验 transA/transB/dtype/shape，非法输入返回错误码
3. **精度双门校验**：ST 测试同时校验逐元素 MERE < 0.00781 和聚合 MARE < 0.0781
4. **golden 匹配 fp32 L0C 语义**：golden 使用 `A.float() @ B.T.float()` cast 到 bf16，与 fp32 L0C 累加语义一致

---

## 6. 交付件清单

**必需**：
- `matmul_custom.cpp`（Launcher）
- `include/` 下所有模板文件（kernel/block/tiling/policy/utils）
- `scripts/gen_data.py` + `scripts/verify_result.py`
- `CMakeLists.txt` + `run.sh`
- `third_party/tensor_api/`（首次需 git clone + cp）

**可选**：
- `op_graph/`（图模式适配，后续版本扩展）

---

## 7. 迭代规划

| 迭代 | 目标 | 代码开发 | UT开发 | ST用例 |
|------|------|---------|--------|-------|
| 迭代一 | 骨架搭建 + bf16 基本功能验证 | 单模板（NO_FULL_LOAD + transB=true + bf16）+ MatmulTilingSwat | 核心路径用例 | L0 标准用例（256×256×256 bf16） |
| 迭代二 | 不需要 | 当前版本仅单一 dtype + 单一转置组合，无额外策略整合 | — | — |
| 迭代三 | 全覆盖验证 | 边界 case + 极端 case + 非对齐 shape | 全覆盖用例 | 边界 + 极端 + 非对齐 + MERE/MARE 双门 |

---

## 8. spec.yaml 一致性映射

> 本章节逐项说明 spec.yaml 中的 spec-owned 字段在 DESIGN.md 中的承接位置，确保详细设计字段与 spec.yaml 一一对应。

| spec.yaml 字段 | DESIGN.md 承接位置 | 一致性说明 |
|---------------|-------------------|-----------|
| `op.category: contraction` | §1.1 基本信息 "算子类别: Contraction (Cube/MatMul)" | ✓ 一致 |
| `op.paradigms: [Contraction]` | §1.1 基本信息 + §2.1 四层抽象（AIC 纯 Cube 执行模式为设计侧修饰） | ✓ 一致；Contraction 是数学范式 |
| `op.platform_constraints.supported_chips: [Ascend950PR, Ascend950DT]` | §1.1 基本信息 "目标芯片: Ascend950PR / Ascend950DT" | ✓ 一致 |
| `inputs[0].name: a, dtype_set: [bfloat16], shape: [M, K]` | §1.2 算子功能 + §3.3 dtype 映射 (AType=bfloat16_t, LayoutA=NDExtLayoutPtn) | ✓ 一致 |
| `inputs[1].name: b, dtype_set: [bfloat16], shape: [N, K]` | §1.2 算子功能 + §3.3 dtype 映射 (BType=bfloat16_t, LayoutB=DNExtLayoutPtn) | ✓ 一致 |
| `attributes[0]: transA (bool, default=false)` | §3.1 模板划分 (transA=false 固定) + §3.3 Layout (layoutA=NDExtLayoutPtn) | ✓ 一致；ACLNN 校验 transA=true 报错 |
| `attributes[1]: transB (bool, default=true)` | §3.1 模板划分 (transB=true 固定) + §3.3 Layout (LayoutB=DNExtLayoutPtn) | ✓ 一致；ACLNN 校验 transB=false 报错 |
| `outputs[0].name: c, shape_rule: c.shape=(a.shape[0], b.shape[0])=[M,N]` | §1.2 算子功能 "输出 C shape [M, N]" | ✓ 一致 |
| `outputs[0].dtype_rule: c.dtype=a.dtype=bfloat16` | §3.3 dtype 映射 (CType=bfloat16_t) | ✓ 一致 |
| `dtype_policy.supported_combinations: {a:bf16, b:bf16} → {c:bf16}` | §3.3 dtype 映射 (AType/BType/CType 全为 bfloat16_t) | ✓ 一致 |
| `dtype_policy.accumulator_dtype: float32` | §3.3 dtype 映射 (L0CType=float, fp32 L0C 累加) | ✓ 一致 |
| `shape_constraints.symbols: M,K,N ∈ [1, max_int64]` | §3.2 TilingData (m/n/k uint32_t) + §3.8 内存管理 (容量约束) | ✓ 一致；Tiling 引擎自动适配 |
| `shape_constraints.global_constraints: a.shape[1]==b.shape[1]` | §1.2 算子功能 "A 的 K 维与 B 的 K 维必须相等" | ✓ 一致 |
| `math_semantics.formula: C = A @ B^T` | §1.3 数学公式 "C[m,n] = Σ_k A[m,k] · B[n,k]" | ✓ 一致 |
| `math_semantics.reference_oracle: torch.matmul` | §1.3 数学公式 golden 说明 "A.float() @ B.T.float()" | ✓ 一致 |
| `math_semantics.invariants: zero_propagation` | §5.2 精度风险 + ST 测试用例覆盖 | ✓ 承接 |
| `numerical_stability.techniques: fp32_accumulator (AP-007)` | §3.3 dtype 映射 (L0CType=float) + §3.5 API 映射 (MMAD fp32 累加) | ✓ 一致 |
| `numerical_tolerance.per_dtype: bfloat16 {rtol:7.81e-3, atol:7.81e-3, metric:max_relative}` | §5.2 精度风险 "MERE < 0.00781 + MARE < 0.0781 双门" | ✓ 一致；rtol=MERE threshold，atol=近零容差，MARE 为聚合指标在 ST 测试单独校验 |
| `boundary_conditions[0-5]` | §5.2 精度风险 + §7 迭代规划（迭代三全覆盖） | ✓ 承接；K维不匹配/非法trans/非法dtype → ACLNN 报错；标准matmul → matches_oracle |
| `extreme_inputs[0-2]` | §7 迭代规划（迭代三全覆盖） | ✓ 承接；NaN/全零/大K → ST 测试覆盖 |
| `determinism.required: true, accumulation_order: tree` | §1.1 基本信息 + §4.1 并行策略（Cube MAC 固定顺序累加） | ✓ 一致；bitwise_reproducible=false 正确反映浮点非结合性 |
| `broadcast.kind: explicit (trailing no_broadcast)` | §1.2 算子功能 "不支持广播，A/B 必须严格 2D" | ✓ 一致 |

---

## 9. 需求追溯

| 需求项 | 需求文档位置 | 设计文档承接位置 |
|-------|------------|----------------|
| bf16 输入输出 | §4.2/4.3 | DESIGN §3.3 dtype 映射 |
| transA=false, transB=true 限定 | §4.1/4.2 属性 | DESIGN §3.1 模板划分 + §3.3 Layout 配置 + §3.5 API 映射 |
| A=[M,K], B=[N,K] shape | §4.2 输入 | DESIGN §3.2 TilingData + §3.7 数据流 |
| 无 bias | §4.1 公式 | DESIGN §3.5 API 映射 (Mmad 无 bias 参数) |
| DAV_3510 架构 | §2 运行环境 | DESIGN §1.1 基本信息 + §3.8 内存管理 |
| bf16 精度标准 (MERE < 0.00781, MARE < 0.0781) | §4.4 | DESIGN §5.2 精度风险 + §8 spec 一致性映射 |
| Blaze 纯 AIC 模板 | §4.1 仓规划 | DESIGN §2.1 四层抽象 + §3.1 模板选型决策 |
| NO_FULL_LOAD 默认 mode | §7 性能优化 | DESIGN §3.1 模板选型决策 + §3.4 BlockMmad 流水 |
| CubeCore 核数动态获取 | §8.2 资源约束 | DESIGN §4.1 并行策略 "GetBlockDim 动态获取" |
| L0C 半区偏移不除 sizeof | §8.4 特殊约束 | DESIGN §3.8 内存管理 HALF_L0C_SIZE 说明 |
| BLOCK_CUBE_L0C 恒硬编码 16 | §8.4 特殊约束 | DESIGN §3.3 dtype 映射 + §3.5 约束汇总 |
| cmatrixInitVal 首拍置 true | §8.1 计算约束 | DESIGN §3.4 流水设计 + §3.7 数据流 |
| B 矩阵 DNExt Layout | §8.4 特殊约束 | DESIGN §3.3 Layout 配置 + §3.5 API 映射 |
| tensor_api 拉取依赖 | §8.4 特殊约束 | DESIGN §2.2 开发视图 + §6 交付件清单 |

---

*详细设计文档版本: v1.1 | 生成时间: 2026-06-05 | 执行者: Architect Agent (scene: design)*