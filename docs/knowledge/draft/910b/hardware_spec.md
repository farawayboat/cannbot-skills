<!-- @file: hardware_spec.md
     @topic: hardware, soc, ub, alignment, pipeline, memory
     @agents: master_agent, debugger, prec_debugger, ttk_tester
     @platform: ascend910b -->
# Ascend NPU 硬件规格参考 (Ascend910B)

本文档汇总 Ascend910B 芯片平台的硬件参数，包括核数、内存层次、对齐要求、流水线架构等。
数据来源于 CANN 文档及代码中的平台定义（`platform.cpp`）。

> **注意**：开发中不应硬编码硬件参数，应通过 `PlatformAscendC` API 动态获取。

---

<!-- @keywords: Ascend910B, Atlas A2, 220x, 分离模式, arch32, SoC, ascend910b -->
## 1. 芯片平台信息

| SoC 版本 | 短版本名 | 产品系列 | 架构 | 核模式 | build.sh `--soc` |
|----------|---------|---------|------|--------|-----------------|
| Ascend910B1 | Ascend910B | Atlas A2 训练/推理 | 220x | 分离模式 | `ascend910b` |
| Ascend910B2 | Ascend910B | Atlas A2 训练/推理 | 220x | 分离模式 | `ascend910b` |
| Ascend910B3 | Ascend910B | Atlas A2 训练/推理 | 220x | 分离模式 | `ascend910b` |

**架构代号**：

| 架构目录 | 对应芯片 |
|---------|---------|
| `arch32` | Ascend910B |

---

<!-- @keywords: AIC, AIV, coreNum, GetCoreNum, GetCoreNumAiv, GetCoreNumAic, blockDim, 48, 40, 24, 20 -->
## 2. 核数

| 芯片 | AI Core (AIC) | Vector Core (AIV) | AIC:AIV 比 | `GetCoreNum()` 返回值 |
|------|--------------|-------------------|-----------|---------------------|
| 910B1 | 24 | 48 | 1:2 | 48 |
| 910B2 | 24 | 48 | 1:2 | 48 |
| 910B3 | 20 | 40 | 1:2 | 40 |

**核模式说明**：

- **分离模式**（Atlas A2）：Cube Core (AIC) 和 Vector Core (AIV) 独立，各有独立 Scalar 单元。AIV 数量为 AIC 的 2 倍。

**代码获取方式**：

```cpp
#include "tiling/platform/platform_ascendc.h"

auto platform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());

// 推荐：自动适配耦合/分离模式
uint32_t coreNum = platform.GetCoreNum();    // 分离模式->Vector Core数 = 48 (B1/B2) 或 40 (B3)

// 精确获取
uint32_t aicNum = platform.GetCoreNumAic();  // Cube Core 数量 = 24 (B1/B2) 或 20 (B3)
uint32_t aivNum = platform.GetCoreNumAiv();  // Vector Core 数量 = 48 (B1/B2) 或 40 (B3)

// 分离模式下计算 blockDim
uint32_t blockDim = platform.CalcTschBlockDim(sliceNum, aicNum, aivNum);

// 设置并行核数
context->SetBlockDim(blockDim);
```

---

<!-- @keywords: UB, 192KB, L1, 512KB, L0A, L0B, L0C, L2, Bank, GetCoreMemSize, GetCoreMemBw, 内存层次 -->
## 3. 内存层次与容量

### 3.1 内存大小（每核）

| 内存单元 | 910B1/B2 | 910B3 | 用途 |
|---------|----------|-------|------|
| **UB** (Unified Buffer) | 192 KB | 192 KB | Vector 计算输入/输出 |
| **L1** Buffer | 512 KB | 512 KB | 矩阵计算缓存 |
| **L0A** Buffer | 64 KB | 64 KB | Cube 左矩阵输入 |
| **L0B** Buffer | 64 KB | 64 KB | Cube 右矩阵输入 |
| **L0C** Buffer | 128 KB | 128 KB | Cube 输出/累加 |
| **L2** Cache | 32 MB | 32 MB | GM 缓存 |

### 3.2 UB Bank 结构

```
UB 总容量: 192KB
Bank 数量: 48
每 Bank:   128 行 x 32B = 4KB
Bank Group: 16 组, 每组 3 个 Bank
```

每拍 Vector 可从每个 Bank Group 读/写 1 行（32B），同一拍访问同 Bank 或 Bank Group 会产生 **Bank 冲突**。

### 3.3 内存查询 API

```cpp
uint64_t ubSize, l1Size, l0cSize;
platform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);
platform.GetCoreMemSize(platform_ascendc::CoreMemType::L1, l1Size);
platform.GetCoreMemSize(platform_ascendc::CoreMemType::L0_C, l0cSize);

// CoreMemType 枚举
// L0_A = 0, L0_B = 1, L0_C = 2, L1 = 3, L2 = 4, UB = 5, HBM = 6, FB = 7, BT = 8
```

### 3.4 带宽

| 芯片 | L2 带宽 | GM/HBM 带宽 |
|------|--------|------------|
| 910B | 110 | 32 |

（单位为平台内部度量，通过 `GetCoreMemBw()` 获取）

```cpp
uint64_t bw;
platform.GetCoreMemBw(platform_ascendc::CoreMemType::HBM, bw);   // GM 带宽
platform.GetCoreMemBw(platform_ascendc::CoreMemType::L2, bw);    // L2 带宽
```

---

<!-- @keywords: 32B, 对齐, ONE_BLK_SIZE, DataCopy, Fractal, C0, 512B, 128B, alignment -->
## 4. 内存对齐要求

| 存储单元 | 对齐要求 | 说明 |
|---------|---------|------|
| UB | **32B** | `ONE_BLK_SIZE = 32`，所有 DataCopy 地址和大小必须满足 |
| L1 | 32B | 标准对齐 |
| L0A | 512B | Fractal 格式 (FRACTAL_ZZ) |
| L0B | 512B | Fractal 格式 (FRACTAL_ZN) |
| L0C | 64B | Fractal 格式 (FRACTAL_NZ) |
| BiasTable | 64B | 容量 1KB |
| Fixpipe | 128B | 量化/格式转换 |
| GM 搬运 | 128B/256B/512B | MTE2/MTE3 按 Cache Line 大小搬运，>=16KB 效率最优 |

**Cube C0 对齐**（Fractal 块大小）：

| 数据类型 | C0 大小 | Fractal 块 |
|---------|--------|-----------|
| FP16 / BF16 | 16 元素 | 16x16 = 512B |
| FP32 | 8 元素 | 16x8 = 512B |
| INT8 / UINT8 | 32 元素 | 16x32 = 512B |
| INT4 / UINT4 | 64 元素 | 16x64 = 512B |

---

<!-- @keywords: Scalar, Cube, Vector, MTE1, MTE2, MTE3, Fixpipe, AI Core, 计算单元, 搬运引擎, 数据流 -->
## 5. AI Core 内部架构

### 5.1 计算单元

```
+---------------------------------------------+
|                  AI Core                     |
|  +---------+  +---------+  +---------+     |
|  | Scalar  |  |  Cube   |  | Vector  |     |
|  |  Unit   |  |  Unit   |  |  Unit   |     |
|  +----+----+  +----+----+  +----+----+     |
|       |            |            |            |
|  指令派发      矩阵乘法     矢量运算         |
|  地址计算      L0A*L0B->L0C  UB->计算->UB    |
|  分支控制                                    |
|                                              |
|  +------+ +------+ +------+ +------+       |
|  | MTE1 | | MTE2 | | MTE3 | |Fixpipe|      |
|  +------+ +------+ +------+ +------+       |
|  L1->L0A/B  GM->UB    UB->GM   L0C->GM/L1  |
|  L1->Bias   GM->L1           (格式/类型转换) |
+---------------------------------------------+
```

### 5.2 搬运引擎 (MTE)

| 引擎 | 数据通路 | 说明 |
|------|---------|------|
| **MTE1** | L1 -> L0A/L0B, L1 -> BiasTable | 矩阵数据搬入计算缓冲 |
| **MTE2** | GM -> UB, GM -> L1, GM -> L0A/L0B | 从全局内存搬入 |
| **MTE3** | UB -> GM | 从本地搬出到全局内存 |
| **Fixpipe** | L0C -> GM, L0C -> L1 | Cube 结果搬出，支持格式/类型转换 |

### 5.3 典型数据流

**Vector 算子**（elementwise, activation 等）：
```
GM --MTE2--> UB --Vector--> UB --MTE3--> GM
```

**Cube 算子**（matmul, conv 等）：
```
GM --MTE2--> L1 --MTE1--> L0A -+
                                +- Cube --> L0C --Fixpipe--> GM
GM --MTE2--> L1 --MTE1--> L0B -+
```

---

<!-- @keywords: DataBlock, 256B, FP16, FP32, 128元素, 64元素, repeatTime, 向量计算 -->
## 6. Vector 计算规格

- 每次执行处理 **8 个 DataBlock**（8 x 32B = 256B）
- FP16 每次迭代处理 128 个元素
- FP32 每次迭代处理 64 个元素
- `repeatTime` 可设 0~255，控制重复迭代次数
- Cube FP32 算力约为 FP16 的 **1/4**

---

<!-- @keywords: SetFlag, WaitFlag, PipeBarrier, CrossCoreSetFlag, CrossCoreWaitFlag, flagId, 核内同步, 跨核同步 -->
## 7. 流水线同步

### 7.1 核内同步

```cpp
// 搬运完成后通知计算单元
AscendC::SetFlag<AscendC::HardEvent::MTE2_V>(eventID);
AscendC::WaitFlag<AscendC::HardEvent::MTE2_V>(eventID);

// 流水线屏障（同 Pipe 内排序）
AscendC::PipeBarrier<PIPE_ALL>();
```

### 7.2 跨核同步（分离模式）

```cpp
AscendC::CrossCoreSetFlag<flagId>(id);     // 设置跨核 flag
AscendC::CrossCoreWaitFlag<flagId>(id);    // 等待跨核 flag
// flagId 范围: 0~10, 其中 6/7 保留
// 每个 flag 最多 set 15 次
```

---

<!-- @keywords: MKN, 16, Matmul, ubblock_size, 32 -->
## 8. Matmul 默认 MKN

| 芯片 | 默认 MKN | 说明 |
|------|---------|------|
| 910B | 16,16,16 | FP16 基础块大小 |

ubblock_size 均为 32（字节），即 UB 最小访问粒度。

---

<!-- @keywords: Bank冲突, ICache, 16KB, 搬运带宽, Scalar, 尾块, padding, 性能 -->
## 9. 性能注意事项

1. **多核访问同地址 GM**：硬件串行化，性能下降 10~20%
2. **单次搬运 >=16KB** 时带宽利用率最优
3. **ICache 容量 16~32KB**：kernel 代码过大会导致 ICache Miss，应使用模板减小代码体积
4. **UB Bank 冲突**：同一拍访问同 Bank Group 导致排队，应交错访问地址
5. **尾块处理**：Fractal 格式下尾部数据不足一个 Fractal 块时需 padding，否则可能硬件异常
6. **Scalar 运算弱于 Host CPU**：尽量减少 kernel 中 Scalar 计算
