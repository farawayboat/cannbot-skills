# matmul_bf16 设计文档

## 修订记录

| 版本 | 修订内容 | 修订时间 | 修订人(gitId) |
|-----|---------|---------|-------|
| v1.0 | 初始版本：BF16 矩阵乘法算子详细设计 | 2026-06-05 | CANNBot |
| v1.1 | 评审修复：8 项评审意见修复（1 HIGH + 4 MED + 3 LOW） | 2026-06-05 | CANNBot |

## 1. 概述

### 1.1 基本信息

| 项目 | 内容 |
|-----|------|
| 算子名称 | matmul_bf16 |
| 算子类别 | Contraction（矩阵乘法） |
| 支持数据类型 | bfloat16（输入/输出）；float32（L0C 累加） |
| **目标芯片** | Ascend950PR / Ascend950DT（SocVersion: ASCEND950） |
| **目标架构** | DAV_3510（`__NPU_ARCH__ = 3510`） |
| 编程框架 | 手写 AscendC（Blaze/tensor_api 路径，`AscendC::Te` 命名空间） |
| Kernel 属性 | `__aicore__ __cube__`（纯 AIC 算子，AIV 直接 return） |
| Dispatch Mode | NO_FULL_LOAD_MODE（默认 SWAT 通用路径） |
| CANN 版本 | 9.0.0 |

### 1.2 算子功能

在 Ascend950（DAV_3510）平台上实现高性能 BF16 矩阵乘法算子，利用 Blaze/tensor_api 的 Cube 专用路径（纯 AIC 模板）充分发挥硬件 MMAD 算力。算子通过 ACLNN 两段式接口对外暴露，支持 `transA=false, transB=true` 的默认矩阵转置配置。

**核心特性**：
- 输入 A（行主序 ND）、输入 B（列主序 DN，transB=true）→ 输出 C（行主序 ND）
- L0C 累加使用 fp32 类型，保证 bf16 累加精度不退化
- 多核 Serpentine 调度，M×N 二维切分，K 轴核内 L1 滚动累加
- 纯 AIC 模板（`__cube__`），AIV 空转，无 Vector 后处理

### 1.3 数学公式

$$C = A \times B$$

其中：
- A: `(M, K)` 或 `(B, M, K)`，dtype = bfloat16，行主序（ND）
- B: `(K, N)` 或 `(B, K, N)`，dtype = bfloat16，列主序（DN，transB=true）
- C: `(M, N)` 或 `(B, M, N)`，dtype = bfloat16，行主序（ND）
- L0C 累加类型: float32（Blaze/tensor_api 默认路径）
- 无 bias

> spec.yaml formula: `y = np.matmul(x1, x2)`

---

## 2. 架构设计

### 2.1 逻辑视图

**模块职责**：

| 模块 | 职责 | 核心文件 |
|------|------|---------|
| **op_api** | ACLNN 接口层：对外暴露两段式调用接口，处理输入校验、类型转换、内存管理 | `aclnn_matmul_bf16.h/cpp`, `matmul_bf16.h/cpp` |
| **op_host** | Host 侧逻辑：算子定义、Tiling 切分（SWAT Tiling 引擎）、Shape 推导 | `matmul_bf16_def.cpp`, `matmul_bf16_infershape.cpp`, `arch35/matmul_bf16_tiling.cpp/h` |
| **op_kernel** | Kernel 侧实现：纯 AIC Cube 算子，Blaze/tensor_api 四层抽象驱动 MMAD 流水 | `matmul_bf16_arch35.cpp`, `arch35/` 下的所有头文件 |
| **op_graph** | 图模式适配：IR 算子原型 + 类型推导（可选） | `matmul_bf16_proto.h`, `matmul_bf16_graph_infer.cpp` |

**模块依赖**：

```
op_api (ACLNN接口层)
├── aclnnMatmulBf16GetWorkspaceSize() ──▶ op_host (Tiling + Shape 推导)
└── aclnnMatmulBf16()                   ──▶ op_kernel (Kernel执行: 纯AIC Cube)
```

**外部依赖**：
- `ops-tensor` 仓库：tensor_api header-only 库（`include/tensor_api/tensor.h`），作为 third_party 依赖

### 2.2 开发视图

```
matmul_bf16/
├── CMakeLists.txt                           # 构建配置
├── build.sh                                 # 编译部署脚本
├── README.md                                # 算子说明
├── op_host/                                 # Host侧实现
│   ├── matmul_bf16_def.cpp                  # 算子原型注册（2输入1输出+transpose属性）
│   ├── matmul_bf16_infershape.cpp           # Shape推导
│   └── arch35/                              # Ascend950DT/Ascend950PR (DAV_3510)
│       ├── matmul_bf16_tiling.cpp           # Tiling实现（SWAT Tiling 引擎）
│       ├── matmul_bf16_tiling.h             # Tiling数据结构定义
│       └── matmul_bf16_tiling_constant.h    # Tiling常量（DATA_SIZE=2 for bf16）
├── op_kernel/                               # Kernel侧实现
│   ├── matmul_bf16_arch35.cpp               # Kernel入口（纯AIC __cube__）
│   └── arch35/                              # Ascend950DT/Ascend950PR (DAV_3510)
│       ├── matmul_bf16_tiling_key.h         # TilingKey定义
│       ├── matmul_bf16_tiling_data.h        # TilingData结构体
│       ├── matmul_bf16.h                    # Kernel头文件
│       ├── matmul_tiling_constant.h         # Blaze Tiling常量
│       ├── matmul_constant.h                # Blaze共享常量
│       ├── matmul_tiling_data.h             # Blaze MatmulTilingData（共享）
│       ├── matmul_tiling.h                  # Blaze Tiling引擎
│       ├── matmul_tiling_base.h             # Blaze Tiling基类
│       ├── matmul_block_mmad.h              # BlockMmad NO_FULL_LOAD 特化
│       ├── matmul_block_scheduler.h         # Serpentine调度器
│       ├── block_scheduler_policy.h         # Scheduler策略选择
│       ├── dispatch_policy.h                # Dispatch策略标签
│       ├── matmul_kernel.h                  # MatmulKernel模板
│       ├── matmul_kernel_fused.h            # MatmulKernelFused模板（FixpOpti用，本算子不使用）
│       ├── layout_utils.h                   # Layout pattern→trans映射
│       ├── common_utils.h                   # 共享工具函数
│       └── epilogue/                        # FixpOpti Epilogue目录（本算子不使用）
├── op_api/                                  # ACLNN接口
│   ├── aclnn_matmul_bf16.h                  # L2 API头文件
│   ├── aclnn_matmul_bf16.cpp                # L2 API实现
│   ├── matmul_bf16.h                        # L0 API头文件
│   └── matmul_bf16.cpp                      # L0 API实现
├── op_graph/                                # 图模式适配（可选）
│   ├── matmul_bf16_proto.h                  # IR算子原型
│   └── matmul_bf16_graph_infer.cpp          # 图模式类型推导
├── third_party/                             # 外部依赖
│   └── tensor_api/                          # ops-tensor header-only 库
├── examples/                                # 调用示例
│   └── test_aclnn_matmul_bf16.cpp           # ACLNN两段式调用示例
├── common/                                  # 共享工具代码
│   ├── host_utils/                          # Host端工具（ACL session、IO等）
│   └── kernel_utils/                        # Kernel端工具（layout、tuple等）
└── tests/                                   # 测试代码
    ├── ut/                                  # 单元测试
    └── st/                                  # 系统测试
```

> **说明**：本算子仅支持 DAV_3510（Ascend950），不提供 arch22 目录。Blaze/tensor_api 的 Routing 表当前仅对 DAV_3510 有有效特化，其他架构落到 `*Ignore` 空实现。

### 2.3 运行视图

**数据流（纯 AIC Cube 四层抽象）**：

```
┌───────────────────────────────────────────────────────────────────┐
│  GM (Global Memory)                                               │
│  ├── A: (M, K) BF16 ND    ── CopyGM2L1 ──▶ L1_A (NZ分形)       │
│  ├── B: (K, N) BF16 DN    ── CopyGM2L1 ──▶ L1_B (ZN分形)       │
│  └── C: (M, N) BF16 ND    ── CopyL0C2GM ──▶ GM (Fixpipe输出)   │
│                                                                    │
│  L1 Cache (512KB)                                                 │
│  ├── A_NZ: baseM × kL1 × BF16 × L1_BUFFER_NUM                   │
│  ├── B_ZN: kL1 × baseN × BF16 × L1_BUFFER_NUM                   │
│                                                                    │
│  L0A (64KB) / L0B (64KB)                                          │
│  ├── A_L0A: baseM × baseK × BF16 (NZ)                            │
│  ├── B_L0B: baseK × baseN × BF16 (ZN)                            │
│                                                                    │
│  L0C (256KB)                                                      │
│  ├── L0C_fp32: baseM × baseN × FP32 (NZ, BLOCK_CUBE_L0C=16)     │
│  └── [ping-pong if l0cDB=2]                                      │
│                                                                    │
│  MMAD 流水: A_L0A × B_L0B → L0C_fp32 累加                       │
│  Fixpipe: L0C_fp32 → BF16 cast → GM_C                            │
└───────────────────────────────────────────────────────────────────┘
```

**执行流程**：

```
aclnnMatmulBf16GetWorkspaceSize()
     │
     ├──▶ matmul_bf16_def.cpp: 获取算子定义
     ├──▶ matmul_bf16_infershape.cpp: Shape推导
     ├──▶ arch35/matmul_bf16_tiling.cpp:
     │       ├── SWAT Tiling 引擎: MatmulTilingSwat
     │       ├── 输入: M, N, K（从 aclTensor shape 读取）
     │       ├── 输出: MatmulTilingData（baseM/baseN/baseK/kL1/coreNum/...）
     │       └── transA/transB: 从 spec attributes 或 TilingData 属性传入
     │
     ▼
aclnnMatmulBf16()
     │
     ├──▶ 加载 Kernel 二进制
     ├──▶ 传递 TilingData 到 Device
     │
     ▼
NPU Device 执行 (纯 AIC Cube)
     ├──▶ MatmulKernel: 构造 GM Tensor（NDExt/DNExt） + 驱动 BlockScheduler
     ├──▶ BlockScheduler (Serpentine): M×N 二维遍历 → 取出 (mPos, nPos)
     ├──▶ BlockMmad (NO_FULL_LOAD):
     │       ├── GM→L1: CopyGM2L1 (A→NZ, B→ZN), 双缓冲 ping-pong
     │       ├── L1→L0A/L0B: CopyL12L0A/B, 隐式 ping-pong
     │       ├── MMAD: Mmad(MmadAtom, L0C, A_L0A, B_L0B), fp32累加
     │       ├── cmatrixInitVal: 首拍=true（清零L0C），后续=false（累加）
     │       └── Fixpipe: CopyL0C2GM → fp32→bf16 cast + 写回 GM
     └──▶ AIV: 直接 return（`if ASCEND_IS_AIV return`）
```

### 2.4 用户视图

| 调用方式 | 说明 |
|---------|------|
| **ACLNN 调用** | 通过 aclnn 两段式接口直接调用 |
| **图模式调用** | 通过 GE IR 图引擎调用（op_graph 可选） |

**典型使用流程**：

```
ACLNN调用:
  aclnnMatmulBf16GetWorkspaceSize(x1, x2, y, &workspaceSize, &executor)
  → aclrtMalloc(workspace, workspaceSize)
  → aclnnMatmulBf16(workspace, workspaceSize, executor, stream)
```

---

## 3. 实现方案

### 3.1 模板划分总览

本算子使用 Blaze/tensor_api 纯 AIC 模板（`matmul_custom.cpp`），属于 Contraction 类算子。不同于传统 Vector 算子的 TilingKey 多模板实例化方式，Blaze 算子的 Kernel 侧通过**运行时模板参数**（LayoutB）区分转置配置，Tiling 侧通过 **SWAT Tiling 引擎**动态计算切分参数。

**模板参数定义**：

| 参数 | 类型 | 取值范围 | 说明 |
|-----|------|---------|------|
| LayoutB | Pattern Type | `NDExtLayoutPtn` / `DNExtLayoutPtn` | B 矩阵 GM Layout（transB=false→NDExt, transB=true→DNExt） |
| DispatchPolicy | Policy Tag | `MatmulMultiBlockPolicy<NO_FULL_LOAD_MODE>` | Dispatch 模式（当前仅 NO_FULL_LOAD） |
| BlockScheduler | Scheduler | `MatmulSwatScheduler<NO_FULL_LOAD_MODE>` | Serpentine 调度器 |
| AType | DataType | `bfloat16_t` | A 矩阵输入 dtype |
| BType | DataType | `bfloat16_t` | B 矩阵输入 dtype |
| CType | DataType | `bfloat16_t` | C 矩阵输出 dtype |

**模板划分表**：

| 模板 | 触发条件 | 模板参数 | 适用场景 |
|-----|---------|---------|---------|
| 模板一（DNExt，transB=true） | `transpose_b = true`（默认） | `LayoutB = DNExtLayoutPtn`, transA=false | B 列主序，host 落盘 (N, K) → device 视图 (K, N) |
| 模板二（NDExt，transB=false） | `transpose_b = false` | `LayoutB = NDExtLayoutPtn`, transA=false | B 行主序，host 落盘 (K, N) |

**运行时分支参数**（非模板实例化，由 TilingData 控制）：

| 分支参数 | 取值 | 影响 | 说明 |
|---------|------|------|------|
| `l0cDB` | 1 / 2 | L0C 同步机制 | `l0cDB=1` → `FINAL_ACCUMULATION` unitFlag + 硬件串行（默认）；`l0cDB=2` → `M_FIX/FIX_M` 三段显式握手（可选增强精度）。两套机制不能混用（§4.2 已显式说明） |
| `problemShape.b` | 1 / B≥1 | batch 维处理 | `b=1` → 2D GEMM；`b≥2` → 3D BMM。Blaze scheduler 通过 `problemShape.b` 区分，2D 与 3D 共用同一 Kernel 入口，scheduler 按 batch 维循环处理 |

> **当前版本**：transA 路径暂不支持（spec `transpose_a` 默认 false），launcher 中 `transA=true` 时 throw。未来扩展需增加 `LayoutA` 模板参数。

> **TilingKey 机制说明**：本算子为 Blaze/tensor_api 纯 Cube 算子，Kernel 入口通过 `<<<>>>` 直调启动，Tiling 参数通过 `MatmulTilingData` POD 结构体传递。不同于传统 registry-invoke 的 TilingKey 多编译实例化模式，Blaze 算子仅有 1 个 Kernel 入口（`matmul_bf16_arch35.cpp`），transB 分支在 host 侧 ACLNN 调用时通过 `if (transB)` 选择不同 LayoutB 实例化。

### 3.2 TilingData 结构体

**文件位置**：`op_kernel/arch35/matmul_bf16_tiling_data.h`（复用 Blaze `MatmulTilingData`）

```cpp
#pragma pack(push, 8)
struct alignas(8) MatmulBf16TilingData {
    uint32_t m{0};           // 问题规模 M
    uint32_t n{0};           // 问题规模 N
    uint32_t k{0};           // 问题规模 K
    uint32_t mL1{0};         // L1 M 方向窗口
    uint32_t nL1{0};         // L1 N 方向窗口
    uint32_t kL1{0};         // L1 K 方向窗口（= baseK × stepK）
    uint32_t baseM{0};       // L0 M 切分颗粒
    uint32_t baseN{0};       // L0 N 切分颗粒
    uint32_t baseK{0};       // L0 K 切分颗粒
    uint32_t mTailCnt{0};    // M 尾块 split 次数
    uint32_t nTailCnt{0};    // N 尾块 split 次数
    uint32_t mBaseTailSplitCnt{1}; // M 尾块 base split 数
    uint32_t nBaseTailSplitCnt{1}; // N 尾块 base split 数
    uint32_t mTailMain{0};   // M 尾块主块大小
    uint32_t nTailMain{0};   // N 尾块主块大小
    uint32_t usedCoreNum{0}; // 实际启动核数
    uint8_t  l1BufferNum{0}; // L1 缓冲级数（=2, 双缓冲）
    uint8_t  l0cDB{1};       // L0C ping-pong 级数（1 或 2）
};
#pragma pack(pop)
```

> **与 Blaze 模板 `MatmulTilingData` 的关系**：本算子直接复用 Blaze 模板的 `MatmulTilingData`，不新增 bias/scale 等字段。字段含义与 SWAT Tiling 引擎输出一致。

---

### 3.3 模板一：DNExt Layout（transB=true，默认路径）

#### 3.3.1 触发条件

- `transpose_b = true`（spec attributes 默认值）
- A 矩阵行主序（NDExtLayoutPtn），B 矩阵列主序（DNExtLayoutPtn）

#### 3.3.2 Host 侧 Tiling

**文件**: `op_host/arch35/matmul_bf16_tiling.cpp`

**核心流程**：

```cpp
// 1. 读取输入 shape
auto x1Desc = context->GetInputDesc(0);  // A: (M, K)
auto x2Desc = context->GetInputDesc(1);  // B: (K, N)
uint32_t M = x1Shape[-2];
uint32_t K = x1Shape[-1];
uint32_t N = x2Shape[-1];

// 2. 读取 transpose 属性（从 TilingData 或 op_def 属性传入）
bool transA = false;  // spec default
bool transB = true;   // spec default

// 3. SWAT Tiling 计算
MatmulBf16TilingData tilingData;
MatmulTilingSwat tilingEngine;  // NO_FULL_LOAD_MODE
tilingEngine.GetTilingData(M, N, K, tilingData);

// 4. 设置 BlockDim（= usedCoreNum，动态获取）
context->SetBlockDim(tilingData.usedCoreNum);

// 5. 写入 TilingData
auto tiling = context->GetTilingData<MatmulBf16TilingData>();
*tiling = tilingData;
```

**Tiling 算法（SWAT）**：

| 步骤 | 作用 | 说明 |
|------|------|------|
| `FormulateBasicBlock` | 以 256×256 起步，按核数做 M/N 轴分裂 | 得 `baseM/baseN` |
| `OptimizeEdgeBasicBlock` | 合并尾块，消除负载不均 | 尾块优化 |
| `CalcTailBasicBlock` | 尾块切分提高占核率 | 尾块 split |
| `CalL1Tiling` | 按 L1=512KB 反推 `kL1` | `(baseM+baseN)*kL1*2 ≤ 512KB/2` |
| `FormulateLoadBalanceBlock` | 256×256 不能填满核时重选参数 | 均衡调整 |

**L1 容量约束验证**：

```
NO_FULL_LOAD_MODE L1 假设:
  (baseM + baseN) × kL1 × sizeof(bfloat16_t) × 2 ≤ L1_SIZE / 2
  = (baseM + baseN) × kL1 × 2 × 2 ≤ 512KB / 2
  = (baseM + baseN) × kL1 × 4 ≤ 256KB = 262144 bytes
```

#### 3.3.3 Kernel 侧实现

**文件**: `op_kernel/matmul_bf16_arch35.cpp`

**Kernel 入口**：

```cpp
template <class LayoutB>
__global__ __aicore__ __cube__ void matmul_bf16(
    GM_ADDR dA, GM_ADDR dB, GM_ADDR dC,
    GM_ADDR workspace, GM_ADDR tiling)
{
    // AIV 直接返回
    if ASCEND_IS_AIV {
        return;
    }

    using AType = bfloat16_t;
    using BType = bfloat16_t;
    using CType = bfloat16_t;
    using layoutA = AscendC::Te::NDExtLayoutPtn;  // transA=false
    using layoutC = AscendC::Te::NDExtLayoutPtn;

    using BlockScheduler = MatmulSwatScheduler<NO_FULL_LOAD_MODE>;
    using DispatchPolicy = MatmulMultiBlockPolicy<NO_FULL_LOAD_MODE>;

    using BlockMmad = Block::BlockMmad<DispatchPolicy, AType, layoutA, BType, LayoutB, CType, layoutC>;
    using MatmulKernelImpl = Kernel::MatmulKernel<MatmulShape, BlockMmad, BlockScheduler>;

    // 解包 TilingData
    GET_TILING_DATA_WITH_STRUCT(MatmulBf16TilingData, tilingData, tiling);

    // 组装 Params（聚合初始化，字段顺序必须与声明一致）
    ProblemShape problemShape{tilingData.m, tilingData.n, tilingData.k, 1L};
    BlockMmadParams mmadParams{dA, dB, dC};
    L1Params l1Params{static_cast<uint64_t>(tilingData.kL1)};
    BlockSchedulerParams schedulerParams{
        tilingData.baseM, tilingData.baseN,
        tilingData.mTailCnt, tilingData.nTailCnt,
        tilingData.mBaseTailSplitCnt, tilingData.nBaseTailSplitCnt,
        tilingData.mTailMain, tilingData.nTailMain};
    MatmulTiling qbmmParams{
        tilingData.baseM, tilingData.baseN,
        tilingData.baseK, tilingData.l0cDB};
    Params params{problemShape, mmadParams, l1Params, schedulerParams, qbmmParams};

    MatmulKernelImpl kernel;
    kernel(params);
}
```

**Host 侧 Kernel 启动**（在 ACLNN L0 API 中）：

```cpp
// 根据 transB 选择 LayoutB 实例化
if (transB) {
    matmul_bf16<AscendC::Te::DNExtLayoutPtn>
        <<<tilingData.usedCoreNum, nullptr, stream>>>(dA, dB, dC, workspace, tiling);
} else {
    matmul_bf16<AscendC::Te::NDExtLayoutPtn>
        <<<tilingData.usedCoreNum, nullptr, stream>>>(dA, dB, dC, workspace, tiling);
}
```

#### 3.3.4 API 映射

本算子使用 Blaze/tensor_api 路径（`AscendC::Te` 命名空间），不使用传统 SIMD/MemBase AscendC API。

| 计算步骤 | tensor_api API | 参数签名 | 平台验证 | 约束说明 | 替代方案 |
|---------|---------------|---------|---------|---------|---------|
| GM→L1 (A) | `Copy(CopyGM2L1{}, dst_tensorAL1_NZ, src_gmBlockA_NDExt)` | `Copy(atom, dst, src)` — dst 在前 | ✅ DAV_3510 | dst=NZ, src=NDExt; Routing: `CopyGmToCbufMultiND2Nz` | - |
| GM→L1 (B) | `Copy(CopyGM2L1{}, dst_tensorBL1_ZN, src_gmBlockB_DNExt)` | `Copy(atom, dst, src)` | ✅ DAV_3510 | dst=ZN, src=DNExt (transB=true); Routing: `CopyGmToCbufMultiDN2Zn` | transB=false 时 src=NDExt → dst=ZN, Routing: `CopyGmToCbufMultiND2Zn` |
| L1→L0A | `Copy(MakeCopy(CopyL12L0A{}), dst_tensorAL0, src_tensorAL1)` | `.with(LoadDataTrait{transposed=false})` — transA=false | ✅ DAV_3510 | NZ→NZ, CopyMode=NORMAL; Routing: `LoadDataL12L0ANZ2NZ3510` | transA=true 时 LoadDataTrait{true} → ZN→NZ |
| L1→L0B | `Copy(MakeCopy(CopyL12L0B{}), dst_tensorBL0, src_tensorBL1)` | 默认 trait（`transposed=false`），无 `.with()` — B L1 恒为 ZN | ✅ DAV_3510 | ZN→ZN, CopyMode=NORMAL; Routing: `LoadDataL12L0BZN2ZN3510` | GM→L1 路由（DNExt→ZN / NDExt→ZN）已完成格式转换，L1→L0B 层无需额外 transpose |
| MMAD 累加 | `Mmad(MmadAtom<MmadTraits<MmadOperation>>{}.with(params), dst_L0C, src_A_L0A, src_B_L0B)` | `MmadParams{curM, curN, baseK, unitFlag, cmatrixInitVal}` | ✅ DAV_3510 | L0CType=float; cmatrixInitVal 首拍=true, 后续=false; unitFlag=FINAL_ACCUMULATION(3) | - |
| L0C→GM (Fixpipe) | `Copy(MakeCopy(CopyL0C2GM{}), dst_gmC, src_L0C, FixpipeParams{unitFlag=FINAL_ACCUMULATION})` | `Copy(atom, dst, src, fixpipeParams)` | ✅ DAV_3510 | fp32→bf16 cast 随路完成; BLOCK_CUBE_L0C=16 (恒为16) | - |

#### 3.3.5 API 验证记录

| API 名称 | 官方文档路径 | 通配符搜索结果 | 验证状态 | 备注 |
|---------|-------------|---------------|---------|------|
| CopyGM2L1 | `tensor_api_user_guide.md` §2.4 / `matmul_pattern.md` §2 | Routing 表确认: NDExt→NZ / DNExt→ZN 均在 DAV_3510 合法组合中 | ✅ 已验证 | bf16 A→NZ(B0) / B→ZN(transB=true) 组合已确认 |
| CopyL12L0A | `tensor_api_user_guide.md` §2.4 / §3.2 | NZ→NZ (transposed=false) 在 Routing 表 | ✅ 已验证 | transA=false 路径已确认 |
| CopyL12L0B | `tensor_api_user_guide.md` §2.4 / §3.2 | ZN→ZN NORMAL (transposed=false) 在 Routing 表 → `LoadDataL12L0BZN2ZN3510` | ✅ 已验证 | B L1 恒为 ZN，L1→L0B 均为 ZN→ZN NORMAL；GM→L1 路由已完成格式转换，无需额外 transpose |
| Mmad | `tensor_api_user_guide.md` §2.5 / §3.4 | L0A→L0B→L0C(bias=INVALID) 在 DAV_3510 MMAD Routing 表 | ✅ 已验证 | 不带 bias 路径 `Mmad3510` 已确认 |
| CopyL0C2GM | `tensor_api_user_guide.md` §2.4 / §3.3 | L0C→GM 在 DAV_3510 合法组合 | ✅ 已验证 | Fixpipe fp32→bf16 cast 随路完成 |
| MakeMemPtr | `tensor_api_user_guide.md` §2.1 | Location::GM/L1/L0A/L0B/L0C 均在 DAV_3510 定义 | ✅ 已验证 | offset 参数为字节偏移 |
| MakeFrameLayout | `tensor_api_user_guide.md` §2.2 | NDExt/DNExt/NZ/ZN Pattern 在 DAV_3510 合法谱系 | ✅ 已验证 | bf16 C0=16; BLOCK_CUBE_L0C=16 (恒为16) |

**验证检查清单**：
- [x] 已用通配符搜索 API 所有变体文件
- [x] 已确认 API 在目标芯片架构（DAV_3510）上可用
- [x] 已确认 API 支持所需的数据类型（bfloat16 / float32 L0C）
- [x] 已确认参数签名与官方文档一致
- [x] 已确认 offset/对齐等约束条件（字节偏移、BLOCK_CUBE_L0C=16）
- [x] 如 API 不可用，已确定替代方案（无需替代）

#### 3.3.6 数据流设计

```
四层抽象数据流：

Launcher (matmul_bf16_arch35.cpp)
    │  组装 Params → 启动 <<<usedCoreNum>>>
    ▼
MatmulKernel (matmul_kernel.h)
    │  构造 GM Tensor (NDExt/DNExt) → BlockScheduler 循环取出 (mPos, nPos)
    │  Slice gmA/gmB/gmC → 传给 BlockMmad
    ▼
BlockMmad (matmul_block_mmad.h, NO_FULL_LOAD 特化)
    │  三级 ping-pong 流水驱动：
    │  ┌── L1 双缓冲 (MTE1↔MTE2) ────────────────────────────┐
    │  │  iter0 (K-L1 外层循环):                               │
    │  │    WaitFlag<MTE1_MTE2>(l1BufId)                       │
    │  │    CopyGM2L1: gmBlockA → tensorAL1_NZ                 │
    │  │    CopyGM2L1: gmBlockB → tensorBL1_ZN                 │
    │  │    SetFlag<MTE2_MTE1>(l1BufId)                        │
    │  │                                                        │
    │  │  iter1 (K-L0 内层循环):                               │
    │  │    WaitFlag<MTE2_MTE1>(l1BufId)                       │
    │  │    CopyL12L0A: tensorAL1_NZ → tensorAL0_NZ             │
    │  │    CopyL12L0B: tensorBL1_ZN → tensorBL0_ZN             │
    │  │    SetFlag<MTE1_M>(l0BufId)                           │
    │  │                                                        │
    │  │    WaitFlag<MTE1_M>(l0BufId)                           │
    │  │    cmatrixInitVal = (iter0==0 && iter1==0)             │
    │  │    Mmad: tensorAL0 × tensorBL0 → tensorL0C_fp32        │
    │  │    SetFlag<M_MTE1>(l0BufId)                           │
    │  │                                                        │
    │  │    // 末次 K 迭代: Fixpipe 写回                        │
    │  │    CopyL0C2GM: gmBlockC ← tensorL0C + FixpipeParams   │
    │  └────────────────────────────────────────────────────────┘
    ▼
tensor_api (Mmad/CopyGM2L1/CopyL12L0A/B/CopyL0C2GM)
    硬件指令级执行
```

**cmatrixInitVal 时序**：

| 场景 | 首拍 | 后续 K 迭代 | 末次 unitFlag |
|------|------|------------|--------------|
| 纯AIC 单 tile | `(iter0==0 && iter1==0)` → true | false（累加） | `FINAL_ACCUMULATION = 3` |
| 纯AIC 多 tile | 每个 tile 首拍 → true | false | `FINAL_ACCUMULATION = 3` |

#### 3.3.7 内存管理

**Cube 内存层次（DAV_3510）**：

| 内存区域 | 大小 | 用途 | 说明 |
|---------|------|------|------|
| **L1 Cache** | 512 KB | A/B 滚动窗口双缓冲 | `(baseM+baseN)×kL1×2×2 ≤ 256KB`（NO_FULL_LOAD 半区） |
| **L0A** | 64 KB | A 分块 MMAD 输入 | `baseM × baseK × 2 ≤ 64KB` |
| **L0B** | 64 KB | B 分块 MMAD 输入 | `baseK × baseN × 2 ≤ 64KB` |
| **L0C** | 256 KB | fp32 累加结果 | `baseM × baseN × 4 × l0cDB ≤ 256KB` |
| **BT (Bias Table)** | 4 KB | Bias 存储 | 本算子无 bias，不使用 |
| **UB** | 248 KB | Vector 工作区 | 纯 AIC 算子不使用 UB |
| **GM** | - | 输入/输出 + workspace | aclrtMalloc 分配 |

**L1 双缓冲偏移计算**：

```
l1BufferAOffset_ = 0                                      // A 半区 0
l1BufferBOffset_ = baseM × kL1 × sizeof(bfloat16_t)       // B 半区 0紧跟 A
l1BufferAOffset1_ = TOTAL_L1_SIZE / 2                      // A 半区 1（L1 下半区起始）
l1BufferBOffset1_ = l1BufferAOffset1_ + baseM × kL1 × 2   // B 半区 1 紧跟 A 半区 1

// [PITFALL] MakeMemPtr<L1, T>(offset) 的 offset 是字节偏移
// 必须乘 sizeof(T)，漏乘 → ping-pong 半区物理重叠
```

**L0C ping-pong 偏移**：

```
// l0cDB=1: 单缓冲，无需半区偏移
// l0cDB=2: 双缓冲
HALF_L0C_SIZE = L0C_SIZE / DOUBLE_BUFFER_COUNT  // 256KB / 2 = 128KB
// [PITFALL] HALF_L0C_SIZE 不能再除 sizeof(L0CType)
// L0C 半区偏移单位是字节，不是元素
```

#### 3.3.8 UB 容量验证

> 纯 AIC `__cube__` 算子不使用 UB，AIV 直接 `return`。UB 容量验证不适用于本算子。

**Cube 内存验证**：

| 内存区域 | 验证公式 | 验证结果 |
|---------|---------|---------|
| L1 半区 | `(baseM + baseN) × kL1 × sizeof(bf16) × L1_BUFFER_NUM ≤ L1_SIZE / 2` | SWAT Tiling 引擎自动保证 ✅ |
| L0A | `baseM × baseK × sizeof(bf16) ≤ 64KB` | `baseK ≤ 256` (L0 约束) ✅ |
| L0B | `baseK × baseN × sizeof(bf16) ≤ 64KB` | 同 L0A ✅ |
| L0C | `baseM × baseN × sizeof(float) × l0cDB ≤ 256KB` | SWAT 自动保证 ✅ |

---

### 3.4 模板二：NDExt Layout（transB=false）

#### 3.4.1 触发条件

- `transpose_b = false`
- A 矩阵行主序（NDExtLayoutPtn），B 矩阵行主序（NDExtLayoutPtn）

#### 3.4.2 Host 侧 Tiling

与模板一相同，使用 `MatmulTilingSwat`。唯一差异：host 侧根据 `transB=false` 选择 `NDExtLayoutPtn` 实例化 Kernel。

#### 3.4.3 Kernel 侧实现

与模板一共享同一 Kernel 入口 `matmul_bf16<LayoutB>`，仅 `LayoutB = NDExtLayoutPtn`。

**Layout 映射差异**：

| LayoutB | transB | B GM Layout | B L1 Layout | B L0 Layout | CopyL12L0B Trait |
|---------|--------|-------------|-------------|-------------|------------------|
| DNExtLayoutPtn | true | DNExt (列主序) | ZN | ZN | 默认 trait（transposed=false），无 `.with()` |
| NDExtLayoutPtn | false | NDExt (行主序) | ZN | ZN | 默认 trait（transposed=false），无 `.with()` |

> **关键**：B L1 Layout 不随 GM Layout 或 transB 值变化——B L1 始终为 ZN（Cube 硬件要求 `MakeLayoutBL1 = FrameLayoutFormat<ZNLayoutPtn>`），B L0 始终为 ZN。无论 transB 值，L1→L0B 均为 ZN→ZN NORMAL（默认 LoadDataTrait transposed=false，无需显式 `.with()`）。`TagToTrans<LayoutB>` 在 `layout_utils.h` 自动派生 transB 仅用于 GM→L1 Routing 选择：DNExt→`CopyGmToCbufMultiDN2Zn`（列主序→ZN 转换），NDExt→`CopyGmToCbufMultiND2Zn`（行主序→ZN 转换）。GM→L1 路由已完成格式转换，L1→L0B 层无需额外 transpose。

#### 3.4.4 API 映射

| 计算步骤 | API | 与模板一的差异 |
|---------|-----|--------------|
| GM→L1 (B) | `Copy(CopyGM2L1{}, dst_tensorBL1_ZN, src_gmBlockB_NDExt)` | src=NDExt (行主序) → dst=ZN; Routing: `CopyGmToCbufMultiND2Zn`（行主序→ZN 转换在此完成） |
| L1→L0B | `Copy(MakeCopy(CopyL12L0B{}), dst_tensorBL0, src_tensorBL1)` | B L1 恒为 ZN → ZN→ZN NORMAL（默认 trait，无 `.with()`）；Routing: `LoadDataL12L0BZN2ZN3510` |

其余步骤与模板一完全相同。

#### 3.4.5 数据流设计

与模板一相同，仅 B 侧 GM→L1 和 L1→L0B 的 Routing 路径不同。

#### 3.4.6 内存管理

与模板一完全相同（L1/L0/L0C 布局不变）。

---

## 4. 性能优化

### 4.1 并行策略

**多核切分**：
- M×N 二维 Serpentine 遍历（BlockScheduler）
- 核数通过 `GetBlockDim()` 动态获取（禁止硬编码）
- `mCoreNum_ = min(WINDOW_LEN=4, mCnt_)`
- 蛇形遍历：偶数行 N 正向，奇数行 N 反向，相邻行复用 B 侧 L1

**K 轴核内累加**：
- K 轴不参与核间切分
- L1 滚动深度：`kL1 = baseK × stepK`，按 L1 容量反推
- L0 子循环：`baseK` 颗粒度 MMAD，首拍清零 L0C，后续累加

### 4.2 流水线设计

**三级 ping-pong 流水**：

| 级别 | Buffer 数 | 事件类型 | 切换变量 |
|------|----------|---------|---------|
| L1 | `L1_BUFFER_NUM = 2` | `MTE1↔MTE2` | `abL1LoopCnt_ & L1_BUFFER_MASK` |
| L0A/L0B | 2（隐式 ping-pong） | `M↔MTE1` | `l0PingPong_ & 0x1` |
| L0C | `l0cDB ∈ {1, 2}` | Fixpipe 内部 | `l0cPingPong_ & 1` |

**关键时序约束**：
- `cmatrixInitVal = (iter0==0 && iter1==0)`：首拍清零 L0C，后续累加
- 末次 K 迭代 `unitFlag = FINAL_ACCUMULATION = 3`
- L0C ping-pong 两套同步机制不能混用：
  - `l0cDB=1` → `FINAL_ACCUMULATION` unitFlag + 硬件串行
  - `l0cDB=2` → `M_FIX/FIX_M` 三段显式握手

**未来优化方向**：
- A_FULL_LOAD_MODE（A 驸留 L1 跨 N-tile 复用）：适用 `Align(m,16)·Align(k,16)·2 ≤ ~256KB` 且 `N ≫ M`，3 行 diff 切换
- L1 stage 4（`L1_BUFFER_NUM=4`）：提升 MTE2/CUBE overlap，需重算 L1 偏移 + 缩小 kL1

---

## 5. 风险评估

### 5.1 API 风险

| 风险项 | 严重度 | 说明 | 缓解措施 |
|--------|--------|------|---------|
| ops-tensor beta 版本 | MED | ops-tensor 为 CANN 9.0.0-beta.2 版本，API 可能变化 | 锁定版本；关注官方更新；spec lifecycle=experimental |
| DAV_3510 架构限定 | LOW | tensor_api Routing 表仅对 DAV_3510 有有效特化 | 需求明确仅支持 Ascend950；不作为问题 |
| transA 路径未实现 | LOW | 当前仅 transA=false，launcher 中 throw | 需求明确 transA=false 为默认；扩展时增加 LayoutA 模板参数 |

### 5.2 精度风险

| 风险项 | 严重度 | 说明 | 缓解措施 |
|--------|--------|------|---------|
| bf16 累加精度退化 | LOW | 大 K (>2K) 场景 bf16 误差可能累积 | fp32 L0C 累加已规避；可启用 `l0cDB=2` 增强精度 |
| BLOCK_CUBE_L0C 推导错误 | MED | 错写成 `32/sizeof(L0CType)` → 每个 tile 仅前 16 列正确 | **恒硬编码 = 16**（DAV_3510 特性） |
| L0C ping-pong 半区重叠 | MED | `HALF_L0C_SIZE` 多除 `sizeof(L0CType)` → 多 tile FAIL | `HALF_L0C_SIZE = L0C_SIZE / 2`，不能再除 sizeof |
| cmatrixInitVal 时序错误 | MED | 首拍未置 true → Fixpipe 写回全 0 | 公式 `(iter0==0 && iter1==0)` → true |

### 5.3 应对措施

- 所有 PITFALL 在代码中用 `[PITFALL]` 注释标记，便于审查
- `BLOCK_CUBE_L0C` 恒为 16，禁止推导
- `MakeMemPtr<L1, T>(offset)` offset 必须是字节偏移，乘 `sizeof(T)`
- `HALF_L0C_SIZE` 不能除 `sizeof(L0CType)`
- 单 tile 32×32×32 先验证计算逻辑，多 tile 256×256×256 再验证同步/流水

### 5.4 边界条件与极端输入处理策略

> 逐条承接 spec.yaml `boundary_conditions[0-5]` 和 `extreme_inputs[0-2]`，明确 host 侧校验逻辑（报错/throw）和 kernel 侧行为（自然传播/硬件保证）。

#### boundary_conditions 逐条处理

| spec case | host 侧处理 | kernel 侧行为 | ST 验证 |
|-----------|-------------|--------------|---------|
| boundary[0]: K 维不匹配 → 报错 | `aclnnMatmulBf16GetWorkspaceSize()` 中校验 `x1.shape[-1] == x2.shape[-2]`，不匹配 → return ACLNN_ERROR_SHAPE_MISMATCH | 无需进入 kernel | spec `machine_check: raises_error, error_type: shape_mismatch` |
| boundary[1]: K=0 空内积 → 报错 | `aclnnMatmulBf16GetWorkspaceSize()` 中校验 M/N/K ≥ 16，K=0 → return ACLNN_ERROR_SHAPE_MISMATCH | 无需进入 kernel | spec `machine_check: raises_error, error_type: shape_mismatch` |
| boundary[2]: rank=2 标准 GEMM | 默认路径，无需特殊处理 | 2D (M,K)×(K,N) → `problemShape.b = 1`，Blaze scheduler 正常执行 | spec `machine_check: matches_oracle` |
| boundary[3]: rank=3 batch matmul | host 侧校验 `x1.shape[0] == x2.shape[0]`（batch 维相等） | 3D (B,M,K)×(B,K,N) → `problemShape.b = B`，Blaze scheduler 按 batch 维循环 | spec `machine_check: matches_oracle` |
| boundary[4]: batch 维不匹配 → 报错 | `aclnnMatmulBf16GetWorkspaceSize()` 中校验 `x1.shape[0] == x2.shape[0]`（当 rank≥3），不匹配 → return ACLNN_ERROR_SHAPE_MISMATCH | 无需进入 kernel | spec `machine_check: raises_error, error_type: shape_mismatch` |
| boundary[5]: M/N < 16 → 报错 | `aclnnMatmulBf16GetWorkspaceSize()` 中校验 M ≥ 16 且 N ≥ 16，不满足 → return ACLNN_ERROR_SHAPE_MISMATCH | 无需进入 kernel | spec `machine_check: raises_error, error_type: shape_mismatch` |

#### extreme_inputs 逐条处理

| spec case | host 侧处理 | kernel 侧行为 | ST 验证 |
|-----------|-------------|--------------|---------|
| extreme[0]: 含 NaN → produces_nan | host 不拦截 NaN（不增加运行时开销） | 硬件 MMAD NaN 自然传播：输入含 NaN → 输出对应位置 NaN（IEEE 754 语义），无需特殊路径 | spec `machine_check: produces_nan, scope: "整张量"` |
| extreme[1]: 全零 → zero_propagation | host 不拦截全零 | 硬件保证：A=0 或 B=0 → MMAD 累加结果=0 → Fixpipe 输出 bf16=0，满足 `zero_propagation` invariant | spec `machine_check: matches_invariant, name: zero_propagation` |
| extreme[2]: 大 K + bf16 → fp32 accumulator 验证 | host 不拦截 | L0C fp32 累加保证精度：大 K (4096) 场景 bf16 误差不退化；可选 `l0cDB=2` 增强精度 | spec `machine_check: matches_oracle` |

#### 精度容差说明

| 度量 | 值 | 来源 | 说明 |
|------|------|------|------|
| 逐元素 rtol | 2e-2 (2%) | spec `numerical_tolerance.per_dtype.bf16.rtol` | 社区标准，逐元素最大相对容差，metric=max_relative |
| 逐元素 atol | 2e-2 (2%) | spec `numerical_tolerance.per_dtype.bf16.atol` | 社区标准，逐元素最大绝对容差 |
| 整体 MARE | 0.0781 (7.81%) | REQUIREMENTS §4.4 | 整体最大相对误差阈值（10 × Threshold），度量层级高于逐元素 rtol |
| 整体 MERE | 0.00781 (0.781%) | REQUIREMENTS §4.4 | 整体平均相对误差阈值（Threshold） |
| Blaze 实测 | ≈0.002 | Blaze 模板验证 | 实测 max relative diff ≈ 0.002，远低于容差上限 |

> **兼容性说明**：逐元素 rtol 2%（spec） < 整体 MARE 7.81%（REQUIREMENTS），逐元素标准更严格，二者兼容。

---

## 6. 交付件清单

| 交付件 | 路径 | 说明 |
|--------|------|------|
| 算子定义 | `op_host/matmul_bf16_def.cpp` | 2输入1输出+transpose属性 |
| Shape 推导 | `op_host/matmul_bf16_infershape.cpp` | C shape = (M, N) 或 (B, M, N) |
| Tiling | `op_host/arch35/matmul_bf16_tiling.cpp/h` | SWAT Tiling 引擎 |
| TilingData | `op_kernel/arch35/matmul_bf16_tiling_data.h` | POD 结构体 |
| TilingKey | `op_kernel/arch35/matmul_bf16_tiling_key.h` | 空或单 key（Blaze 不依赖多 key） |
| Kernel | `op_kernel/matmul_bf16_arch35.cpp` | 纯 AIC `__cube__` 入口 |
| Blaze 共享代码 | `op_kernel/arch35/include/` | BlockMmad/Scheduler/Tiling/Layout/Utils |
| L0 API | `op_api/matmul_bf16.cpp/h` | 算子内部实现 |
| L2 API | `op_api/aclnn_matmul_bf16.cpp/h` | ACLNN 两段式接口 |
| 图模式（可选） | `op_graph/matmul_bf16_proto.h` | IR 算子原型 |
| 调用示例 | `examples/test_aclnn_matmul_bf16.cpp` | ACLNN 调用示例 |
| CMakeLists | `CMakeLists.txt` | 构建配置 |
| build.sh | `build.sh` | 编译部署脚本 |
| 测试 | `tests/ut/` + `tests/st/` | UT + ST |

---

## 7. 迭代规划

| 迭代 | 目标 | 代码开发 | UT开发 | ST用例 |
|------|------|---------|--------|-------|
| 迭代一 | 骨架搭建：单 dtype(bf16) + transB=true | Blaze 模板复制 + [MODIFY] N1/N2/N3 改造 + ACLNN 骨架 | 核心路径用例（Tiling 基本验证） | L0标准用例（256×256×256 bf16 + transB=true） |
| 迭代二 | transB 分支覆盖 | 增加 transB=false 实例化路径 + 多 shape Tiling 验证 | Tiling 分支覆盖 | 多 shape 用例（小/中/大 + 非对齐 + transB=false） |
| 迭代三 | 规格完整 | 全 boundary case 处理 + 精度验证 | 全覆盖用例 | 全 boundary（NaN/全零/大K/K不匹配/M<16） |

---

## 8. spec.yaml 一致性映射

> **必须**：逐项列出 spec-owned 字段在设计中的承接位置，确保 DESIGN 不引入与 spec 不一致的字段。

| spec.yaml 字段 | DESIGN 承接位置 | 一致性说明 |
|----------------|----------------|-----------|
| `op.category = contraction` | §1.1 基本信息（算子类别=Contraction） | ✓ 一致 |
| `op.paradigms = [Contraction]` | §1.1 基本信息（算子范式=Cube 纯 AIC） | ✓ 一致，Cube 为实现路径术语，Contraction 为范式注册表标准术语 |
| `op.platform_constraints.supported_chips = [Ascend950PR, Ascend950DT]` | §1.1 基本信息（目标芯片=Ascend950PR/Ascend950DT） | ✓ 一致 |
| `inputs[0].name=x1, dtype_set=[bfloat16], rank_range=[2,8], layout=ND` | §1.3 数学公式（A: (M,K) BF16 ND） + §3.3.4 API映射 | ✓ 一致；当前仅支持 2D/3D（见 SPEC_REVIEW OBS-1） |
| `inputs[1].name=x2, dtype_set=[bfloat16], rank_range=[2,8], layout=ND` | §1.3 数学公式（B: (K,N) BF16 DN/ND） + §3.3.4 API映射 | ✓ 一致 |
| `attributes[0].name=transpose_a, default=false` | §3.1 模板划分（transA=false 锁定） | ✓ 一致，当前未实现 transA=true |
| `attributes[1].name=transpose_b, default=true` | §3.1 模板划分（transB=true 默认 DNExt） | ✓ 一致 |
| `outputs[0].name=y, shape_rule=numpy_expr, dtype_rule=y.dtype=x1.dtype` | §1.3 数学公式（C: (M,N) BF16 ND） + §2.3 运行视图 | ✓ 一致 |
| `dtype_policy.supported_combinations = [{x1:bf16, x2:bf16} → {y:bf16}]` | §1.1 基本信息（支持数据类型=bfloat16） + §3.3.3 Kernel AType/BType/CType | ✓ 一致，仅 bf16 单组合 |
| `dtype_policy.accumulator_dtype = float32` | §1.1 基本信息（L0C累加=float32） + §3.3.7 内存管理（L0C fp32） | ✓ 一致 |
| `broadcast.kind=explicit, rules=[no_broadcast trailing/leading]` | §1.3 数学公式（不支持广播） + §5.3 约束 | ✓ 一致，严格要求 K 维匹配 |
| `math_semantics.formula = y = np.matmul(x1, x2)` | §1.3 数学公式（C = A × B） | ✓ 一致 |
| `math_semantics.reference_oracle = torch.matmul, bf16` | §1.2 算子功能（对标 torch.matmul bf16） + PLAN.md 迭代三精度验证 | ✓ 一致 |
| `math_semantics.invariants[0].zero_propagation` | §5.2 精度风险（全零验证） + ST 测试 | ✓ 一致 |
| `numerical_stability.techniques.fp32_accumulator` | §1.1 基本信息 + §3.3.7 内存管理（L0C fp32 累加） | ✓ 一致 |
| `numerical_tolerance.per_dtype.bf16 = {rtol:2e-2, atol:2e-2}` | §5.4 精度容差 + ST 精度验证标准 | ✓ 一致；spec rtol=2e-2 为逐元素最大相对容差（社区标准，metric=max_relative），MARE=0.0781 为 REQUIREMENTS 整体最大相对误差阈值；二者度量层级不同但兼容（逐元素 rtol 2% < 整体 MARE 7.81%，逐元素标准更严格） |
| `boundary_conditions[0-5]` | §5.4 边界条件与极端输入处理策略（逐条承接） | ✓ 一致；逐条处理策略见 §5.4 |
| `extreme_inputs[0-2]`（NaN/全零/大K） | §5.4 边界条件与极端输入处理策略（逐条承接） | ✓ 一致；逐条处理策略见 §5.4 |
| `determinism.required=true, accumulation_order=sequential` | §1.1 基本信息 + §4.1 并行策略（K维顺序累加） | ✓ 一致；纯 AIC 单核内 K 维顺序累加，多核 Serpentine 独立 tile |

---

## 9. 需求追溯

| REQUIREMENTS 章节 | DESIGN 承接位置 | 说明 |
|-------------------|----------------|------|
| §1 需求背景 | §1.2 算子功能 | Blaze/tensor_api Cube 路径 + BF16 only |
| §2 运行环境 | §1.1 基本信息（芯片/架构） + §3.3.7 内存管理 | DAV_3510 硬件参数 |
| §3 调用方式 | §2.4 用户视图 | ACLNN + GE IR |
| §4 算子规格 | §1.3 数学公式 + §3.1 模板划分 | BF16 dtype + shape 推导 |
| §5 ACLNN API | §2.1 逻辑视图 + op_api 实现 | 两段式接口 |
| §6 GE IR | §2.2 开发视图（op_graph 可选） | transA/transB 属性 |
| §7 性能要求 | §4 性能优化 | Serpentine + ping-pong 流水 |
| §8 约束与要求 | §3.3.7 内存管理 + §5 风险评估 | L1/L0 约束 + cmatrixInitVal + 确定性 |