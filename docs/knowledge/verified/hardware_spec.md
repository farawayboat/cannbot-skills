# Verified Hardware Specifications

> **验证方式**: 来源标注 SDK 头文件、CANN 官方文档、或 platform.cpp 中的平台定义
> **验证日期**: 2026-04-07

---

## ascend950

### 芯片平台

- **SoC 版本**: Ascend910_9591 (来源: platform.cpp)
- **短版本名**: Ascend950 (来源: platform.cpp)
- **产品系列**: Atlas A3 训练/推理 (来源: CANN 文档)
- **架构**: 220x (来源: platform.cpp)
- **架构目录**: arch35 (来源: build system)
- **核模式**: 分离模式 -- Cube Core (AIC) 和 Vector Core (AIV) 独立 (来源: CANN 文档)
- **build.sh --soc**: `ascend950` (来源: build system)

### 核数

- **AI Core (AIC)**: 32 (来源: platform.cpp, `GetCoreNumAic()`)
- **Vector Core (AIV)**: 64 (来源: platform.cpp, `GetCoreNumAiv()`)
- **AIC:AIV 比**: 1:2 (来源: platform.cpp)
- **`GetCoreNum()` 返回值**: 64 (来源: platform.cpp -- 分离模式返回 AIV 数量)

### 内存层次 (每核)

- **UB (Unified Buffer)**: 248 KB (来源: platform.cpp, `GetCoreMemSize(CoreMemType::UB)`)
- **L1 Buffer**: 512 KB (来源: platform.cpp, `GetCoreMemSize(CoreMemType::L1)`)
- **L0A Buffer**: 64 KB (来源: platform.cpp)
- **L0B Buffer**: 64 KB (来源: platform.cpp)
- **L0C Buffer**: 256 KB (来源: platform.cpp)
- **L2 Cache**: 128 MB (来源: platform.cpp)

### UB Bank 结构

- **Bank 数量**: 48 (来源: CANN 文档)
- **每 Bank**: 128 行 x 32B = 4KB (来源: CANN 文档)
- **Bank Group**: 16 组, 每组 3 个 Bank (来源: CANN 文档)

### 内存对齐

- **UB 对齐**: 32B (`ONE_BLK_SIZE = 32`) (来源: SDK 头文件)
- **L1 对齐**: 32B (来源: CANN 文档)
- **L0A/L0B 对齐**: 512B (Fractal 格式) (来源: CANN 文档)
- **L0C 对齐**: 64B (Fractal 格式) (来源: CANN 文档)
- **BiasTable 对齐**: 64B, 容量 1KB (来源: CANN 文档)
- **Fixpipe 对齐**: 128B (来源: CANN 文档)
- **GM 搬运对齐**: 128B/256B/512B, >=16KB 效率最优 (来源: CANN 文档)

### Cube C0 对齐 (Fractal 块大小)

- **FP16/BF16**: C0=16 元素, 16x16=512B (来源: CANN 文档)
- **FP32**: C0=8 元素, 16x8=512B (来源: CANN 文档)
- **INT8/UINT8**: C0=32 元素, 16x32=512B (来源: CANN 文档)
- **INT4/UINT4**: C0=64 元素, 16x64=512B (来源: CANN 文档)

### 带宽 (平台内部度量)

- **L2 带宽**: 64 (来源: `GetCoreMemBw(CoreMemType::L2)`)
- **GM/HBM 带宽**: 16 (来源: `GetCoreMemBw(CoreMemType::HBM)`)

### Vector 计算规格

- **每次处理**: 8 个 DataBlock (8 x 32B = 256B) (来源: CANN 文档)
- **FP16 每迭代**: 128 元素 (来源: CANN 文档)
- **FP32 每迭代**: 64 元素 (来源: CANN 文档)
- **repeatTime**: 0~255 (来源: CANN 文档)
- **Cube FP32 算力**: 约为 FP16 的 1/4 (来源: CANN 文档)

### 搬运引擎 (MTE)

- **MTE1**: L1 -> L0A/L0B, L1 -> BiasTable (来源: CANN 文档)
- **MTE2**: GM -> UB, GM -> L1, GM -> L0A/L0B (来源: CANN 文档)
- **MTE3**: UB -> GM (来源: CANN 文档)
- **Fixpipe**: L0C -> GM, L0C -> L1 (来源: CANN 文档)

### 流水线同步

- **跨核 flagId 范围**: 0~10, 其中 6/7 保留 (来源: SDK 头文件)
- **每个 flag 最多 set**: 15 次 (来源: SDK 头文件)

### Matmul

- **默认 MKN**: 16,16,16 (FP16 基础块) (来源: CANN 文档)
- **ubblock_size**: 32 字节 (来源: CANN 文档)

---

## ascend910b

### 芯片平台

- **SoC 版本**: Ascend910B1 / B2 / B3 (来源: platform.cpp)
- **短版本名**: Ascend910B (来源: platform.cpp)
- **产品系列**: Atlas A2 训练/推理 (来源: CANN 文档)
- **架构**: 220x (来源: platform.cpp)
- **架构目录**: arch32 (来源: build system)
- **核模式**: 分离模式 -- Cube Core (AIC) 和 Vector Core (AIV) 独立 (来源: CANN 文档)
- **build.sh --soc**: `ascend910b` (来源: build system)

### 核数

- **910B1/B2 AI Core (AIC)**: 24 (来源: platform.cpp, `GetCoreNumAic()`)
- **910B1/B2 Vector Core (AIV)**: 48 (来源: platform.cpp, `GetCoreNumAiv()`)
- **910B3 AI Core (AIC)**: 20 (来源: platform.cpp)
- **910B3 Vector Core (AIV)**: 40 (来源: platform.cpp)
- **AIC:AIV 比**: 1:2 (来源: platform.cpp)
- **910B1/B2 `GetCoreNum()` 返回值**: 48 (来源: platform.cpp)
- **910B3 `GetCoreNum()` 返回值**: 40 (来源: platform.cpp)

### 内存层次 (每核)

- **UB (Unified Buffer)**: 192 KB (来源: platform.cpp, `GetCoreMemSize(CoreMemType::UB)`)
- **L1 Buffer**: 512 KB (来源: platform.cpp)
- **L0A Buffer**: 64 KB (来源: platform.cpp)
- **L0B Buffer**: 64 KB (来源: platform.cpp)
- **L0C Buffer**: 128 KB (来源: platform.cpp)
- **L2 Cache**: 32 MB (来源: platform.cpp)

### UB Bank 结构

- **Bank 数量**: 48 (来源: CANN 文档)
- **每 Bank**: 128 行 x 32B = 4KB (来源: CANN 文档)
- **Bank Group**: 16 组, 每组 3 个 Bank (来源: CANN 文档)

### 内存对齐

- **UB 对齐**: 32B (`ONE_BLK_SIZE = 32`) (来源: SDK 头文件)
- **L1 对齐**: 32B (来源: CANN 文档)
- **L0A/L0B 对齐**: 512B (Fractal 格式) (来源: CANN 文档)
- **L0C 对齐**: 64B (Fractal 格式) (来源: CANN 文档)
- **BiasTable 对齐**: 64B, 容量 1KB (来源: CANN 文档)
- **Fixpipe 对齐**: 128B (来源: CANN 文档)
- **GM 搬运对齐**: 128B/256B/512B, >=16KB 效率最优 (来源: CANN 文档)

### Cube C0 对齐 (Fractal 块大小)

- **FP16/BF16**: C0=16 元素, 16x16=512B (来源: CANN 文档)
- **FP32**: C0=8 元素, 16x8=512B (来源: CANN 文档)
- **INT8/UINT8**: C0=32 元素, 16x32=512B (来源: CANN 文档)
- **INT4/UINT4**: C0=64 元素, 16x64=512B (来源: CANN 文档)

### 带宽 (平台内部度量)

- **L2 带宽**: 110 (来源: `GetCoreMemBw(CoreMemType::L2)`)
- **GM/HBM 带宽**: 32 (来源: `GetCoreMemBw(CoreMemType::HBM)`)

### Vector 计算规格

- **每次处理**: 8 个 DataBlock (8 x 32B = 256B) (来源: CANN 文档)
- **FP16 每迭代**: 128 元素 (来源: CANN 文档)
- **FP32 每迭代**: 64 元素 (来源: CANN 文档)
- **repeatTime**: 0~255 (来源: CANN 文档)
- **Cube FP32 算力**: 约为 FP16 的 1/4 (来源: CANN 文档)

### 搬运引擎 (MTE)

- **MTE1**: L1 -> L0A/L0B, L1 -> BiasTable (来源: CANN 文档)
- **MTE2**: GM -> UB, GM -> L1, GM -> L0A/L0B (来源: CANN 文档)
- **MTE3**: UB -> GM (来源: CANN 文档)
- **Fixpipe**: L0C -> GM, L0C -> L1 (来源: CANN 文档)

### 流水线同步

- **跨核 flagId 范围**: 0~10, 其中 6/7 保留 (来源: SDK 头文件)
- **每个 flag 最多 set**: 15 次 (来源: SDK 头文件)

### Matmul

- **默认 MKN**: 16,16,16 (FP16 基础块) (来源: CANN 文档)
- **ubblock_size**: 32 字节 (来源: CANN 文档)

---

## CoreMemType 枚举 (通用)

| 枚举值 | 名称 | 说明 |
|--------|------|------|
| 0 | L0_A | Cube 左矩阵输入 |
| 1 | L0_B | Cube 右矩阵输入 |
| 2 | L0_C | Cube 输出/累加 |
| 3 | L1 | 矩阵计算缓存 |
| 4 | L2 | GM 缓存 |
| 5 | UB | Vector 计算输入/输出 |
| 6 | HBM | 全局内存 |
| 7 | FB | |
| 8 | BT | |

来源: `platform_ascendc.h` SDK 头文件

---

## 性能注意事项 (通用)

1. **多核访问同地址 GM**: 硬件串行化，性能下降 10~20% (来源: CANN 文档)
2. **单次搬运 >=16KB** 时带宽利用率最优 (来源: CANN 文档)
3. **ICache 容量 16~32KB**: kernel 代码过大导致 ICache Miss (来源: CANN 文档)
4. **UB Bank 冲突**: 同一拍访问同 Bank Group 导致排队 (来源: CANN 文档)
5. **尾块处理**: Fractal 格式下尾部数据不足一个 Fractal 块时需 padding (来源: CANN 文档)
6. **Scalar 运算弱于 Host CPU**: 尽量减少 kernel 中 Scalar 计算 (来源: CANN 文档)

---

## API 参考

硬件参数应通过 API 动态获取，不应硬编码：

```cpp
#include "tiling/platform/platform_ascendc.h"

auto platform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());

// 核数
uint32_t coreNum = platform.GetCoreNum();        // 分离模式返回 AIV 数量
uint32_t aicNum = platform.GetCoreNumAic();       // AIC 数量
uint32_t aivNum = platform.GetCoreNumAiv();       // AIV 数量

// 内存大小
uint64_t ubSize;
platform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);

// 带宽
uint64_t bw;
platform.GetCoreMemBw(platform_ascendc::CoreMemType::HBM, bw);

// blockDim
uint32_t blockDim = platform.CalcTschBlockDim(sliceNum, aicNum, aivNum);
context->SetBlockDim(blockDim);
```

来源: `tiling/platform/platform_ascendc.h` SDK 头文件
