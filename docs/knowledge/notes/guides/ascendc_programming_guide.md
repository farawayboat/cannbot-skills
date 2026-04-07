<!-- @file: ascendc_programming_guide.md
     @topic: programming_model, regbase, pipeline, spmd, dtype
     @agents: master_agent
     @platform: all -->
# Ascend C 编程模型指南

本文档为 AI 代码生成 Agent 提供 Ascend C 编程模型的核心概念参考。

<!-- @keywords: Ascend C, 编程语言, AI处理器, C++扩展, SPMD, pipeline, 向量计算, 矩阵计算, 高性能算子, CANN -->
## 1. 概述

Ascend C 是华为昇腾 AI 处理器的算子编程语言，基于 C/C++ 扩展，用于在 AI Core 上实现高性能算子。

**核心特性：**
- 基于 C/C++ 语法扩展，学习门槛低
- SPMD（Single Program Multiple Data）编程模型
- 多级内存层次管理
- 流水线并行（Pipeline）执行
- 向量（Vector）和矩阵（Cube）双计算单元

<!-- @keywords: AI Core, 硬件架构, GlobalTensor, LocalTensor, UB, L1 Buffer, L0, MTE, Global Memory, 内存层次 -->
## 2. 硬件架构

每个 AI Core 包含 Scalar/Vector/Cube 计算单元和 MTE 数据搬运引擎。完整的硬件规格（AI Core 结构图、各芯片内存容量、MTE 引擎详情）见 `hardware_spec.md`。

**编程视角的关键内存区域：**

- **Global Memory (GM)**: 全局内存（HBM），所有 AI Core 共享，通过 `GlobalTensor` 访问
- **Unified Buffer (UB)**: 统一缓存，每个 AI Core 私有，是向量计算的主要工作区，通过 `LocalTensor` 访问
- **L1 Buffer**: 一级缓存，主要供 Cube 单元使用
- **L0A/L0B/L0C**: Cube 单元内部的寄存器级缓存

<!-- @keywords: SPMD, 并行模型, block索引, blockIdx, GetBlockIdx, 多核并行, 核函数签名, GM_ADDR, __global__, __aicore__, AIV, AIC, KERNEL_TYPE -->
## 3. SPMD 并行模型

### 3.1 多核并行

Ascend C 采用 SPMD 模型：**同一个核函数代码在多个 AI Core 上并行执行**，每个核通过 block 索引处理不同数据分片。

```cpp
// 获取当前核的 block 索引和总核数
uint32_t blockIdx = GetBlockIdx();
// blockDim 由 host 端 Tiling 计算后通过 SetBlockDim() 设置
```

### 3.2 核函数签名

核函数是 AI Core 上执行的入口函数：

```cpp
// 标准核函数签名
extern "C" __global__ __aicore__ void op_name(
    GM_ADDR input1,      // 全局内存地址（输入）
    GM_ADDR input2,      // 全局内存地址（输入）
    GM_ADDR output,      // 全局内存地址（输出）
    GM_ADDR workspace,   // 工作空间
    GM_ADDR tiling       // Tiling 参数
)
```

**关键修饰符：**
- `__global__`: 标记为核函数（由 host 端调用）
- `__aicore__`: 标记在 AI Core 上执行
- `GM_ADDR`: 全局内存地址类型（实际为 `__gm__ uint8_t*`）
- `extern "C"`: C 链接，避免 C++ name mangling

### 3.3 任务类型

```cpp
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);  // 仅使用向量单元（最常见）
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIC_ONLY);  // 仅使用 Cube 单元
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_AIV); // 混合模式
```

<!-- @keywords: regbase, membase, VEC_SCOPE, RegTensor, MaskReg, DataCopy, LoadDist, StoreDist, Cast, MicroAPI, TQue, TBuf, CopyIn, CopyOut, pipeline范式 -->
## 4. 编程范式

### 4.1 regbase 范式（ascend950）

ascend950 平台使用 **regbase** 命令式范式，通过 MicroAPI 在 `__VEC_SCOPE__` 内操作 RegTensor/MaskReg：

```cpp
// 示例：abs_regbase.h - 命令式 MicroAPI 计算
template <typename T>
__aicore__ inline void ComputeAbs(
    __local_mem__ T* inAddr, __local_mem__ T* outAddr, uint32_t count)
{
    uint32_t VL = AscendC::VECTOR_REG_WIDTH / sizeof(float);
    uint16_t loopNum = (count + VL - 1) / VL;
    uint32_t sreg = count;

    __VEC_SCOPE__
    {
        RegTensor<float> vregIn, vregOut;
        RegTensor<T> vregT;
        MaskReg mask;

        for (uint16_t i = 0; i < loopNum; i++) {
            mask = UpdateMask<float>(sreg);
            if constexpr (!IsSameType<T, float>::value) {
                DataCopy<T, LoadDist::DIST_UNPACK_B16>(vregT, inAddr + i * VL);
                Cast<float, T, CAST_B16_TO_B32>(vregIn, vregT, mask);
            } else {
                DataCopy(vregIn, inAddr + i * VL);
            }
            Abs(vregOut, vregIn, mask);
            if constexpr (!IsSameType<T, float>::value) {
                Cast<T, float, CAST_B32_TO_B16>(vregT, vregOut, mask);
                DataCopy<T, StoreDist::DIST_PACK_B32>(outAddr + i * VL, vregT, mask);
            } else {
                DataCopy(outAddr + i * VL, vregOut, mask);
            }
        }
    }
}
```

**regbase 范式的核心组件：**
- `__VEC_SCOPE__`: 向量计算域，所有 RegTensor/MaskReg 必须在其中声明
- `RegTensor<T>`: 向量寄存器
- `MaskReg`: 控制有效元素的掩码寄存器
- `UpdateMask<T>(sreg)`: 动态生成掩码
- `DataCopy<T, LoadDist::*>`: 数据加载（DIST_UNPACK_B16 / DIST_NORM / DIST_BRC_B32）
- `DataCopy<T, StoreDist::*>`: 数据存储（DIST_PACK_B32 / DIST_NORM）
- `Cast<DstT, SrcT, CastTrait>`: 类型转换
- MicroAPI 计算指令：`Add`, `Mul`, `Abs`, `Sqrt`, `Div` 等

**regbase 在核函数中的使用：**

```cpp
// 一元 elementwise 算子
extern "C" __global__ __aicore__ void abs(GM_ADDR x, GM_ADDR y,
                                          GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT(AbsTilingData);
    GET_TILING_DATA_WITH_STRUCT(AbsTilingData, tilingData, tiling);

    TPipe pipe;
    if (TILING_KEY_IS(101UL)) {
        AbsRegbase<DTYPE_X> op;
        op.Init(x, y, &tilingData);
        op.Process();
    }
}
```

### 4.2 membase 范式（手写 membase）

较早的算子或复杂算子仍使用手写的 membase 风格：

```cpp
template <typename T>
class KernelXxx {
public:
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, TilingData* tiling);
    __aicore__ inline void Process();
private:
    __aicore__ inline void CopyIn(int32_t loopIdx);
    __aicore__ inline void Compute(int32_t loopIdx);
    __aicore__ inline void CopyOut(int32_t loopIdx);

    TPipe pipe;
    TQue<QuePosition::VECIN, BUFFER_NUM> inQueue;
    TQue<QuePosition::VECOUT, BUFFER_NUM> outQueue;
    GlobalTensor<T> xGm, yGm;
};

// Process 方法：CopyIn → Compute → CopyOut 循环
template <typename T>
void KernelXxx<T>::Process() {
    for (int32_t i = 0; i < loopCount; i++) {
        CopyIn(i);
        Compute(i);
        CopyOut(i);
    }
}
```

### 4.3 两种范式对比

| 特性 | regbase 范式（ascend950） | membase 范式（ascend910b） |
|------|--------------------------|--------------------------------|
| 计算域 | `__VEC_SCOPE__` + RegTensor + MaskReg | TQue/TBuf + LocalTensor |
| 数据搬运 | DataCopy with LoadDist/StoreDist | DataCopy/DataCopyPad |
| 同步 | `__VEC_SCOPE__` 自动流水 | 手动 EnQue/DeQue 或 HardEvent |
| 计算指令 | MicroAPI (Add/Mul/Cast/...) | AscendC (Add/Mul/Cast/...) |
| 适用场景 | ascend950 所有算子 | ascend910b 所有算子 |
| 半精度处理 | LoadDist::DIST_UNPACK_B16 + CastTrait | Cast(fp16→fp32) 显式转换 |

<!-- @keywords: kernel分发, TILING_KEY_IS, elementwise, broadcast, schMode, TilingKey, 分发策略, 二元广播, 一元算子 -->
## 5. Kernel 分发模式

### 5.1 Elementwise 分发（一元/多元逐元素）

适用于输入输出 shape 相同的逐元素运算：

```cpp
// 通过 TILING_KEY_IS 分发到对应的 kernel 实现
if (TILING_KEY_IS(101UL)) {
    XxxRegbase<DTYPE_X> op;
    op.Init(x, y, &tilingData);
    op.Process();
}
```

### 5.2 Broadcast 分发（二元广播）

适用于两个输入可能需要广播的二元运算：

```cpp
// schMode 由 Tiling 端计算并通过 TilingKey 传递
template <uint64_t schMode>
__global__ __aicore__ void add(GM_ADDR x1, GM_ADDR x2, GM_ADDR y, ...) {
    AddRegbase<DTYPE_X1> op;
    op.Init(x1, x2, y, tiling);
    op.Process();
}
```

<!-- @keywords: dtype, FP32, FP16, BF16, INT8, INT32, bfloat16_t, half, ge::DataType, 数据类型, 半精度, 混合精度, Cast, DIST_UNPACK_B16 -->
## 6. 数据类型

### 6.1 支持的数据类型

| 类型 | C++ 类型 | ge::DataType | 字节数 |
|------|---------|-------------|--------|
| FP32 | `float` | `ge::DT_FLOAT` | 4 |
| FP16 | `half` | `ge::DT_FLOAT16` | 2 |
| BF16 | `bfloat16_t` | `ge::DT_BF16` | 2 |
| INT8 | `int8_t` | `ge::DT_INT8` | 1 |
| INT16 | `int16_t` | `ge::DT_INT16` | 2 |
| INT32 | `int32_t` | `ge::DT_INT32` | 4 |
| INT64 | `int64_t` | `ge::DT_INT64` | 8 |
| UINT8 | `uint8_t` | `ge::DT_UINT8` | 1 |
| BOOL | `bool` (→`int8_t`) | `ge::DT_BOOL` | 1 |

### 6.2 dtype 与计算精度

- 半精度类型（FP16、BF16）通常需要**提升到 FP32 进行计算**后再转回
- regbase：通过 `LoadDist::DIST_UNPACK_B16` 加载 + `Cast<float, T, CAST_B16_TO_B32>` 转换
- membase：通过 `Cast(dst, src, RoundMode::CAST_NONE, count)` 显式转换

<!-- @keywords: TilingData, TilingKey, REGISTER_TILING_DEFAULT, GET_TILING_DATA_WITH_STRUCT, TILING_KEY_IS, EleBaseTilingData, tiling参数, host端, kernel端 -->
## 7. Tiling 数据传递

### 7.1 TilingData 结构

Host 端的 Tiling 参数通过结构体传递到 Kernel：

```cpp
// op_kernel/xxx_struct.h 中定义
namespace XxxNs {
struct XxxTilingData {
    EleBaseTilingData baseTiling;  // 基础 tiling 数据（blockNum, totalLength 等）
    float alpha;                   // 自定义属性
    float beta;                    // 自定义属性
};
}
```

### 7.2 Kernel 端读取 Tiling

```cpp
// 注册并获取 tiling 数据
REGISTER_TILING_DEFAULT(XxxTilingData);
GET_TILING_DATA_WITH_STRUCT(XxxTilingData, tilingData, tiling);
// 使用：tilingData.baseTiling, tilingData.alpha, ...
```

### 7.3 TilingKey 分发

TilingKey 用于区分不同的计算路径（如不同 dtype、不同策略）：

```cpp
if (TILING_KEY_IS(101UL)) {
    // BF16 路径
    XxxRegbase<bfloat16_t> op;
    op.Init(x, y, &tilingData);
    op.Process();
} else if (TILING_KEY_IS(102UL)) {
    // 其他 dtype 路径
    XxxRegbase<DTYPE_X> op;
    op.Init(x, y, &tilingData);
    op.Process();
}
```

<!-- @keywords: 宏, API, TPipe, GlobalTensor, LocalTensor, DTYPE_X, GetBlockIdx, KERNEL_TASK_TYPE_DEFAULT, GM_ADDR, TQue, TBuf, 常用API -->
## 8. 关键宏和 API 总览

| 宏/API | 用途 |
|--------|------|
| `__global__` | 标记核函数 |
| `__aicore__` | 标记 AI Core 函数 |
| `GM_ADDR` | 全局内存地址参数类型 |
| `KERNEL_TASK_TYPE_DEFAULT()` | 设置任务类型（AIV/AIC/MIX） |
| `REGISTER_TILING_DEFAULT()` | 注册 TilingData 类型 |
| `GET_TILING_DATA_WITH_STRUCT()` | 解析 tiling 数据 |
| `TILING_KEY_IS()` | 判断当前 TilingKey |
| `DTYPE_X`, `DTYPE_Y` | 编译时 dtype 类型宏 |
| `GetBlockIdx()` | 获取当前核索引 |
| `TPipe` | 管道管理对象 |
| `TQue<Pos, N>` | 队列（传统范式） |
| `TBuf<Pos>` | 缓冲区（传统范式） |
| `GlobalTensor<T>` | 全局内存 Tensor |
| `LocalTensor<T>` | 本地内存 Tensor |
