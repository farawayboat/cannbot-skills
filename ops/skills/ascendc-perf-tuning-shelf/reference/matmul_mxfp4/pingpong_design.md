# matmul_mxfp4 Pingpong 双缓冲优化设计

> 参考实现来源：`cann-samples/Samples/2_Performance/matmul_story/matmul_tutorials/1_pingpong/`

## 1. 优化目标

将 matmul_mxfp4 算子从**串行执行**（GM→L1→L0→CUBE→L0C→GM 逐步等待）改为**三级流水并行**，通过 L1 和 L0 的 pingpong 双缓冲，使搬运和计算重叠执行，预期 case 总时间缩短至原来的 50%–60%。

## 2. 架构概览

### 2.1 存储层级与数据流

```
GM (Global Memory)
  │
  │ MTE2 (GM → L1)
  ▼
L1 Buffer [A_ping | A_pong | B_ping | B_pong | scaleA_ping | scaleA_pong | scaleB_ping | scaleB_pong]
  │
  │ MTE1 (L1 → L0A/L0B)
  ▼
L0A / L0B Buffer [half_0 | half_1]  ← L0 也做 pingpong
  │
  │ CUBE (L0A × L0B → L0C)
  ▼
L0C Buffer
  │
  │ FIXP + MTE3 (L0C → GM)
  ▼
GM (Output)
```

### 2.2 双缓冲原理

**L1 层级**：将 L1 空间分为 2 份（ping/pong），MTE2 搬下一轮数据到 L1[next] 的同时，MTE1 从 L1[cur] 搬数据到 L0。

**L0 层级**：将 L0A/L0B 空间各分为 2 份（half_0/half_1），MTE1 搬下一轮数据到 L0[next] 的同时，CUBE 处理 L0[cur]。

### 2.3 事件同步模型

| 事件类型 | 含义 | 用途 |
|---------|------|------|
| `MTE1_MTE2` | MTE1 完成 → 允许 MTE2 覆写 | L1 buffer 释放控制 |
| `MTE2_MTE1` | MTE2 完成 → 允许 MTE1 读取 | L1 数据就绪通知 |
| `M_MTE1` | CUBE 完成 → 允许 MTE1 覆写 | L0 buffer 释放控制 |
| `MTE1_M` | MTE1 完成 → 允许 CUBE 计算 | L0 数据就绪通知 |
| `M_FIX` | CUBE 完成 → 允许 FIXP 输出 | L0C 数据就绪 |
| `FIX_M` | FIXP 完成 → 允许下一轮 CUBE | L0C buffer 释放 |

## 3. 关键参数配置

```cpp
constexpr uint32_t BASE_M = 256;      // L0 tile M 维度
constexpr uint32_t BASE_N = 256;      // L0 tile N 维度
constexpr uint32_t BASE_K = 256;      // L0 tile K 维度
constexpr uint32_t PINGPONG_NUM = 2;  // L1 双缓冲数量
constexpr uint32_t L1_BUFFER_NUM = 3; // L1 中 K 维度展开倍数

// L1 参数
params.l1Params.kL1 = BASE_K * L1_BUFFER_NUM;       // L1 中单个 buffer 的 K 大小 = 768
params.l1Params.scaleKL1 = BASE_K * L1_BUFFER_NUM;   // Scale 的 K 大小
params.l1Params.l1BufNum = PINGPONG_NUM;              // pingpong 数量 = 2
```

### 3.1 L1 内存布局

```
L1 地址空间:
[A_ping][A_pong][B_ping][B_pong][scaleA_ping][scaleA_pong][scaleB_ping][scaleB_pong]

偏移计算:
l1BufferAOffset_[0] = 0                                    // A_ping
l1BufferAOffset_[1] = aL1OneBuffer_                        // A_pong
l1BufferBOffset_[0] = aL1OneBuffer_ * 2                    // B_ping
l1BufferBOffset_[1] = aL1OneBuffer_ * 2 + bL1OneBuffer_    // B_pong
scaleBase = aL1OneBuffer_ * 2 + bL1OneBuffer_ * 2          // Scale 区起始
```

### 3.2 L0 Pingpong 索引

```cpp
uint64_t l0Offset = HALF_L0_SIZE * (l0PingPong_ & 0x1);   // 交替使用 L0 两半
l0PingPong_++;                                              // 每次 L0 迭代后切换
```

## 4. 核心计算循环

### 4.1 外层循环（K 维度 L1 级别）

```
for iter0 = 0 to kL1Iter_:     // K 维度按 kL1 切分
    l1BufId = abL1LoopCnt_ & 1  // L1 pingpong 索引

    // 1) Scale 搬运 (按 scaleKL1/kL1 频率刷新)
    if iter0 % (scaleKL1/kL1) == 0:
        WaitFlag<MTE1_MTE2>(SCALE_FLAG + scaleL1BufId)
        CopyScaleGM2L1(scaleA, scaleB)

    // 2) A/B 数据搬运 GM → L1
    WaitFlag<MTE1_MTE2>(l1BufId)    // 等待上一轮 MTE1 用完该 buffer
    CopyGM2L1(A → L1[l1BufId], B → L1[l1BufId])
    SetFlag<MTE2_MTE1>(l1BufId)     // 通知 MTE1 数据就绪
    WaitFlag<MTE2_MTE1>(l1BufId)

    // 3) 内层循环：L0 级别迭代
    for iter1 = 0 to kL0Iter:
        l0Offset = HALF_L0_SIZE * (l0PingPong_ & 1)
        WaitFlag<M_MTE1>(l0PingPong_ & 1)   // 等待 CUBE 用完 L0

        CopyL12L0(A_L1 → L0A[l0Offset])
        CopyL12L0(B_L1 → L0B[l0Offset])
        CopyL12L0(scaleA_L1 → L0A_scale)
        CopyL12L0(scaleB_L1 → L0B_scale)

        SetFlag<MTE1_M>(l0PingPong_ & 1)    // 通知 CUBE 数据就绪
        WaitFlag<MTE1_M>(l0PingPong_ & 1)

        MMAD(L0C, L0A, L0B)                 // CUBE 矩阵乘

        SetFlag<M_MTE1>(l0PingPong_ & 1)    // 通知 MTE1 可覆写 L0
        l0PingPong_++

    // 4) 释放 L1 buffer
    SetFlag<MTE1_MTE2>(l1BufId)
    abL1LoopCnt_++

// 5) 输出
SetFlag<M_FIX>(0); WaitFlag<M_FIX>(0)
CopyL0C2GM(gmC, tensorL0C)                   // FIXP 输出
SetFlag<FIX_M>(0); WaitFlag<FIX_M>(0)
```

### 4.2 流水并行示意

```
时间线 →
─────────────────────────────────────────────────────
MTE2:  [搬 A/B iter0 → L1_ping]  [搬 A/B iter1 → L1_pong]  [搬 iter2 → L1_ping] ...
MTE1:        [搬 L1_ping → L0_half0]  [搬 L1_ping → L0_half1]  [搬 L1_pong → L0_half0] ...
CUBE:              [计算 L0_half0]         [计算 L0_half1]           [计算 L0_half0] ...
FIXP:                                                                       [输出] ...
```

## 5. 代码文件结构

```
1_pingpong/
├── CMakeLists.txt                                    # 编译配置
├── matmul_tutorial_mxfp4_pingpong.cpp                # Host 主函数（ACL 初始化 + Kernel 启动）
└── include/
    ├── kernel/
    │   └── quant_matmul_mx_kernel_impl_base.h        # Kernel 入口：配置参数、调用 BlockScheduler + BlockMmad
    ├── block/
    │   ├── block_mmad_mx_base.h                      # 核心：L1/L0 pingpong 循环、事件同步、MMAD 调用
    │   ├── block_scheduler_mx_base.h                 # 多核调度：列主序 Block 分配
    │   └── block_scheduler_utils.h                   # 调度辅助
    ├── tile/
    │   ├── tile_mmad_mx.h                            # MMAD 操作封装
    │   ├── copy_scale_gm_to_l1.h                     # Scale GM→L1 搬运（DN/ND → NZ 格式转换）
    │   ├── copy_scale_l1_to_l0a.h                    # Scale L1→L0A 搬运
    │   └── copy_scale_l1_to_l0b.h                    # Scale L1→L0B 搬运
    └── utils/
        ├── quant_matmul_constant.h                   # 常量定义（DOUBLE_BUFFER_COUNT, EVENT_ID 等）
        └── coord_utils.h                             # 坐标工具（QuantOffset 计算）
```

## 6. 从 naive 到 pingpong 的关键修改点

| 修改项 | naive（优化前） | pingpong（优化后） |
|--------|---------------|-------------------|
| L1 buffer 数量 | `l1BufNum = 1` | `l1BufNum = PINGPONG_NUM = 2` |
| L1 内存布局 | 单份 A + B | A_ping + A_pong + B_ping + B_pong |
| L0 buffer 使用 | 固定偏移 0 | `HALF_L0_SIZE * (l0PingPong_ & 1)` 交替 |
| L1 buffer 选择 | 固定 0 | `abL1LoopCnt_ & (l1BufNum_ - 1)` |
| 事件初始化 | 无/简单 | 构造函数中 SetFlag 初始化所有 MTE1_MTE2/M_MTE1 事件 |
| GM→L1 同步 | 等待完成再继续 | `WaitFlag<MTE1_MTE2>` 等待旧 buffer 释放 |
| L1→L0 同步 | 等待完成再继续 | `WaitFlag<M_MTE1>` 等待 CUBE 用完 L0 |
| CUBE→MTE1 同步 | 无 | `SetFlag<M_MTE1>` 通知 MTE1 可覆写 |
| MTE2→MTE1 通知 | 无 | `SetFlag<MTE2_MTE1>` 通知 L1 数据就绪 |
| Scale buffer | 固定 | `scaleLoopCnt_ & 1` 双缓冲 |

## 7. 注意事项

1. **L1 大小约束**：`kL1 = BASE_K * L1_BUFFER_NUM` 决定了单次 L1 装载的 K 维度；`PINGPONG_NUM = 2` 则需要 2 倍 L1 空间存放 A 和 B
2. **事件 ID 管理**：`MTE1_MTE2_EVENT_ID_NUM` 定义了事件 ID 的数量上限（通常为 4），pingpong 使用 ID 0 和 1
3. **L0C Pingpong**：代码中 `enableL0cPingPong_ = false`，L0C 层级的 pingpong 在本版本中未启用
4. **精度验证**：优化后必须通过 `verify_result.py` 的精度校验
