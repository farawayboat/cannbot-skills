# SamplePermute 设计文档

## 1. 概述

### 1.1 基本信息

| 项目 | 内容 |
|-----|------|
| 算子名称 | SamplePermuteCustom |
| 算子类别 | Elementwise + Transpose 融合算子 |
| 支持数据类型 | float32, bfloat16（输入）; uint8（输出） |
| **目标芯片** | Ascend910B |
| **目标架构** | arch32 (DAV_2201) |

### 1.2 算子功能

将二维矩阵转置与一系列 Elementwise 操作（clamp、线性缩放、量化到 uint8）融合为单个算子。输入 `x [m, n]`，输出 `y [n, m]` (uint8)。融合后消除中间 tensor 的 Global Memory 读写，减少 kernel launch 开销。

### 1.3 数学公式

给定输入 x，shape 为 [m, n]：

**Step 1 - 转置**：x_t = x^T，即 x_t[j][i] = x[i][j]，输出 shape [n, m]

**Step 2 - 下界截断**：x_t = max(x_t, -1)

**Step 3 - 上界截断**：x_t = min(x_t, 1)

**Step 4 - 线性缩放到 [0, 1]**：x_t = x_t * 0.5 + 0.5

**Step 5 - 缩放到 [0, 255]**：x_t = x_t * 255

**Step 6 - 四舍五入**：x_t = round(x_t)

**Step 7 - 类型转换**：y = uint8(x_t)

**等价变换**：由于 Elementwise 操作和 Transpose 可交换，kernel 实际先对输入列做 Elementwise，再通过写入位置实现转置效果。即：先按列读取输入数据 x[:, j]，对该列做 clamp + scale + round + cast，然后连续写出为 y[j, :] 一行。

---

## 2. 架构设计

### 2.1 逻辑视图

**模块职责**：

| 模块 | 职责 | 核心文件 |
|------|------|---------|
| **op_api** | ACLNN 接口层：对外暴露 aclnnSamplePermuteCustom 接口 | `aclnn_sample_permute.h`, `aclnn_sample_permute.cpp`, `sample_permute.h`, `sample_permute.cpp` |
| **op_host** | Host 侧逻辑：算子定义、InferShape、Tiling 切分 | `sample_permute_def.cpp`, `sample_permute_infershape.cpp`, `arch32/sample_permute_tiling.cpp` |
| **op_kernel** | Kernel 侧实现：NPU 上的 Elementwise + Transpose 融合计算 | `sample_permute_arch32.cpp`, `arch32/sample_permute.h`, `arch32/sample_permute_tiling_data.h`, `arch32/sample_permute_tiling_key.h` |

**模块依赖**：

```
op_api (ACLNN接口层)
├── aclnnSamplePermuteCustomGetWorkspaceSize() ──> op_host (Tiling)
└── aclnnSamplePermuteCustom() ──> op_kernel (Kernel执行)
```

### 2.2 开发视图

```
sample_permute/
├── CMakeLists.txt
├── op_host/
│   ├── sample_permute_def.cpp          # 算子原型注册
│   ├── sample_permute_infershape.cpp   # Shape推导: [m,n] -> [n,m]
│   └── arch32/
│       └── sample_permute_tiling.cpp   # Tiling实现
├── op_kernel/
│   ├── sample_permute_arch32.cpp       # Kernel入口（模板实例化）
│   └── arch32/
│       ├── sample_permute.h            # Kernel实现
│       ├── sample_permute_tiling_data.h
│       └── sample_permute_tiling_key.h
├── op_api/
│   ├── aclnn_sample_permute.h          # L2 API 头文件
│   ├── aclnn_sample_permute.cpp        # L2 API 实现
│   ├── sample_permute.h                # L0 API 头文件
│   └── sample_permute.cpp              # L0 API 实现
└── tests/
    ├── ut/
    │   └── op_host/                    # Host侧UT
    └── st/                             # ST测试
```

### 2.3 运行视图

**数据流（处理一个输出行 = 一个输入列）**：

```
GM (Global Memory)
  │
  │ Stride DataCopy: GM(x[:, j]) -> UB(inputBuf)   // 按列读取，stride = n
  ▼
UB (Unified Buffer)
  │
  │ [bf16] Cast: inputBuf(bf16) -> fp32Buf(float)   // 精度提升
  │ Maxs: fp32Buf = max(fp32Buf, -1.0)              // 下界截断
  │ Mins: fp32Buf = min(fp32Buf, 1.0)               // 上界截断
  │ Muls: fp32Buf = fp32Buf * 0.5                   // 线性缩放
  │ Adds: fp32Buf = fp32Buf + 0.5
  │ Muls: fp32Buf = fp32Buf * 255.0                 // 量化缩放
  │ Round: fp32Buf = round(fp32Buf)                  // 四舍五入
  │ Cast: fp32Buf(float) -> uint8Buf(uint8)          // 类型转换
  ▼
UB (Unified Buffer)
  │
  │ DataCopy: UB(uint8Buf) -> GM(y[j, :])           // 连续写出一行
  ▼
GM (Global Memory)
```

**执行流程**：

```
aclnnSamplePermuteCustomGetWorkspaceSize()
     │
     ├──> op_host/sample_permute_def.cpp: 获取算子定义
     ├──> op_host/sample_permute_infershape.cpp: [m,n] -> [n,m], dtype -> uint8
     ├──> op_host/arch32/sample_permute_tiling.cpp: 计算 Tiling 参数
     │     ├── 获取 m, n
     │     ├── 计算多核切分（按输出行 n 分配）
     │     ├── 计算 UB 切分（m 方向分 chunk）
     │     └── 生成 TilingData + TilingKey
     │
     ▼
aclnnSamplePermuteCustom()
     │
     ├──> 加载 Kernel 二进制
     ├──> 传递 TilingData 到 Device
     │
     ▼
NPU Device 执行
     ├──> 读取 TilingData
     ├──> 按输出行遍历（每行 = 一个输入列）：
     │     ├── GM -> UB: stride 搬入 x[:, j] 的 m 个元素
     │     ├── Compute: [Cast] -> Clamp -> Scale -> Round -> Cast(uint8)
     │     └── UB -> GM: 连续写回 y[j, :]
     └──> 完成
```

### 2.4 用户视图

| 调用方式 | 说明 |
|---------|------|
| **ACLNN 调用** | 通过 aclnnSamplePermuteCustom 接口调用 |

---

## 3. 实现方案

### 3.1 算子特性分析

**关键特征**：
- 输入 [m, n]，输出 [n, m]：包含矩阵转置
- Elementwise 操作（clamp + scale + round + cast）与 transpose 可交换
- 核心策略：按输出行处理，每个输出行对应一个输入列
- 输入列在 GM 中不连续（stride = n），需 stride 方式读取
- 输出行在 GM 中连续，可直接 DataCopy 写出

**核心设计决策**：
- 多核切分维度：按输出行数 n 切分，每核处理若干输出行
- UB 切分维度：按 m 方向切分（当 m 太大时分 chunk）
- 每个输出行独立处理，行间无数据依赖，天然支持多核并行

### 3.2 模板划分总览

**模板参数定义**：

| 参数 | 类型 | 取值范围 | 说明 |
|-----|------|---------|------|
| D_T_X | DataType | {C_DT_FLOAT, C_DT_BF16} | 输入数据类型 |
| NEED_CHUNK | UINT | {0, 1} | 是否需要对 m 方向分 chunk |

**模板划分表**：

| 模板 | 触发条件 | 模板参数 | 适用场景 |
|-----|---------|---------|---------|
| 模板一（全载） | m 方向 buffer 可完整放入 UB | `D_T_X=dtype, NEED_CHUNK=0` | 小到中等 m |
| 模板二（分载） | m 方向 buffer 超出 UB 容量 | `D_T_X=dtype, NEED_CHUNK=1` | 大 m |

### 3.3 TilingData 结构体

**文件位置**：`op_kernel/arch32/sample_permute_tiling_data.h`

```cpp
#ifndef _SAMPLE_PERMUTE_TILING_DATA_H_
#define _SAMPLE_PERMUTE_TILING_DATA_H_

struct SamplePermuteTilingData {
    int64_t m = 0;              // 输入行数 = 输出列数
    int64_t n = 0;              // 输入列数 = 输出行数
    int64_t rowsPerCore = 0;    // 每个 core 处理的输出行数
    int64_t tailRows = 0;       // 尾核行数
    int64_t chunkSize = 0;      // 每次处理的 m 方向元素数（全载时 = m）
    int64_t chunkNum = 0;       // 分块数（全载时 = 1）
    int64_t tailChunkSize = 0;  // 尾块大小
};

#endif // _SAMPLE_PERMUTE_TILING_DATA_H_
```

### 3.4 TilingKey 定义

**文件位置**：`op_kernel/arch32/sample_permute_tiling_key.h`

```cpp
#ifndef __SAMPLE_PERMUTE_TILING_KEY_H__
#define __SAMPLE_PERMUTE_TILING_KEY_H__

#include "ascendc/host_api/tiling/template_argument.h"

ASCENDC_TPL_ARGS_DECL(SamplePermuteCustom,
    ASCENDC_TPL_DATATYPE_DECL(D_T_X, C_DT_FLOAT, C_DT_BF16, ASCENDC_TPL_INPUT(0)),
    ASCENDC_TPL_UINT_DECL(NEED_CHUNK, 8, ASCENDC_TPL_UI_LIST, 0, 1)
);

ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_FLOAT),
        ASCENDC_TPL_UINT_SEL(NEED_CHUNK, ASCENDC_TPL_UI_LIST, 0, 1)
    ),
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_BF16),
        ASCENDC_TPL_UINT_SEL(NEED_CHUNK, ASCENDC_TPL_UI_LIST, 0, 1)
    ),
);

#endif // __SAMPLE_PERMUTE_TILING_KEY_H__
```

**TilingKey 组合（共 4 个分支）**：

| TilingKey | D_T_X | NEED_CHUNK | 说明 |
|-----------|-------|------------|------|
| Key 0 | C_DT_FLOAT (fp32) | 0 | fp32 全载 |
| Key 1 | C_DT_FLOAT (fp32) | 1 | fp32 分载 |
| Key 2 | C_DT_BF16 (bf16) | 0 | bf16 全载 |
| Key 3 | C_DT_BF16 (bf16) | 1 | bf16 分载 |

### 3.5 模板一：全载模式（NEED_CHUNK=0）

#### 3.5.1 触发条件

UB 可容纳处理一个输入列（m 个元素）所需的全部 buffer。判定公式：

```
全载条件：totalBufferPerCol <= UB_SIZE (192KB = 196608 bytes)

totalBufferPerCol 计算：
  inputBuf(T):   mAligned * sizeof(T)    // 输入数据（stride 读入的一列）
  fp32Buf(float): mAligned * 4           // fp32 计算空间
  uint8Buf(uint8): mAligned * 1          // 输出 uint8 数据

其中 mAligned = CeilAlign(m, 32 / sizeof(T))

fp32 输入：  mAligned * (4 + 4 + 1) = mAligned * 9 bytes
bf16 输入：  mAligned * (2 + 4 + 1) = mAligned * 7 bytes
```

以 UB = 192KB = 196608 bytes 计算：
- fp32 输入全载阈值：m <= 196608 / 9 ≈ 21845
- bf16 输入全载阈值：m <= 196608 / 7 ≈ 28087

#### 3.5.2 Host 侧 Tiling

**文件**: `op_host/arch32/sample_permute_tiling.cpp`

```cpp
#include "../../op_kernel/arch32/sample_permute_tiling_key.h"
#include "../../op_kernel/arch32/sample_permute_tiling_data.h"

static ge::graphStatus SamplePermuteTilingFunc(gert::TilingContext* context)
{
    // 1. 获取平台信息
    auto platformInfo = context->GetPlatformInfo();
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfo);
    uint64_t ubSize;
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);
    auto coreNum = ascendcPlatform.GetCoreNumAiv();

    // 2. 获取输入信息
    auto inputDesc = context->GetInputDesc(0);
    ge::DataType dtype = inputDesc->GetDataType();
    auto inputShape = context->GetInputShape(0)->GetStorageShape();
    int64_t m = inputShape.GetDim(0);
    int64_t n = inputShape.GetDim(1);

    // 3. 计算 UB 切分
    int64_t typeSize = (dtype == ge::DT_FLOAT) ? 4 : 2;
    int64_t mAligned = CeilAlign(m, 32 / typeSize);
    // 每列所需 buffer：inputBuf(T) + fp32Buf(float) + uint8Buf(uint8)
    int64_t bufferPerCol = mAligned * (typeSize + 4 + 1);
    bool needChunk = (bufferPerCol > static_cast<int64_t>(ubSize));

    int64_t chunkSize, chunkNum, tailChunkSize;
    if (!needChunk) {
        chunkSize = m;
        chunkNum = 1;
        tailChunkSize = m;
    } else {
        // 按 UB 容量反算单次可处理的最大 m 方向元素数
        int64_t bytesPerElement = typeSize + 4 + 1;
        int64_t maxElements = ubSize / bytesPerElement;
        chunkSize = (maxElements / (32 / typeSize)) * (32 / typeSize);  // 向下对齐
        chunkNum = (m + chunkSize - 1) / chunkSize;
        tailChunkSize = m - (chunkNum - 1) * chunkSize;
    }

    // 4. 多核切分（按输出行 n 分配）
    int64_t rowsPerCore = (n + coreNum - 1) / coreNum;
    int64_t usedCoreNum = (n + rowsPerCore - 1) / rowsPerCore;
    int64_t tailRows = n - (usedCoreNum - 1) * rowsPerCore;

    // 5. 填充 TilingData
    auto tiling = context->GetTilingData<SamplePermuteTilingData>();
    tiling->m = m;
    tiling->n = n;
    tiling->rowsPerCore = rowsPerCore;
    tiling->tailRows = tailRows;
    tiling->chunkSize = chunkSize;
    tiling->chunkNum = chunkNum;
    tiling->tailChunkSize = tailChunkSize;

    context->SetBlockDim(usedCoreNum);

    // 6. 设置 TilingKey
    uint32_t dTypeX = static_cast<uint32_t>(dtype);
    uint32_t needChunkVal = needChunk ? 1 : 0;
    ASCENDC_TPL_SEL_PARAM(context, dTypeX, needChunkVal);

    return ge::GRAPH_SUCCESS;
}
```

#### 3.5.3 Kernel 侧模板实例化

**文件**: `op_kernel/sample_permute_arch32.cpp`

```cpp
#include "arch32/sample_permute.h"

template <typename D_T_X, int NEED_CHUNK>
__global__ __aicore__ void sample_permute_custom(
    GM_ADDR x, GM_ADDR y,
    GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(SamplePermuteTilingData);
    GET_TILING_DATA_WITH_STRUCT(SamplePermuteTilingData, tilingData, tiling);

    NsSamplePermute::KernelSamplePermute<D_T_X, NEED_CHUNK> op;
    op.Init(x, y, tilingData);
    op.Process();
}
```

#### 3.5.4 Kernel 实现框架

**文件**: `op_kernel/arch32/sample_permute.h`

```cpp
#ifndef SAMPLE_PERMUTE_H
#define SAMPLE_PERMUTE_H

#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "sample_permute_tiling_data.h"
#include "sample_permute_tiling_key.h"

namespace NsSamplePermute {

using namespace AscendC;

template <typename T, int NEED_CHUNK>
class KernelSamplePermute {
    static constexpr bool needCast = !std::is_same_v<T, float>;
    static constexpr int64_t T_ALIGN = 32 / static_cast<int64_t>(sizeof(T));
    static constexpr int64_t FLOAT_ALIGN = 32 / static_cast<int64_t>(sizeof(float));

public:
    __aicore__ inline KernelSamplePermute() {}
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y,
                                const SamplePermuteTilingData& tilingData);
    __aicore__ inline void Process();

private:
    __aicore__ inline void ProcessFullLoad();
    __aicore__ inline void ProcessChunked();
    __aicore__ inline void ProcessOneOutputRow(int64_t colIdx);
    __aicore__ inline void ComputeElementwise(LocalTensor<float>& fp32Buf,
                                               int64_t count);

private:
    GlobalTensor<T> gmX;         // 输入 [m, n]
    GlobalTensor<uint8_t> gmY;   // 输出 [n, m]

    SamplePermuteTilingData tiling;
    int64_t startRow;      // 本 core 起始输出行
    int64_t myRows;        // 本 core 处理的输出行数
    int64_t mAligned;      // m 的对齐值
    int64_t floatAligned;  // m 按 float 对齐值
};

} // namespace NsSamplePermute
#endif // SAMPLE_PERMUTE_H
```

**Init 方法**：

```cpp
template <typename T, int NEED_CHUNK>
__aicore__ inline void KernelSamplePermute<T, NEED_CHUNK>::Init(
    GM_ADDR x, GM_ADDR y,
    const SamplePermuteTilingData& tilingData)
{
    tiling = tilingData;

    // Multi-core: determine which output rows this core handles
    int64_t blockIdx = GetBlockIdx();
    startRow = blockIdx * tiling.rowsPerCore;
    int64_t usedCoreNum = (tiling.n + tiling.rowsPerCore - 1) / tiling.rowsPerCore;
    bool isTailCore = (blockIdx == usedCoreNum - 1);
    myRows = isTailCore ? tiling.tailRows : tiling.rowsPerCore;

    // Alignment
    mAligned = ((tiling.m + T_ALIGN - 1) / T_ALIGN) * T_ALIGN;
    floatAligned = ((tiling.m + FLOAT_ALIGN - 1) / FLOAT_ALIGN) * FLOAT_ALIGN;

    // Set GM pointers
    gmX.SetGlobalBuffer(reinterpret_cast<__gm__ T*>(x), tiling.m * tiling.n);
    gmY.SetGlobalBuffer(reinterpret_cast<__gm__ uint8_t*>(y), tiling.n * tiling.m);
}
```

**Process 方法**：

```cpp
template <typename T, int NEED_CHUNK>
__aicore__ inline void KernelSamplePermute<T, NEED_CHUNK>::Process()
{
    if constexpr (NEED_CHUNK == 0) {
        ProcessFullLoad();
    } else {
        ProcessChunked();
    }
}
```

#### 3.5.5 API 映射

| 计算步骤 | Ascend C API | 输入 | 输出 | 说明 |
|---------|-------------|------|------|------|
| 数据搬入（stride） | DataCopy (with stride params) | GM(x[:, j]) | UB(inputBuf) | stride 读取输入列，srcStride = n-1, count = m |
| 精度提升（bf16） | Cast | UB(inputBuf) bf16 | UB(fp32Buf) float | bf16 -> fp32 |
| 下界截断 | Maxs | UB(fp32Buf), scalar(-1.0) | UB(fp32Buf) | clamp lower |
| 上界截断 | Mins | UB(fp32Buf), scalar(1.0) | UB(fp32Buf) | clamp upper |
| 线性缩放 x0.5 | Muls | UB(fp32Buf), scalar(0.5) | UB(fp32Buf) | |
| 偏移 +0.5 | Adds | UB(fp32Buf), scalar(0.5) | UB(fp32Buf) | |
| 量化缩放 x255 | Muls | UB(fp32Buf), scalar(255.0) | UB(fp32Buf) | |
| 四舍五入 | Round | UB(fp32Buf) | UB(fp32Buf) | round half to even |
| 类型转换 | Cast | UB(fp32Buf) float | UB(uint8Buf) uint8 | fp32 -> uint8 |
| 数据搬出 | DataCopy | UB(uint8Buf) | GM(y[j, :]) | 连续写一行 |

#### 3.5.6 数据流设计（全载模式）

```
逐输出行处理（每次处理一个输入列，即 m 个元素）：

对于每个输出行 j (j = startRow .. startRow + myRows - 1):
  1. DataCopy(stride): GM(x[0..m-1, j]) -> UB(inputBuf)   // stride 读列
  2. [bf16] Cast: UB(inputBuf) bf16 -> UB(fp32Buf) float   // 精度提升
     [fp32] Copy: UB(inputBuf) -> UB(fp32Buf)              // 或直接作为fp32Buf
  3. Maxs: fp32Buf = max(fp32Buf, -1.0)                    // clamp lower
  4. Mins: fp32Buf = min(fp32Buf, 1.0)                     // clamp upper
  5. Muls: fp32Buf = fp32Buf * 0.5                         // scale
  6. Adds: fp32Buf = fp32Buf + 0.5                         // offset
  7. Muls: fp32Buf = fp32Buf * 255.0                       // quantize
  8. Round: fp32Buf = round(fp32Buf)                       // round
  9. Cast: fp32Buf(float) -> uint8Buf(uint8)               // to uint8
  10. DataCopy: UB(uint8Buf) -> GM(y[j, 0..m-1])           // 连续写行
```

#### 3.5.7 内存管理

**UB Buffer 分配**：

| 内存区域 | 大小计算 | 说明 |
|---------|---------|------|
| inputBuf (T) | `mAligned * sizeof(T)` | 存放 stride 读入的一列输入 |
| fp32Buf (float) | `mAligned * 4` | fp32 计算空间（clamp/scale/round） |
| uint8Buf (uint8) | `mAligned * 1` | 输出 uint8 数据 |

**Buffer 复用策略**：

```
时序分析：
Phase 1 (搬入):    inputBuf 写入
Phase 2 (Cast):    inputBuf 读 -> fp32Buf 写（inputBuf 生命周期结束）
Phase 3 (Compute): fp32Buf in-place 操作（Maxs/Mins/Muls/Adds/Round）
Phase 4 (Cast):    fp32Buf 读 -> uint8Buf 写
Phase 5 (搬出):    uint8Buf 读

复用方案：
- fp32 输入时，inputBuf 可直接作为 fp32Buf 使用（类型相同），
  此时 uint8Buf 可复用 inputBuf 的前 mAligned bytes（Phase 4 时 inputBuf 已无用）
- bf16 输入时，inputBuf(2B) + fp32Buf(4B) + uint8Buf(1B) 三者独立分配，
  uint8Buf 可复用 inputBuf 空间（Phase 4 时 inputBuf 已无用）
```

**UB 总量估算**：

```
fp32 输入（inputBuf 即 fp32Buf，复用后）：
  fp32Buf:   mAligned * 4
  uint8Buf:  mAligned * 1（复用 inputBuf 空间时为 0 额外开销）
  总计 = mAligned * 5 bytes（不复用）或 mAligned * 4 bytes（复用）

bf16 输入：
  inputBuf:  mAligned * 2（可被 uint8Buf 复用）
  fp32Buf:   mAligned * 4
  uint8Buf:  mAligned * 1（复用 inputBuf 空间时为 0 额外开销）
  总计 = mAligned * 7 bytes（不复用）或 mAligned * 5 bytes（复用 inputBuf）
```

保守估算（不复用），UB = 192KB = 196608 bytes：
- fp32 全载阈值：m <= 196608 / 9 ≈ 21845
- bf16 全载阈值：m <= 196608 / 7 ≈ 28087

**Workspace**: 0（不需要 Global Memory workspace）

---

### 3.6 模板二：分载模式（NEED_CHUNK=1）

#### 3.6.1 触发条件

m 方向的 buffer 总量超出 UB 容量，需将 m 方向按 chunkSize 分块处理。

#### 3.6.2 Host 侧 Tiling

```cpp
// 在全载判定失败时进入此分支
int64_t bytesPerElement = typeSize + 4 + 1;  // inputBuf + fp32Buf + uint8Buf
int64_t maxElements = ubSize / bytesPerElement;
int64_t chunkSize = (maxElements / (32 / typeSize)) * (32 / typeSize);  // 向下对齐
int64_t chunkNum = (m + chunkSize - 1) / chunkSize;
int64_t tailChunkSize = m - (chunkNum - 1) * chunkSize;
uint32_t needChunkVal = 1;
ASCENDC_TPL_SEL_PARAM(context, dTypeX, needChunkVal);
```

#### 3.6.3 Kernel 侧分载处理

```cpp
// 分 chunk 处理一个输出行（= 一个输入列）的伪代码
template<typename T, int NEED_CHUNK>
void KernelSamplePermute<T, NEED_CHUNK>::ProcessOneOutputRow(int64_t colIdx) {
    for (int c = 0; c < tiling.chunkNum; c++) {
        int64_t curChunkSize = (c == tiling.chunkNum - 1)
                               ? tiling.tailChunkSize : tiling.chunkSize;
        int64_t mOffset = c * tiling.chunkSize;

        // 1. Stride 搬入: GM(x[mOffset..mOffset+curChunkSize-1, colIdx]) -> UB(inputBuf)
        // 2. [bf16] Cast -> fp32Buf
        // 3. Elementwise: Maxs -> Mins -> Muls(0.5) -> Adds(0.5) -> Muls(255) -> Round
        // 4. Cast: fp32 -> uint8
        // 5. 连续写出: UB(uint8Buf) -> GM(y[colIdx, mOffset..mOffset+curChunkSize-1])
    }
}
```

#### 3.6.4 数据流设计（分载模式）

```
对于每个输出行 j:
  对于每个 chunk c (c = 0 .. chunkNum-1):
    curChunkSize = (c == chunkNum-1) ? tailChunkSize : chunkSize
    mOffset = c * chunkSize

    1. DataCopy(stride): GM(x[mOffset..mOffset+curChunkSize-1, j]) -> UB(inputBuf)
    2. [bf16] Cast: inputBuf -> fp32Buf
    3. Maxs/Mins/Muls/Adds/Muls/Round: fp32Buf in-place
    4. Cast: fp32Buf -> uint8Buf
    5. DataCopy: UB(uint8Buf) -> GM(y[j, mOffset..mOffset+curChunkSize-1])
```

注意：与 AddRmsNorm 的分载模式不同，SamplePermute 的分载是单趟的（不需要跨 chunk 的中间结果累加），每个 chunk 独立处理即可。这是因为所有 Elementwise 操作都是逐元素的，不涉及归约。

#### 3.6.5 内存管理

分载模式下每次只处理 chunkSize 个元素，buffer 大小按 chunkSize 计算。UB 总量控制在 UB_SIZE 以内。

---

## 4. Stride 读取方案

### 4.1 输入列的内存布局

输入 x 为 [m, n] 的行主序矩阵，读取第 j 列：
- 起始地址：`&x[0][j]` = gmX + j
- 元素间距：n 个元素（stride = n * sizeof(T)）
- 共 m 个元素

### 4.2 DataCopy Stride 参数

```cpp
// 读取输入列 colIdx 的 curSize 个元素
DataCopyParams copyParams;
copyParams.blockCount = curSize;      // m 方向元素数（或 chunkSize）
copyParams.blockLen = 1;              // 每次搬 1 个 block（32 bytes = 对齐单元）
copyParams.srcStride = n - 1;         // 源端跳过 n-1 个 block
copyParams.dstStride = 0;            // 目的端连续

DataCopy(inputBuf, gmX[mOffset * tiling.n + colIdx], copyParams);
```

说明：由于 DataCopy 的 stride 以 block（32 bytes）为单位，实际参数需根据数据类型和 n 的值计算。当 n*sizeof(T) 不是 32 的倍数时，可能需要使用 DataCopyPad 或逐元素搬运方案。

### 4.3 替代方案

如果 stride DataCopy 对齐限制导致某些 shape 无法直接使用，可采用：
- 逐元素搬运（性能较低但通用）
- SetGatherMask + Gather 操作
- 按 32B 对齐的 tile 搬运 + UB 内 scatter/gather

具体方案在实现迭代中根据 API 实际约束确定。

---

## 5. 风险评估

### 5.1 API 风险

| 风险项 | 等级 | 说明 | 缓解措施 |
|--------|------|------|---------|
| Stride DataCopy 对齐约束 | 中 | DataCopy 的 stride 参数以 block(32B) 为单位，n*sizeof(T) 不是 32B 倍数时可能无法直接使用 | 穿刺阶段验证；必要时用 DataCopyPad 或逐元素搬运 |
| Cast fp32->uint8 | 低 | 需确认 Ascend910B 支持 fp32->uint8 的 Cast | 穿刺阶段验证 |
| bf16 Cast 支持 | 低 | bf16 <-> fp32 在 DAV_2201 上已验证可用 | 复用 AddRmsNorm 验证结果 |
| Round 舍入模式 | 低 | 需与 PyTorch 一致（round half to even） | 允许 +/-1 误差 |

### 5.2 精度风险

| 风险项 | 等级 | 说明 |
|--------|------|------|
| bf16 精度损失 | 低 | 中间计算提升到 fp32，最终输出为 uint8（仅 256 个离散值） |
| Round 一致性 | 低 | 允许 +/-1 误差，宽松标准 |

### 5.3 应对措施

1. **中间精度提升**：bf16 输入提升到 fp32 计算，确保中间结果精度
2. **UB 边界保护**：所有 buffer 按 32 字节对齐
3. **Stride 读取验证**：Iter1 穿刺阶段验证 stride DataCopy 的实际行为

---

## 6. 交付件清单

**必需**：

| 文件 | 位置 | 说明 |
|------|------|------|
| `sample_permute_def.cpp` | `op_host/` | 算子原型注册 |
| `sample_permute_infershape.cpp` | `op_host/` | Shape 推导 [m,n] -> [n,m] |
| `sample_permute_tiling.cpp` | `op_host/arch32/` | Tiling 实现 |
| `sample_permute_tiling_data.h` | `op_kernel/arch32/` | TilingData 结构体 |
| `sample_permute_tiling_key.h` | `op_kernel/arch32/` | TilingKey 模板参数 |
| `sample_permute_arch32.cpp` | `op_kernel/` | Kernel 入口 |
| `sample_permute.h` | `op_kernel/arch32/` | Kernel 实现 |
| `CMakeLists.txt` | 根目录 | 构建配置 |
| UT 测试 | `tests/ut/` | op_host 单元测试 |
| ST 测试 | `tests/st/` | 系统测试 |

**可选**：

| 文件 | 位置 | 说明 |
|------|------|------|
| `aclnn_sample_permute.h/cpp` | `op_api/` | L2 API |
| `sample_permute.h/cpp` | `op_api/` | L0 API |

---

## 7. 迭代规划

| 迭代 | 目标 | 代码开发 | UT开发 | ST用例 |
|------|------|---------|--------|-------|
| 迭代一 | 骨架搭建 | fp32 全载模式 + 穿刺 fp32 分载 + bf16 全载 | op_host Tiling 核心路径 UT | L0 标准用例（基础 shape + fp32） |
| 迭代二 | 策略整合 | 整合全部 TilingKey + 边界 case 穿刺 | Tiling 分支覆盖 | 多 shape 用例 |
| 迭代三 | 全量覆盖 | 全 dtype + 全 shape + 边界处理 | 全覆盖 UT | 全 dtype + 边界 case |

---

## 8. 需求追溯

| 需求编号 | 需求描述 | 设计映射 |
|---------|---------|---------|
| REQ-01 | 支持二维矩阵转置 + Elementwise 量化融合计算 | 3.5 全载模式 + 3.6 分载模式，数据流设计中 Step 1-10 |
| REQ-02 | 支持 float32 输入数据类型 | 3.2 模板参数 D_T_X=C_DT_FLOAT，无需 Cast |
| REQ-03 | 支持 bfloat16 输入数据类型 | 3.2 模板参数 D_T_X=C_DT_BF16，含 Cast bf16->fp32 |
| REQ-04 | 输出为 uint8 类型 | 3.5.5 数据流中 Step 9 Cast fp32->uint8 |
| REQ-05 | ACLNN 接口可用 | 2.1 op_api 模块，6 交付件清单 |
| REQ-06 | 在 Ascend910B 上运行 | 1.1 目标芯片 Ascend910B / arch32 |
