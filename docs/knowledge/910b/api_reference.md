<!-- @file: api_reference.md
     @topic: api, kernel, membase, ascend910b
     @agents: implementer, compile_debugger
     @platform: ascend910b -->
# ascend910b membase Kernel API Reference

> 本文件覆盖 ascend910b（及 ascend310p 等）membase 编程范式的 Kernel 侧 API。
> 消费者：implementer（ascend910b 算子）、compile_debugger
> 触发条件：spec.json 中 target_soc 含 ascend910b

> **⚠ 范式隔离警告**：本文件为 **membase（LocalTensor / TPipe）** 接口。
> CANN 官方文档（`ascendc_dev_guide/`）的 API 签名和约束**仅适用于本范式**。
> 如目标平台为 ascend950，请使用 `api_reference_regbase.md`（MicroAPI / RegTensor）。
> 两种范式的同名 API（Cast、DataCopy、PipeBarrier 等）签名和行为**完全不同**，详见 `common_pitfalls.md` §33。

membase 是 ascend910b（及 ascend310p 等）的编程范式，使用 TQue/TBuf 管理 UB 内存，通过 DataCopy 在 GM<->UB 间搬运数据，Tensor 级 API 进行计算。

<!-- @keywords: kernel_operator.h, extern "C", __global__, __aicore__, GM_ADDR, KERNEL_TASK_TYPE_DEFAULT, REGISTER_TILING_DEFAULT, GET_TILING_DATA, TILING_KEY_IS, 核函数入口 -->
## §1 核函数基础

```cpp
#include "kernel_operator.h"

// 核函数入口
extern "C" __global__ __aicore__ void func_name(GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling);

// 任务类型
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);      // 仅 AIV 核
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);   // AIV 混合模式（跨核通信）

// Tiling 数据读取
REGISTER_TILING_DEFAULT(TilingDataType);
GET_TILING_DATA(varName, tilingAddr);                          // ops-nn 宏定义风格
GET_TILING_DATA_WITH_STRUCT(Type, varName, tilingAddr);        // ops-math 裸 struct
GET_TILING_DATA_PTR_WITH_STRUCT(Type, varName, tilingAddr);    // 指针方式

// TilingKey 分发
if (TILING_KEY_IS(101UL)) { /* 变体 A */ }
else if (TILING_KEY_IS(102UL)) { /* 变体 B */ }
```

<!-- @keywords: TPipe, TQue, TBuf, VECIN, VECOUT, VECCALC, InitBuffer, AllocTensor, EnQue, DeQue, FreeTensor, LocalTensor, double-buffer, 内存管理 -->
## §2 内存管理：TPipe / TQue / TBuf

```cpp
using namespace AscendC;

// TPipe：membase 管理器
TPipe pipe;

// TQue：队列管理的 UB 缓冲区（用于 pipeline 重叠）
TQue<QuePosition::VECIN, BUFFER_NUM>  inQueue;      // 输入队列
TQue<QuePosition::VECOUT, BUFFER_NUM> outQueue;     // 输出队列
constexpr int32_t BUFFER_NUM = 1;  // 1=无重叠, 2=double-buffer 重叠

pipe.InitBuffer(inQueue, BUFFER_NUM, bufferSize);    // 初始化队列
pipe.InitBuffer(outQueue, BUFFER_NUM, bufferSize);

// TBuf：非队列管理的 UB 缓冲区（用于临时计算）
TBuf<TPosition::VECCALC> calcBuf;
pipe.InitBuffer(calcBuf, bufferSize);
```

**TQue 生命周期**（三阶段 membase）：

```cpp
// === Stage 1: CopyIn ===
LocalTensor<T> xLocal = inQueue.AllocTensor<T>();       // 分配
DataCopy(xLocal, xGm[offset], count);                   // GM -> UB
inQueue.EnQue(xLocal);                                   // 入队

// === Stage 2: Compute ===
LocalTensor<T> xLocal = inQueue.DeQue<T>();              // 出队
LocalTensor<T> yLocal = outQueue.AllocTensor<T>();       // 分配输出
Add(yLocal, xLocal, xLocal, count);                      // 计算
outQueue.EnQue<T>(yLocal);                               // 输出入队
inQueue.FreeTensor(xLocal);                              // 释放输入

// === Stage 3: CopyOut ===
LocalTensor<T> yLocal = outQueue.DeQue<T>();             // 出队
DataCopy(yGm[offset], yLocal, count);                    // UB -> GM
outQueue.FreeTensor(yLocal);                             // 释放
```

**TBuf 使用**（无队列管理，直接 Get）：

```cpp
TBuf<TPosition::VECCALC> tmpBuf;
pipe.InitBuffer(tmpBuf, bufferSize);
LocalTensor<float> tmp = tmpBuf.Get<float>();   // 直接获取，无需 Alloc/Free
```

**TBuf vs TQue 选择规则**（重要）：

| 场景 | 选择 | 原因 |
|------|------|------|
| GM→UB 输入数据（DataCopy 搬入） | **TQue**（VECIN） | TQue 的 EnQue/DeQue 提供 MTE2→Vector pipeline 同步语义 |
| UB→GM 输出数据（DataCopy 写回） | **TQue**（VECOUT） | TQue 的 EnQue/DeQue 提供 Vector→MTE3 pipeline 同步语义 |
| UB 内部中间计算 buffer（不搬运） | **TBuf**（VECCALC） | 无需 pipeline 同步，直接 Get 更简单 |
| 常驻数据（如 gamma，一次搬入多次使用） | **TQue**（VECIN, depth=1） | 从 GM DataCopy 搬入必须用 TQue；搬入后 DeQue 持有，循环中反复使用，最后 FreeTensor |

**禁止**：用 TBuf 管理从 GM DataCopy 搬入的输入/输出数据。即使不需要 double buffer（depth=1），也必须用 TQue，因为 TBuf.Get() 不提供 pipeline 同步。

参考实现：`bm_add_rms_norm` — 输入 x1/x2 用 `TQue inQueueX1/X2`，gamma 用 `TQue inQueueGamma`，中间 fp32 buffer 用 `TBuf xFp32Buff`。
`add_layer_norm` — 同样模式，输入/输出用 TQue，中间计算用 TBuf。

<!-- @keywords: GlobalTensor, LocalTensor, SetGlobalBuffer, GetValue, SetValue, GetBlockIdx, __gm__, GM -->
## §3 GlobalTensor / LocalTensor

```cpp
// GlobalTensor：指向 GM（Global Memory）的句柄
GlobalTensor<T> xGm;
xGm.SetGlobalBuffer((__gm__ T*)x + offset, length);

// LocalTensor：指向 UB（Unified Buffer）的句柄
LocalTensor<T> xLocal = inQueue.AllocTensor<T>();   // 从队列分配
LocalTensor<float> tmp = calcBuf.Get<float>();       // 从 TBuf 获取

// 标量访问
T val = xLocal.GetValue(index);
xLocal.SetValue(index, val);

// 获取核索引
uint32_t blockIdx = GetBlockIdx();
```

<!-- @keywords: DataCopy, DataCopyPad, DataCopyExtParams, DataCopyPadExtParams, DataCopyParams, blockCount, blockLen, srcStride, dstStride, 搬运, GM, UB -->
## §4 数据搬运

```cpp
// 基本搬运（GM <-> UB）
DataCopy(dstLocal, srcGlobal, count);    // GM -> UB
DataCopy(dstGlobal, srcLocal, count);    // UB -> GM

// 带 Pad 的搬运（处理非对齐数据）
DataCopyExtParams params = {
    static_cast<uint16_t>(blockCount),         // 行数
    static_cast<uint32_t>(blockLen),           // 每行字节数
    0,                                          // srcStride
    0,                                          // dstStride
    0                                           // rsv
};
DataCopyPadExtParams<T> padParams = {
    true,                                       // isPad
    0,                                          // leftPadding
    static_cast<uint8_t>(paddingNum),           // rightPadding
    static_cast<T>(0)                           // paddingValue
};
DataCopyPad(dstLocal, srcGlobal, params, padParams);

// 标准 DataCopyParams（多行搬运）
DataCopyParams copyParams;
copyParams.blockCount = blockCount;
copyParams.blockLen = blockLen;          // 单位：32B block
copyParams.srcStride = srcStride;
copyParams.dstStride = dstStride;
DataCopy(dst, src, copyParams);
```

<!-- @keywords: Abs, Exp, Ln, Relu, Reciprocal, Sqrt, Rsqrt, Neg, Add, Sub, Mul, Div, Max, Min, Adds, Muls, Cast, Compare, Select, 向量计算, count, 32B对齐 -->
## §5 Tensor 级向量计算

所有计算 API 的 `count` 参数为**元素数量**（非字节数），需 32B 对齐。

```cpp
// 一元运算
Abs(dst, src, count);
Exp(dst, src, count);
Ln(dst, src, count);
Relu(dst, src, count);
Reciprocal(dst, src, count);
Sqrt(dst, src, count);
Rsqrt(dst, src, count);
Neg(dst, src, count);

// 二元 tensor-tensor
Add(dst, src0, src1, count);
Sub(dst, src0, src1, count);
Mul(dst, src0, src1, count);
Div(dst, src0, src1, count);
Max(dst, src0, src1, count);
Min(dst, src0, src1, count);

// 二元 tensor-scalar
Adds(dst, src, scalar, count);
Muls(dst, src, scalar, count);
Mins(dst, src, scalar, count);     // min(src[i], scalar)
Maxs(dst, src, scalar, count);     // max(src[i], scalar)

// 类型转换
Cast(dst, src, RoundMode::CAST_NONE, count);   // 无舍入
Cast(dst, src, RoundMode::CAST_RINT, count);   // 四舍五入

// 比较
Compare(dst, src0, src1, CMPMODE::GT, count);  // GT/GE/LT/LE/EQ/NE

// 条件选择
Select(dst, sel, src0, src1, SELMODE::VSEL_TENSOR_TENSOR_MODE, count);
```

<!-- @keywords: ReduceMax, ReduceMin, ReduceSum, WholeReduceSum, workBuf, 归约, reduce, ReduceSumHalfInterval, 二分折叠 -->
## §6 归约运算

### membase 归约 API

| API | 签名 | 说明 |
|-----|------|------|
| ReduceMax | `ReduceMax(dst, src, workBuf, count)` | 求最大值，需要 workBuf |
| ReduceMin | `ReduceMin(dst, src, workBuf, count)` | 求最小值，需要 workBuf |
| ReduceSum | `ReduceSum(dst, src, workBuf, count)` | 求和，需要 workBuf |
| WholeReduceSum | `WholeReduceSum<T, isReuseSource>(dst, src, elemNum, repeat, ...)` | 完整归约，不需要额外 workBuf |

**workBuf 大小要求**：与 src 相同大小，且 32 字节对齐。

### 归约代码示例

```cpp
// WholeReduceSum：完整归约（将 Tensor 归约为标量/小 Tensor）
// 参数：dst, src, elemNum, repeat, repStride, srcStride, elemPerBlock
WholeReduceSum<float, false>(dstLocal, srcLocal, elemNum, repeat, 1, 1, 8);

// 架构条件编译（不同硬件版本 API 签名有差异）
#if defined(__CCE_AICORE__) && __CCE_AICORE__ == 220
if ASCEND_IS_AIV {
    WholeReduceSum<float, false>(dst, src, elemNum, repeat, 1, 1, ELEM_PER_BLK_FP32);
}
#elif defined(__NPU_ARCH__) && (__NPU_ARCH__ == 3003 || __NPU_ARCH__ == 3113)
WholeReduceSum(dst, src, elemNum, repeat, 1, 1, ELEM_PER_BLK_FP32);
#else
WholeReduceSum<float, false>(dst, src, elemNum, repeat, 1, 1, ELEM_PER_BLK_FP32);
#endif

// ReduceSum（分段归约，membase，需要 workBuf）
ReduceSum(dst, src, workLocal, count);

// 半区间归约 pattern（用于逐行归约）
// 先 Mul 再 ReduceSumHalfInterval 循环到标量
Mul(sqx, xLocal, xLocal, numCol);
PipeBarrier<PIPE_V>();
for (uint32_t i = 0; i < rowNum; i++) {
    ReduceSumHalfInterval(sqx[i * ELEM_PER_BLK_FP32], sqx[i * numColAlign], numCol);
}
```

<!-- @keywords: PipeBarrier, PIPE_V, PIPE_MTE2, PIPE_MTE3, PIPE_ALL, SetFlag, WaitFlag, HardEvent, V_S, S_V, MTE2_V, FetchEventID, 同步 -->
## §7 同步与 membase 控制

```cpp
// PipeBarrier：等待指定 Pipe 完成
PipeBarrier<PIPE_V>();     // 等待 Vector 计算完成
PipeBarrier<PIPE_MTE2>();  // 等待 MTE2（GM->UB）搬运完成
PipeBarrier<PIPE_MTE3>();  // 等待 MTE3（UB->GM）搬运完成
PipeBarrier<PIPE_ALL>();   // 等待全部 Pipe

// SetFlag / WaitFlag：跨功能单元事件同步
// 当 Vector 计算结果需要被 Scalar 单元读取时使用
event_t eventVS = static_cast<event_t>(GetTPipePtr()->FetchEventID(HardEvent::V_S));
event_t eventSV = static_cast<event_t>(GetTPipePtr()->FetchEventID(HardEvent::S_V));

// Vector -> Scalar 同步
SetFlag<HardEvent::V_S>(eventVS);     // Vector 侧发信号
WaitFlag<HardEvent::V_S>(eventVS);    // Scalar 侧等待
float val = reduceBuf.GetValue(0);     // Scalar 侧读取

// Scalar -> Vector 同步
SetFlag<HardEvent::S_V>(eventSV);     // Scalar 侧发信号
WaitFlag<HardEvent::S_V>(eventSV);    // Vector 侧等待

// MTE2 -> Vector 同步（DataCopy 完成后再计算）
event_t evtMTE2V = static_cast<event_t>(GetTPipePtr()->FetchEventID(HardEvent::MTE2_V));
SetFlag<HardEvent::MTE2_V>(evtMTE2V);
WaitFlag<HardEvent::MTE2_V>(evtMTE2V);
```

**HardEvent 类型速查**：

| HardEvent | 方向 | 场景 |
|-----------|------|------|
| `V_S` | Vector -> Scalar | 归约结果传给 Scalar 读取 |
| `S_V` | Scalar -> Vector | Scalar 计算结果回传 Vector |
| `MTE2_V` | MTE2 -> Vector | DataCopy(GM->UB) 完成后再计算 |
| `MTE2_S` | MTE2 -> Scalar | DataCopy 完成后 Scalar 读取 |
| `MTE3_V` | MTE3 -> Vector | DataCopy(UB->GM) 完成后继续 |

> 完整 HardEvent 枚举见 `api_reference_sync.md`

<!-- @keywords: PRINTF, DumpTensor, GetBlockIdx, ONE_BLK_SIZE, ELEM_PER_BLK_FP32, ELEM_PER_BLK_FP16, 对齐计算, 调试 -->
## §8 调试 API

```cpp
// 打印标量值
AscendC::PRINTF("value = %llu\n", value);

// Dump Tensor 内容
DumpTensor(localTensor, startIdx, count);

// 获取当前核索引
uint32_t idx = GetBlockIdx();

// 常量
constexpr uint32_t ONE_BLK_SIZE = 32;           // 一个 block 的字节数
constexpr uint32_t ELEM_PER_BLK_FP32 = 8;       // float 每 block 元素数
constexpr uint32_t ELEM_PER_BLK_FP16 = 16;      // half 每 block 元素数

// 对齐计算
uint32_t aligned = (value + alignment - 1) / alignment * alignment;
```

<!-- @keywords: InitSocState, matmul, KERNEL_TYPE_MIX_AIC_1_2, ascend950 -->
## §9 InitSocState

```cpp
AscendC::InitSocState();
```

- **用途**：初始化 SoC 状态，在 matmul 类高级算子的 kernel 入口处调用
- **平台**：ascend950
- **示例**：（来源 `ops-nn/matmul/dual_level_quant_batch_matmul/op_kernel/dual_level_quant_batch_matmul_apt.cpp:45`）

```cpp
AscendC::InitSocState();
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);
REGISTER_TILING_DEFAULT(DualLevelQuantBatchMatmulBasicTilingData);
```
