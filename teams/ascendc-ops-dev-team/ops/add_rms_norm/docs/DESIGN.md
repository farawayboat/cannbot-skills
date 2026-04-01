# AddRmsNorm 设计文档

## 1. 概述

### 1.1 基本信息

| 项目 | 内容 |
|-----|------|
| 算子名称 | AddRmsNorm |
| 算子类别 | Reduction 归约类（融合算子：Elementwise + Reduction + Elementwise） |
| 支持数据类型 | float16, bfloat16, float32 |
| **目标芯片** | Ascend910B |
| **目标架构** | arch32 |

### 1.2 算子功能

将 Transformer Block 中的残差连接（Add）和 RMS Normalization 融合为单个算子。输入两个 tensor x1、x2 以及缩放权重 gamma 和防除零常数 epsilon，输出归一化结果 y 和残差和 x。融合后减少一次 Global Memory 读写，降低带宽压力。

### 1.3 数学公式

**Step 1 - 残差连接**：
$$x = x_1 + x_2$$

**Step 2 - RMS 计算**：
$$\text{rms} = \sqrt{\frac{1}{H} \sum_{i=1}^{H} x_i^2 + \varepsilon}$$

**Step 3 - 归一化 + 缩放**：
$$y = \frac{x}{\text{rms}} \cdot \gamma$$

其中 H 为最后一维（hidden_size）的长度。输出 y（归一化结果）和 x（残差和）。

---

## 2. 架构设计

### 2.1 逻辑视图

**模块职责**：

| 模块 | 职责 | 核心文件 |
|------|------|---------|
| **op_api** | ACLNN 接口层：对外暴露 aclnnAddRmsNorm 接口，处理输入校验、类型推导、内存管理 | `aclnn_add_rms_norm.h`, `aclnn_add_rms_norm.cpp`, `add_rms_norm.h`, `add_rms_norm.cpp` |
| **op_host** | Host 侧逻辑：算子定义、Tiling 切分、Shape 推导 | `add_rms_norm_def.cpp`, `add_rms_norm_infershape.cpp`, `arch32/add_rms_norm_tiling.cpp` |
| **op_kernel** | Kernel 侧实现：NPU 上的 Add + RmsNorm 融合计算 | `add_rms_norm_arch32.cpp`, `arch32/add_rms_norm.h`, `arch32/add_rms_norm_tiling_data.h`, `arch32/add_rms_norm_tiling_key.h` |

**模块依赖**：

```
op_api (ACLNN接口层)
├── aclnnAddRmsNormGetWorkspaceSize() ──> op_host (Tiling)
└── aclnnAddRmsNorm() ──> op_kernel (Kernel执行)
```

### 2.2 开发视图

```
add_rms_norm/
├── CMakeLists.txt
├── README.md
├── op_host/
│   ├── add_rms_norm_def.cpp          # 算子原型注册
│   ├── add_rms_norm_infershape.cpp   # Shape推导
│   └── arch32/                        # Ascend910B (DAV_2201)
│       ├── add_rms_norm_tiling.cpp   # Tiling实现
│       └── add_rms_norm_tiling.h     # Tiling辅助定义
├── op_kernel/
│   ├── add_rms_norm_arch32.cpp       # Kernel入口（模板实例化）
│   └── arch32/                        # Ascend910B (DAV_2201)
│       ├── add_rms_norm.h            # Kernel实现
│       ├── add_rms_norm_tiling_data.h
│       └── add_rms_norm_tiling_key.h
├── op_api/
│   ├── aclnn_add_rms_norm.h          # L2 API 头文件
│   ├── aclnn_add_rms_norm.cpp        # L2 API 实现
│   ├── add_rms_norm.h                # L0 API 头文件
│   └── add_rms_norm.cpp              # L0 API 实现
└── tests/
    ├── ut/
    │   └── op_host/                   # Host侧UT
    └── st/                            # ST测试
```

### 2.3 运行视图

**数据流（单行处理）**：

```
GM (Global Memory)
  │
  │ DataCopyPad: GM(x1) -> UB(x1Buf)
  │ DataCopyPad: GM(x2) -> UB(x2Buf)
  │ DataCopyPad: GM(gamma) -> UB(gammaBuf)   // 仅首次或需要时
  ▼
UB (Unified Buffer)
  │
  │ Step1: Add(x1Buf, x2Buf) -> xBuf        // 残差连接
  │ Step2: Mul(xBuf, xBuf) -> squareBuf      // x^2 (fp32)
  │         ReduceSum(squareBuf) -> sumScalar  // sum(x^2)
  │         sumScalar / H + eps -> variance
  │         Sqrt(variance) -> rms
  │         Reciprocal(rms) -> invRms          // 1/rms
  │ Step3: Mul(xBuf, invRms) -> normBuf       // x / rms
  │         Mul(normBuf, gammaBuf) -> yBuf     // y = (x/rms) * gamma
  ▼
UB (Unified Buffer)
  │
  │ DataCopyPad: UB(yBuf) -> GM(y)
  │ DataCopyPad: UB(xBuf) -> GM(x)
  ▼
GM (Global Memory)
```

**执行流程**：

```
aclnnAddRmsNormGetWorkspaceSize()
     │
     ├──> op_host/add_rms_norm_def.cpp: 获取算子定义
     ├──> op_host/arch32/add_rms_norm_tiling.cpp: 计算 Tiling 参数
     │     ├── 获取 inputShape, hiddenSize, totalRows
     │     ├── 计算多核切分（按行分配）
     │     ├── 计算 UB 切分（chunk 大小）
     │     └── 生成 TilingData + TilingKey
     │
     ▼
aclnnAddRmsNorm()
     │
     ├──> 加载 Kernel 二进制
     ├──> 传递 TilingData 到 Device
     │
     ▼
NPU Device 执行
     ├──> 读取 TilingData
     ├──> 按行遍历：
     │     ├── GM -> UB 搬入 x1[row], x2[row], gamma
     │     ├── Compute: Add -> Square -> ReduceSum -> Sqrt -> Normalize -> Scale
     │     └── UB -> GM 写回 y[row], x[row]
     └──> 完成
```

### 2.4 用户视图

| 调用方式 | 说明 |
|---------|------|
| **ACLNN 调用** | 通过 aclnnAddRmsNorm 接口直接调用 |

**典型使用流程**：

```
aclnnAddRmsNormGetWorkspaceSize() -> 分配workspace -> aclnnAddRmsNorm() 执行Kernel
```

---

## 3. 实现方案

### 3.1 算子特性分析

**关键特征**：
- 归约维度固定为最后一维（hidden_size），即 axis = -1
- 3D 抽象：将输入 shape `[batch, seq_len, hidden_size]` 或 `[N, hidden_size]` 统一为 `(totalRows, hiddenSize)`
- 归约为 AR 模板（A0=1），每行的 hidden_size 个元素归约为一个标量（rms）
- 融合特点：Add 结果在 UB 中直接供 RmsNorm 使用，同时写回 GM

**核心设计决策**：
- 多核切分维度：按行（totalRows）切分，每核处理若干行
- UB 切分维度：按 hidden_size 切分（当 hidden_size 过大时分 chunk）
- 每行独立计算，行间无数据依赖，天然支持多核并行

### 3.2 模板划分总览

**模板参数定义**：

| 参数 | 类型 | 取值范围 | 说明 |
|-----|------|---------|------|
| D_T_X | DataType | {C_DT_FLOAT16, C_DT_BF16, C_DT_FLOAT} | 输入数据类型 |
| NEED_CHUNK | BOOL | {0, 1} | 是否需要对 hidden_size 分 chunk |

**模板划分表**：

| 模板 | 触发条件 | 模板参数 | 适用场景 |
|-----|---------|---------|---------|
| 模板一（全载） | hidden_size 能完整放入 UB | `D_T_X=dtype, NEED_CHUNK=0` | 小到中等 hidden_size |
| 模板二（分载） | hidden_size 超出 UB 容量 | `D_T_X=dtype, NEED_CHUNK=1` | 大 hidden_size（> 8192 左右） |

### 3.3 TilingData 结构体

**文件位置**：`op_kernel/arch32/add_rms_norm_tiling_data.h`

```cpp
struct AddRmsNormTilingData {
    int64_t totalRows = 0;        // 总行数（batch * seq_len 或 N）
    int64_t hiddenSize = 0;       // 最后一维大小 H
    int64_t rowsPerCore = 0;      // 每核处理行数
    int64_t tailRows = 0;         // 尾核处理行数
    int64_t chunkSize = 0;        // 分chunk时每chunk元素数（全载时 = hiddenSize）
    int64_t chunkNum = 0;         // chunk数量（全载时 = 1）
    int64_t tailChunkSize = 0;    // 最后一个chunk的元素数
    float epsilon = 0.0f;         // 防除零常数
};
```

### 3.4 TilingKey 定义

**文件位置**：`op_kernel/arch32/add_rms_norm_tiling_key.h`

```cpp
#include "ascendc/host_api/tiling/template_argument.h"

ASCENDC_TPL_ARGS_DECL(AddRmsNorm,
    ASCENDC_TPL_DATATYPE_DECL(D_T_X, C_DT_FLOAT16, C_DT_BF16, C_DT_FLOAT, ASCENDC_TPL_INPUT(0)),
    ASCENDC_TPL_BOOL_DECL(NEED_CHUNK, false, true)
);

ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(NEED_CHUNK, false, true)
    ),
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_BF16),
        ASCENDC_TPL_BOOL_SEL(NEED_CHUNK, false, true)
    ),
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_FLOAT),
        ASCENDC_TPL_BOOL_SEL(NEED_CHUNK, false, true)
    ),
);
```

---

### 3.5 模板一：全载模式（NEED_CHUNK=0）

#### 3.5.1 触发条件

UB 可容纳一整行 hidden_size 的全部 buffer。判定公式：

```
全载条件：totalBufferPerRow <= UB_SIZE

totalBufferPerRow 计算（以 fp16 输入为例，中间用 fp32）：
  x1Buf:      hiddenAligned * sizeof(half)     // 输入x1
  x2Buf:      hiddenAligned * sizeof(half)     // 输入x2
  xBufFp32:   hiddenAligned * sizeof(float)    // Add结果（fp32）
  squareBuf:  hiddenAligned * sizeof(float)    // x^2（fp32）
  gammaBuf:   hiddenAligned * sizeof(half)     // gamma
  yBuf:       hiddenAligned * sizeof(half)     // 输出y
  xOutBuf:    hiddenAligned * sizeof(half)     // 输出x（Cast回原dtype）
  reduceTmp:  max(4096, tmpBufSize)            // ReduceSum工作区

其中 hiddenAligned = CeilAlign(hiddenSize, 32 / sizeof(T))

对于 fp32 输入（无需Cast），buffer 更少。
```

#### 3.5.2 Host 侧 Tiling

**文件**: `op_host/arch32/add_rms_norm_tiling.cpp`

```cpp
#include "../../op_kernel/arch32/add_rms_norm_tiling_key.h"
#include "../../op_kernel/arch32/add_rms_norm_tiling_data.h"

static ge::graphStatus AddRmsNormTilingFunc(gert::TilingContext* context)
{
    // 1. 获取平台信息
    uint64_t ubSize;
    int64_t coreNum;
    GetPlatformInfo(context, ubSize, coreNum);

    // 2. 获取输入信息
    auto inputDesc = context->GetInputDesc(0);   // x1
    ge::DataType dtype = inputDesc->GetDataType();
    auto inputShape = context->GetInputShape(0)->GetStorageShape();
    int64_t ndim = inputShape.GetDimNum();
    int64_t hiddenSize = inputShape.GetDim(ndim - 1);
    int64_t totalRows = inputShape.GetShapeSize() / hiddenSize;

    // 3. 获取 epsilon 属性
    float epsilon = *context->GetAttrs()->GetFloat(0);

    // 4. 计算 UB 切分
    int64_t typeSize = (dtype == ge::DT_FLOAT) ? 4 : 2;
    int64_t hiddenAligned = CeilAlign(hiddenSize, 32 / typeSize);
    int64_t bufferTotal = CalcTotalBufferSize(hiddenAligned, dtype);
    bool needChunk = (bufferTotal > static_cast<int64_t>(ubSize));

    int64_t chunkSize, chunkNum, tailChunkSize;
    if (!needChunk) {
        chunkSize = hiddenSize;
        chunkNum = 1;
        tailChunkSize = hiddenSize;
    } else {
        // 按 UB 容量反算单次可处理的最大 hidden 元素数
        chunkSize = CalcMaxChunkSize(ubSize, dtype);
        chunkNum = CeilDiv(hiddenSize, chunkSize);
        tailChunkSize = hiddenSize - (chunkNum - 1) * chunkSize;
    }

    // 5. 多核切分（按行）
    int64_t rowsPerCore = CeilDiv(totalRows, coreNum);
    int64_t usedCoreNum = CeilDiv(totalRows, rowsPerCore);
    int64_t tailRows = totalRows - (usedCoreNum - 1) * rowsPerCore;

    // 6. 填充 TilingData
    auto tiling = context->GetTilingData<AddRmsNormTilingData>();
    tiling->totalRows = totalRows;
    tiling->hiddenSize = hiddenSize;
    tiling->rowsPerCore = rowsPerCore;
    tiling->tailRows = tailRows;
    tiling->chunkSize = chunkSize;
    tiling->chunkNum = chunkNum;
    tiling->tailChunkSize = tailChunkSize;
    tiling->epsilon = epsilon;

    context->SetBlockDim(usedCoreNum);

    // 7. 设置 TilingKey
    uint32_t dTypeX = static_cast<uint32_t>(dtype);
    uint32_t needChunkVal = needChunk ? 1 : 0;
    ASCENDC_TPL_SEL_PARAM(context, dTypeX, needChunkVal);

    return ge::GRAPH_SUCCESS;
}
```

#### 3.5.3 Kernel 侧模板实例化

**文件**: `op_kernel/add_rms_norm_arch32.cpp`

```cpp
#include "arch32/add_rms_norm_tiling_key.h"
#include "arch32/add_rms_norm_tiling_data.h"
#include "arch32/add_rms_norm.h"

template<typename D_T_X, bool NEED_CHUNK>
__global__ __aicore__ void add_rms_norm(
    GM_ADDR x1, GM_ADDR x2, GM_ADDR gamma,
    GM_ADDR y, GM_ADDR x_out,
    GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(AddRmsNormTilingData);
    GET_TILING_DATA_WITH_STRUCT(AddRmsNormTilingData, tilingData, tiling);

    KernelAddRmsNorm<D_T_X, NEED_CHUNK> op;
    op.Init(x1, x2, gamma, y, x_out, tilingData);
    op.Process();
}
```

#### 3.5.4 API 映射

| 计算步骤 | Ascend C API | 输入 | 输出 | 说明 |
|---------|-------------|------|------|------|
| 数据搬入 x1 | DataCopyPad | GM(x1) | UB(x1Buf) | 搬入一行 x1 |
| 数据搬入 x2 | DataCopyPad | GM(x2) | UB(x2Buf) | 搬入一行 x2 |
| 数据搬入 gamma | DataCopyPad | GM(gamma) | UB(gammaBuf) | 搬入 gamma（可复用） |
| 残差连接 | Add | UB(x1Buf), UB(x2Buf) | UB(xBuf) | x = x1 + x2 |
| 精度提升（非fp32） | Cast | UB(xBuf) half | UB(xFp32Buf) float | fp16/bf16 -> fp32 |
| 求平方 | Mul | UB(xFp32Buf), UB(xFp32Buf) | UB(squareBuf) | x^2 |
| 求和 | ReduceSum | UB(squareBuf) | UB(sumScalar) | sum(x^2) |
| 求均值+eps | Muls + Adds | UB(sumScalar) | UB(variance) | sum/H + eps |
| 开方 | Sqrt | UB(variance) | UB(rms) | sqrt(variance) |
| 求倒数 | Reciprocal | UB(rms) | UB(invRms) | 1/rms |
| 归一化 | Muls(广播乘) | UB(xFp32Buf), invRms | UB(normBuf) | x * invRms |
| gamma 精度提升（非fp32） | Cast | UB(gammaBuf) half | UB(gammaFp32) float | gamma -> fp32 |
| 缩放 | Mul | UB(normBuf), UB(gammaFp32) | UB(yFp32Buf) | norm * gamma |
| 精度回退 y（非fp32） | Cast | UB(yFp32Buf) float | UB(yBuf) half | fp32 -> fp16/bf16 |
| 精度回退 x（非fp32） | Cast | UB(xFp32Buf) float | UB(xOutBuf) half | fp32 -> fp16/bf16（输出残差和） |
| 写回 y | DataCopyPad | UB(yBuf) | GM(y) | 写回归一化结果 |
| 写回 x | DataCopyPad | UB(xOutBuf) | GM(x_out) | 写回残差和 |

#### 3.5.5 数据流设计

```
逐行处理（每次处理一行 hiddenSize 个元素）：

1. DataCopyPad: GM(x1[row]) -> UB(x1Buf)
2. DataCopyPad: GM(x2[row]) -> UB(x2Buf)
3. (首行) DataCopyPad: GM(gamma) -> UB(gammaBuf)
4. Add: UB(x1Buf) + UB(x2Buf) -> UB(xBuf)          // 残差和（原dtype）
5. [非fp32] Cast: UB(xBuf) -> UB(xFp32Buf)          // 提升到fp32
6. Mul: UB(xFp32Buf) * UB(xFp32Buf) -> UB(squareBuf) // x^2
7. ReduceSum: UB(squareBuf) -> sumScalar              // sum(x^2)
8. sumScalar / H + eps -> variance                     // 标量计算
9. Sqrt(variance) -> rms
10. Reciprocal(rms) -> invRms
11. Muls: UB(xFp32Buf) * invRms -> UB(normBuf)       // 广播乘
12. [非fp32] Cast: UB(gammaBuf) -> UB(gammaFp32)
13. Mul: UB(normBuf) * UB(gammaFp32) -> UB(yFp32Buf) // 缩放
14. [非fp32] Cast: UB(yFp32Buf) -> UB(yBuf)          // 回退
15. [非fp32] Cast: UB(xFp32Buf) -> UB(xOutBuf)       // 回退
16. DataCopyPad: UB(yBuf) -> GM(y[row])
17. DataCopyPad: UB(xOutBuf) -> GM(x_out[row])
```

#### 3.5.6 内存管理

**fp16/bf16 输入场景（最大 UB 开销）**：

| 内存区域 | 大小计算 | 说明 |
|---------|---------|------|
| x1Buf (half) | `hiddenAligned * 2` | 输入 x1 |
| x2Buf (half) | `hiddenAligned * 2` | 输入 x2 |
| xFp32Buf (float) | `hiddenAligned * 4` | Add 结果提升到 fp32，也用于归一化中间值 |
| squareBuf (float) | `hiddenAligned * 4` | x^2，可与 x1Buf+x2Buf 复用（生命周期不重叠） |
| gammaBuf (half) | `hiddenAligned * 2` | gamma 权重 |
| gammaFp32 (float) | `hiddenAligned * 4` | gamma 提升到 fp32，可与 squareBuf 复用 |
| yBuf (half) | `hiddenAligned * 2` | 输出 y，可与 x1Buf 复用 |
| xOutBuf (half) | `hiddenAligned * 2` | 输出 x，可与 x2Buf 复用 |
| reduceTmp (float) | `max(4096, tmpBufSize)` | ReduceSum 工作区 |
| sumScalar (float) | `32` | 标量结果（32 字节对齐） |

**Buffer 复用策略**（减少 UB 占用）：

```
时序分析：
Phase 1 (搬入):   x1Buf, x2Buf 使用
Phase 2 (Add):    x1Buf, x2Buf 读 -> xFp32Buf 写
Phase 3 (Cast):   xFp32Buf 使用（x1Buf, x2Buf 生命周期结束）
Phase 4 (Square): xFp32Buf 读 -> squareBuf 写（可复用 x1Buf+x2Buf 空间）
Phase 5 (Reduce): squareBuf 读 -> sumScalar（squareBuf 生命周期结束）
Phase 6 (Norm):   xFp32Buf 读 -> normBuf（可复用 squareBuf 空间）
Phase 7 (Scale):  normBuf, gammaFp32 -> yFp32Buf
Phase 8 (Cast):   yFp32Buf -> yBuf, xFp32Buf -> xOutBuf
Phase 9 (搬出):   yBuf, xOutBuf 读

复用方案：
- squareBuf 复用 x1Buf + x2Buf 的空间（Phase 4 时二者已无用）
- gammaFp32 复用 squareBuf 空间（Phase 6 时 squareBuf 已无用）
- yBuf 复用 x1Buf 空间
- xOutBuf 复用 x2Buf 空间
```

**优化后 UB 总量估算（fp16 输入）**：

```
固定占用 = xFp32Buf + gammaBuf + reduceTmp + sumScalar
         = hiddenAligned*4 + hiddenAligned*2 + max(4096, tmpBufSize) + 32

可复用占用 = max(x1Buf+x2Buf, squareBuf, gammaFp32, yBuf+xOutBuf)
           = hiddenAligned * 4  (squareBuf 最大)

总计约 = hiddenAligned * 10 + reduceTmp + 32
```

以 UB = 192KB = 196608 字节，hiddenAligned 上限约 19000（fp16 输入）。
考虑 reduceTmp 约 4KB，全载阈值约 hiddenSize <= 19000。

**fp32 输入场景**：无需 Cast，buffer 更少，全载阈值更大。

**Workspace**: 0（不需要 Global Memory workspace）

---

### 3.6 模板二：分载模式（NEED_CHUNK=1）

#### 3.6.1 触发条件

hidden_size 对应的 buffer 总量超出 UB 容量，需按 hidden_size 维度分 chunk。

#### 3.6.2 Host 侧 Tiling

```cpp
// op_host/arch32/add_rms_norm_tiling.cpp
// 在全载判定失败时进入此分支
int64_t chunkSize = CalcMaxChunkSize(ubSize, dtype);
// chunkSize 按 32 字节对齐
int64_t chunkNum = CeilDiv(hiddenSize, chunkSize);
int64_t tailChunkSize = hiddenSize - (chunkNum - 1) * chunkSize;
uint32_t needChunkVal = 1;
ASCENDC_TPL_SEL_PARAM(context, dTypeX, needChunkVal);
```

#### 3.6.3 Kernel 侧分载处理

```cpp
// 分chunk处理一行的伪代码
template<typename T, bool NEED_CHUNK>
void KernelAddRmsNorm<T, NEED_CHUNK>::ProcessOneRow(int64_t rowIdx) {
    float sumSquare = 0.0f;

    // Pass 1: 逐 chunk 计算 Add + 写回 x + 累加 sum(x^2)
    for (int c = 0; c < chunkNum; c++) {
        int64_t curChunkSize = (c == chunkNum - 1) ? tailChunkSize : chunkSize;
        // 搬入 x1[row][chunkOffset], x2[row][chunkOffset]
        // Add -> xBuf
        // 写回 x_out[row][chunkOffset] (残差和)
        // Cast -> fp32 -> Square -> ReduceSum -> sumSquare += chunkSum
    }

    // 计算 invRms = 1 / sqrt(sumSquare / H + eps)
    float invRms = 1.0f / sqrt(sumSquare / hiddenSize + epsilon);

    // Pass 2: 逐 chunk 计算归一化 + 写回 y
    for (int c = 0; c < chunkNum; c++) {
        int64_t curChunkSize = (c == chunkNum - 1) ? tailChunkSize : chunkSize;
        // 重新搬入 x_out[row][chunkOffset]（从GM读回残差和）
        // 搬入 gamma[chunkOffset]
        // Cast -> fp32 -> Muls(invRms) -> Mul(gamma) -> Cast -> yBuf
        // 写回 y[row][chunkOffset]
    }
}
```

#### 3.6.4 API 映射

与模板一相同的 API，区别在于：
- 每次处理 chunkSize 而非整行 hiddenSize
- Pass 1 计算 Add + 累加 sum(x^2) + 写回 x
- Pass 2 重新读入 x，计算归一化 + 写回 y
- 标量 invRms 在两趟之间计算

#### 3.6.5 数据流设计

```
Pass 1（逐 chunk）：
  1. DataCopyPad: GM(x1[row][chunk]) -> UB(x1Buf)
  2. DataCopyPad: GM(x2[row][chunk]) -> UB(x2Buf)
  3. Add: x1Buf + x2Buf -> xBuf
  4. Cast(if needed): xBuf -> xFp32Buf
  5. DataCopyPad: UB(xBuf) -> GM(x_out[row][chunk])   // 写回残差和
  6. Mul: xFp32Buf * xFp32Buf -> squareBuf
  7. ReduceSum: squareBuf -> chunkSum
  8. sumSquare += chunkSum                              // 累加

标量计算：invRms = 1/sqrt(sumSquare/H + eps)

Pass 2（逐 chunk）：
  1. DataCopyPad: GM(x_out[row][chunk]) -> UB(xBuf)    // 重新读入残差和
  2. DataCopyPad: GM(gamma[chunk]) -> UB(gammaBuf)
  3. Cast(if needed): xBuf, gammaBuf -> fp32
  4. Muls: xFp32Buf * invRms -> normBuf
  5. Mul: normBuf * gammaFp32 -> yFp32Buf
  6. Cast(if needed): yFp32Buf -> yBuf
  7. DataCopyPad: UB(yBuf) -> GM(y[row][chunk])
```

#### 3.6.6 内存管理

分载模式下每次只处理 chunkSize 个元素，buffer 大小按 chunkSize 计算。
UB 总量控制在 UB_SIZE 以内。额外开销：一个 float 标量 sumSquare 用于跨 chunk 累加。

---

## 4. 性能优化

### 4.1 并行策略

**多核并行**：
- 按行（totalRows）切分到多个 AI Core
- 使用 `GetCoreNumAiv()` 动态获取核数，禁止写死
- 每核处理 `rowsPerCore = CeilDiv(totalRows, coreNum)` 行
- 尾核处理 `tailRows` 行（可能小于 rowsPerCore）

**核内并行**：
- 逐行串行处理（行间有独立性但受限于单核流水线）
- 利用向量化 API（Add、Mul、Cast）对行内 hiddenSize 元素并行

### 4.2 流水线设计

**全载模式**：
- gamma 仅需搬入一次，后续行复用（生命周期跨行）
- 输入输出使用 Pipe 管理（inQueueX1、inQueueX2、outQueueY、outQueueX）
- Buffer 复用减少 UB 占用，提升有效带宽

**分载模式**：
- Pass 1 和 Pass 2 之间的标量计算作为流水线 barrier
- 每趟内的 chunk 处理可利用 Pipe 流水

### 4.3 融合收益

相比分离的 Add + RmsNorm：
- 减少 x（残差和）的一次 GM 写 + 一次 GM 读
- 对于 fp16, shape=[1, 4096, 4096]：节省 4096 * 4096 * 2 = 32MB 带宽

---

## 5. 风险评估

### 5.1 API 风险

| 风险项 | 说明 |
|--------|------|
| ReduceSum 精度 | fp32 ReduceSum 在 Ascend910B 上精度良好，无已知问题 |
| Cast bf16 支持 | bf16 <-> fp32 Cast 在 DAV_2201 上已验证可用 |

### 5.2 精度风险

| 风险项 | 等级 | 说明 |
|--------|------|------|
| fp16 中间溢出 | 低 | 已通过提升到 fp32 计算缓解 |
| ReduceSum 累加顺序 | 低 | 使用 ReduceSum 简化接口，单行内累加顺序固定，确定性有保证 |
| 分载模式精度 | 低 | 跨 chunk 的 sumSquare 使用 fp32 标量累加，精度无损 |

### 5.3 应对措施

1. **中间精度提升**：fp16/bf16 输入一律提升到 fp32 计算，结果再 Cast 回原 dtype
2. **确定性计算**：每行内的 ReduceSum 使用固定的累加顺序（API 内部保证），分载模式下 chunk 累加也是固定顺序
3. **UB 边界保护**：所有 buffer 大小按 32 字节对齐，DataCopyPad 处理非对齐数据

---

## 6. 交付件清单

**必需**：

| 文件 | 位置 | 说明 |
|------|------|------|
| `add_rms_norm_def.cpp` | `op_host/` | 算子原型注册 |
| `add_rms_norm_infershape.cpp` | `op_host/` | Shape 推导 |
| `add_rms_norm_tiling.cpp` | `op_host/arch32/` | Tiling 实现 |
| `add_rms_norm_tiling_data.h` | `op_kernel/arch32/` | TilingData 结构体 |
| `add_rms_norm_tiling_key.h` | `op_kernel/arch32/` | TilingKey 模板参数 |
| `add_rms_norm_arch32.cpp` | `op_kernel/` | Kernel 入口 |
| `add_rms_norm.h` | `op_kernel/arch32/` | Kernel 实现 |
| `CMakeLists.txt` | 根目录 | 构建配置 |
| UT 测试 | `tests/ut/` | op_host 单元测试 |
| ST 测试 | `tests/st/` | 系统测试 |

**可选**：

| 文件 | 位置 | 说明 |
|------|------|------|
| `aclnn_add_rms_norm.h/cpp` | `op_api/` | L2 API |
| `add_rms_norm.h/cpp` | `op_api/` | L0 API |

---

## 7. 迭代规划

| 迭代 | 目标 | 代码开发 | UT开发 | ST用例 |
|------|------|---------|--------|-------|
| 迭代一 | 骨架搭建 | 全载模式 + fp16 单 dtype | op_host Tiling 核心路径 UT | L0 标准用例（基础 shape + fp16） |
| 迭代二 | 策略整合 | 全载 + 分载两个 TilingKey + fp16 | Tiling 分支覆盖（全载/分载） | 多 shape 用例（fp16，含大小 hidden_size） |
| 迭代三 | 全量覆盖 | 全 dtype（fp16+bf16+fp32）+ 边界处理 | 全覆盖 UT | 全 dtype + 边界 case |

---

## 8. 需求追溯

| 需求编号 | 需求描述 | 设计映射 |
|---------|---------|---------|
| REQ-01 | 支持 Add + RmsNorm 融合计算 | 3.5 模板一（全载）+ 3.6 模板二（分载），数据流设计中 Step1-3 |
| REQ-02 | 支持 float16 数据类型 | 3.2 模板参数 D_T_X=C_DT_FLOAT16，3.5.4 API 映射含 Cast |
| REQ-03 | 支持 bfloat16 数据类型 | 3.2 模板参数 D_T_X=C_DT_BF16，同 fp16 路径 |
| REQ-04 | 支持 float32 数据类型 | 3.2 模板参数 D_T_X=C_DT_FLOAT，无需 Cast |
| REQ-05 | 双输出（y 和 x） | 3.5.5 数据流中 Step16-17 写回双输出 |
| REQ-06 | ACLNN 接口可用 | 2.1 op_api 模块，6 交付件清单 |
| REQ-07 | 确定性计算 | 5.3 应对措施第2点，ReduceSum 固定累加顺序 |
| REQ-08 | 在 Ascend910B 上运行 | 1.1 目标芯片 Ascend910B / arch32 |
