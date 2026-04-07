<!-- @file: api_whitelist.md
     @topic: api, whitelist, hallucination, validation
     @agents: implementer, validator
     @platform: ascend910b -->
# Ascend C API 白名单 — ascend910b membase 专用

本文件是 **ascend910b membase** 算子开发中**所有可用 API 的权威清单**。生成代码时，只能使用本文件中列出的 API。任何不在此白名单中的 API 均应视为不存在。

> **审计日期**: 2026-02-23 | **三源交叉验证**: SDK 头文件 + CANN 官方文档 + 真实算子代码
> **适用平台**: ascend910b (membase)
> **编程范式**: `<op>.cpp` + `<op>.h` + 手写 tiling

**重要**：§A（regbase/arch35 基础计算 API）在 ascend910b 上**不可用**。ascend910b 使用 membase API 编程范式。

---

<!-- @keywords: Sigmoid, Tanh, Gelu, SoftMax, LayerNorm, RmsNorm, Matmul, TopK, Sort, Ceil, Floor, Sin, Cos, CumSum, 高阶API -->
## §A+ 高阶计算 API -> api_reference_membase.md §5

> 基于基础 API 封装的算法级 API，跨版本兼容，适用于常见计算模式。
> **注意**：高阶 API（如 Matmul, LayerNorm, SoftMax 等）通常需要复杂的初始化步骤（workspace 分配、tensor 格式设置、参数结构体配置），不能像基础 API 一样直接调用。使用前请参考 CANN 官方文档中的完整调用示例。

### 数学函数
`Ceil`, `Floor`, `Round`, `Trunc`, `Sign`, `Sin`, `Cos`, `Tan`, `Asin`, `Acos`, `Atan`, `Sinh`, `Cosh`, `Fmod`, `Frac`, `CumSum`

### 激活函数
`Sigmoid`, `Tanh`, `Gelu`, `FasterGelu`, `Silu`, `Swish`, `SoftMax`, `SimpleSoftMax`, `LogSoftMax`, `SoftmaxGrad`, `GeGLU`, `SwiGLU`, `ReGlu`

### 归一化
`LayerNorm`, `RmsNorm`, `BatchNorm`, `GroupNorm`, `Normalize`

### 归约（高阶，支持多维）
`Sum`, `Mean`, `ReduceMean`, `ReduceAny`, `ReduceAll`, `ReduceProd`

### 数据变换（高阶）
`Broadcast`, `Pad`, `UnPad`, `Fill`, `TransData`, `DropOut`

### 排序
`TopK`, `Sort`

### 矩阵
`Matmul`

### 量化
`AscendQuant`, `AscendDequant`, `AscendAntiQuant`

---

<!-- @keywords: DataCopy, DataCopyPad, TPipe, TQue, TBuf, LocalTensor, PipeBarrier, SetFlag, WaitFlag, CrossCoreSetFlag, SyncAll, DataCacheCleanAndInvalid -->
## §B 内存管理与同步 API -> api_reference_membase.md §4, api_reference_sync.md

### 数据传输 -> api_reference_membase.md §4
`DataCopy`（LocalTensor 之间、GM 与 LocalTensor 之间）, `DataCopyPad`（含 `PaddingMode::Compact` / `PaddingMode::Normal`）, `DataCopyCustom`, `DataCopyGather`, `DataCopyScatter`, `DataCopyUnAlign`, `DataCopyUnAlignPre`, `DataCopyUnAlignPost`

### UB 内数据重排
`Transpose(dst, src)` — UB 内 16×16 块转置（仅 uint16/int16/half）
`Transpose(dst, src, sharedTmpBuffer, TransposeParamsExt)` — 增强转置，支持以下模式：
- `TRANSPOSE_ND2ND_B16`: 16×16 二维矩阵转置（uint16）
- `TRANSPOSE_NCHW2NHWC`: [N,C,H,W]→[N,H,W,C]，支持 int8/uint8/int16/uint16/half/int32/uint32/float。cSize∈[0,4095]，hSize*wSize∈[0,4095] 且 hSize*wSize*sizeof(T) 需 32B 对齐
- `TRANSPOSE_NHWC2NCHW`: [N,H,W,C]→[N,C,H,W]，dtype 同上
- sharedTmpBuffer 大小（NCHW2NHWC）: `(cSize + 2) * h0 * w0 * sizeof(T)`，其中 8bit: h0=32,w0=32; 16bit: h0=16,w0=16; 32bit: h0=16,w0=8
`Gather(dst, src, srcOffset, srcBaseAddr, count)` — UB 内按索引 gather：dst[i] = src[srcOffset[i]]
`Scatter(dst, src, dstOffset, dstBaseAddr, count)` — UB 内按索引 scatter：dst[dstOffset[i]] = src[i]

### membase 内存管理（membase 核心 API）
`TPipe` — membase 管道管理器
`TQue<QuePosition, DEPTH>` — 队列管理（VECIN/VECOUT/VECCALC）
`TBuf<QuePosition>` — 缓冲区管理
`LocalTensor<T>` — 本地 Tensor（通过 `TQue::AllocTensor()` 分配）
`pipe.InitBuffer(que, num, size)` — 初始化队列缓冲区
`pipe.InitBuffer(buf, size)` — 初始化 TBuf 缓冲区
`que.AllocTensor<T>()` — 从队列分配 LocalTensor
`que.EnQue(tensor)` — 将 tensor 放入队列
`que.DeQue<T>()` — 从队列取出 tensor
`que.FreeTensor(tensor)` — 释放 tensor

### 同步（通用） -> api_reference_sync.md §1
`PipeBarrier<PIPE_V>`, `PipeBarrier<PIPE_MTE2>`, `PipeBarrier<PIPE_MTE3>`, `PipeBarrier<PIPE_MTE1>`, `PipeBarrier<PIPE_M>`, `PipeBarrier<PIPE_FIX>`, `PipeBarrier<PIPE_ALL>`, `LocalMemBar`, `SyncAll`

### 同步（硬件事件） -> api_reference_sync.md §2-§4
`SetFlag<HardEvent>`, `WaitFlag<HardEvent>`, `GetTPipePtr()->FetchEventID()`, `GetTPipePtr()->AllocEventID()`, `GetTPipePtr()->ReleaseEventID()`, `CrossCoreSetFlag`, `CrossCoreWaitFlag`

### 缓存 -> api_reference_sync.md §6
`DataCacheCleanAndInvalid`

### 多核信息 -> api_reference_sync.md §5
`GetSubBlockIdx()`, `GetSubBlockNum()`

---

<!-- @keywords: CreateMask, UpdateMask, GatherMask, MaskAnd, MaskOr, SetMaskCount, SetMaskNorm, SetVectorMask, ResetMask, MaskMode -->
## §C Mask 操作

### Mask 创建与修改
`CreateMask`, `UpdateMask`, `GatherMask`, `MaskAnd`, `MaskOr`, `MaskXor`, `MaskNot`, `MaskPack`, `MaskUnPack`

### Mask 控制
`SetMaskCount`, `SetMaskNorm`, `SetVectorMask<T, MaskMode::COUNTER>`, `SetVectorMask<T, MaskMode::NORMAL>`, `ResetMask`

---

<!-- @keywords: Vec::, Abs, Add, Cast, Compare, Div, Exp, Log, Mul, Sqrt, Select, ElemwiseUnaryOP, ElemwiseBinaryOP, DAG -->
## §D DAG Vec:: 白名单 -> api_reference_dag.md

> 完整的 Vec:: 操作列表（46 个）、dtype 限制、幻觉操作替代方案、自定义 compute struct 模板均已移至 `api_reference_dag.md`。

**速查**：`Abs`, `Add`, `Adds`, `And`, `Ands`, `AtanPolyApprox`, `Axpy`, `Brc`, `Cast`, `Compare`, `Copy`, `CopyIn`, `CopyInBrc`, `CopyOut`, `Cos`, `Div`, `DivHighPrecision`, `Divs`, `Duplicate`, `Erf`, `Exp`, `Fmod`, `FmodHighPrecision`, `FusedMulAdd`, `LeakyRelu`, `Log`, `Max`, `Maxs`, `Min`, `Mins`, `Mul`, `Muls`, `Not`, `Or`, `Ors`, `Power`, `Reciprocal`, `ReduceAllOp`, `ReduceAnyOp`, `ReduceMaxOp`, `ReduceMinOp`, `ReduceOp`, `ReduceProdOp`, `ReduceSumOp`, `Relu`, `Select`, `Sin`, `Sqrt`, `Sqrt0ULP`, `Sub`, `Subs`, `Truncate`

自定义 struct 基类：`Vec::ElemwiseUnaryOP`, `Vec::ElemwiseBinaryOP`, `Vec::ElemwiseTernaryOP`, `Vec::ElemwiseQuaternaryOP`, `Vec::ElemwiseQuinaryOP`

---

<!-- @keywords: CMPMODE, RoundMode, CAST_NONE, CAST_RINT, SatMode, HardEvent, QuePosition, TPosition, MemType, MaskMode, PaddingMode -->
## §E 枚举与类型常量

### 比较模式（CMPMODE，无下划线）
`CMPMODE::GT`, `CMPMODE::GE`, `CMPMODE::LT`, `CMPMODE::LE`, `CMPMODE::EQ`, `CMPMODE::NE`

### RoundMode
`CAST_NONE`, `CAST_RINT`, `CAST_FLOOR`, `CAST_CEIL`, `CAST_ROUND`, `CAST_ODD`, `CAST_EVEN`, `CAST_TRUNC`, `CAST_HYBRID`

### SatMode
`NO_SAT`, `SAT`, `UNKNOWN`

### HardEvent（用于 SetFlag/WaitFlag） -> api_reference_sync.md §2
`V_S`, `S_V`, `MTE2_V`, `V_MTE3`, `MTE3_MTE2`, `MTE2_MTE3`, `V_MTE2`, `MTE3_V`, `MTE1_MTE2`, `MTE2_MTE1`, `S_MTE2`, `MTE2_S`, `S_MTE3`, `MTE3_S`, `MTE1_M`, `M_MTE1`, `M_FIX`, `V_M`, `M_V`

### QuePosition（Queue 位置标识）
`VECIN`, `VECOUT`, `VECCALC`

### TPosition（Tensor 位置）
`VECCALC`, `GM`, `A1`, `A2`, `B1`, `B2`, `CO1`, `CO2`

### MemType（内存类型）
`UB`, `L1`, `VEC_STORE`, `VEC_LOAD`

### MaskMode
`COUNTER`, `NORMAL`

### PaddingMode
`Compact`, `Normal`

---

<!-- @keywords: BEGIN_TILING_DATA_DEF, REGISTER_TILING_DEFAULT, IMPL_OP_OPTILING, GET_TILING_DATA, TILING_KEY_IS, KERNEL_TASK_TYPE_DEFAULT, CeilDiv, GetBlockIdx -->
## §F Tiling 与 Kernel 基础设施 -> api_reference_host.md

### TilingData 定义宏
`BEGIN_TILING_DATA_DEF(ClassName)`, `END_TILING_DATA_DEF`, `TILING_DATA_FIELD_DEF(type, name)`, `TILING_DATA_FIELD_DEF_ARR(type, count, name)`, `TILING_DATA_FIELD_DEF_STRUCT(StructType, name)`, `REGISTER_TILING_DATA_CLASS(ClassName)`

### Tiling 注册宏
`REGISTER_TILING_DEFAULT`, `REGISTER_TILING_TEMPLATE`, `REGISTER_OPS_TILING_TEMPLATE`, `REGISTER_TILING_FOR_TILINGKEY`

### Host 实现宏
`IMPL_OP_OPTILING(OpName)`, `IMPL_OP_INFERSHAPE(OpName)`, `IMPL_OP(OpName)`

### Kernel 侧宏与函数
`GET_TILING_DATA_WITH_STRUCT(TilingDataType, tilingPtr)`, `GET_TILING_DATA(var, type)`, `GET_TILING_DATA_PTR_WITH_STRUCT(type, ptr)`, `TILING_KEY_IS(key)`, `KERNEL_TASK_TYPE_DEFAULT`, `KERNEL_TASK_TYPE(type)`, `MAKE_CONST`, `GetBlockIdx()`, `GetBlockNum()`, `GetBlockDim()`

### 工具函数
`CeilDiv(a, b)`, `CeilAlign(a, align)`, `UintDiv(a, b)`, `GetVRegSize()`, `GetThreadNum()`, `GetThreadIdx()`, `GetTaskRation()`, `GetUserWorkspace()`, `SetSysWorkspace()`

### 类型与内存操作
`ReinterpretCast<T>()`, `GetPhyAddr()`, `AllocTensor<T>()`, `FreeTensor()`, `InitBuffer()`, `SetGlobalBuffer()`, `GetValue()`, `SetValue()`

### 调试
`KERNEL_LOG(fmt, ...)`, `KERNEL_LOG_ERROR(fmt, ...)`

---

<!-- @keywords: TilingContext, StorageShape, GetStorageShape, GetDim, GetDimNum, GetShapeSize, RuntimeAttrs, GetAttrPointer, PlatformAscendC, gert -->
## §G Host 侧 gert API 白名单 -> api_reference_host.md

> **类型层次说明**：`context->GetInputShape(i)` 返回 `const gert::StorageShape*`（非 `gert::Shape*`）。
> `StorageShape` 包含 `GetStorageShape()` 和 `GetOriginShape()` 方法，均返回 `const gert::Shape&`。
> `Shape` 对象提供 `GetDim()`, `GetDimNum()`, `GetShapeSize()` 等方法。

```cpp
// TilingContext API（context-> 方法）
context->GetInputShape(i)          // 返回 const gert::StorageShape*
context->GetOutputShape(i)         // 返回 const gert::StorageShape*
context->GetAttrs()                // 返回 const gert::RuntimeAttrs*
context->SetTilingKey(key)         // 设置 TilingKey
context->GetTilingKey()            // 获取当前 TilingKey
context->SetBlockDim(n)            // 设置 BlockDim
context->GetBlockDim()             // 获取 BlockDim
context->GetNodeName()             // 返回算子节点名
context->GetPlatformInfo()         // 返回平台信息（SoC 检测）
context->GetRawTilingData()        // 返回原始 TilingData 缓冲区
context->GetTilingData()           // 返回 TilingData 对象
context->GetInputDesc(i)           // 返回输入描述
context->GetOutputDesc(i)         // 返回输出描述
context->GetInputDataType(i)       // 返回输入数据类型
context->GetOutputDataType(i)      // 返回输出数据类型
context->SetOutputDataType(i, dt)  // 设置输出数据类型
context->GetCompiledInfo()         // 返回编译信息
context->GetCompileInfo()          // 返回编译信息（别名）
context->GetWorkspaceSizes()       // 返回 workspace 大小列表
context->GetInputTensor(i)         // 返回输入 Tensor
context->GetOptionalInputShape(i)  // 返回 const gert::ShapeAndRange*
context->GetOptionalInputDesc(i)   // 返回可选输入描述
context->GetOptionalInputTensor(i) // 返回 const gert::Tensor*，nullptr when absent

// PlatformInfo API
GetCurrentPlatformInfo(platformInfo)   // 获取当前平台信息（op_api 层，无 context）
platform.GetCoreNumAic()               // AIC 核数
platform.GetCoreNumAiv()               // AIV 核数
platform.GetCoreNumByType(coreType)    // 按类型获取核数
platform.GetSocVersion()               // SoC 版本枚举
platform.GetCoreMemBw(memType)         // L2 带宽（CoreMemType::L/BT/FB）

// StorageShape API（GetInputShape 返回 StorageShape*）
storageShape->GetStorageShape()    // 返回 const gert::Shape&
storageShape->GetOriginShape()     // 返回 const gert::Shape&

// Shape API
shape->GetDim(i)                   // 返回第 i 维大小（int64_t）
shape->GetDimNum()                 // 返回维度数（size_t）
shape->GetShapeSize()              // 返回元素总数（各维乘积，int64_t）
shape->SetDim(i, val)              // 设置第 i 维大小
shape->SetDimNum(n)                // 设置维度数
shape->AppendDim(val)              // 追加一个维度

// RuntimeAttrs API
attrs->GetAttrPointer<T>(i)        // 返回第 i 个属性的指针
attrs->GetAttrNum()                // 返回属性个数（size_t）
attrs->GetInt(i)                   // 返回第 i 个属性（int64_t）
attrs->GetFloat(i)                 // 返回第 i 个属性（float）
attrs->GetBool(i)                  // 返回第 i 个属性（bool）
attrs->GetStr(i)                   // 返回第 i 个属性（string）
attrs->GetListInt(i)               // 返回第 i 个属性（int64_t 列表）
attrs->GetListFloat(i)             // 返回第 i 个属性（float 列表）

// TilingData API
tiling.SaveToBuffer(...)           // 序列化 TilingData
tiling.GetDataSize()               // 获取 TilingData 大小
```

---

<!-- @keywords: 幻觉, hallucination, SetWaitFlag, sqrtf, optiling, RegTensor, MaskReg, MicroAPI, SetVar, 禁止, 不存在 -->
## §H 不存在 API 与常见幻觉

> 本节分为两类：(1) **禁止** — 确认不存在的 API，使用必定编译失败；(2) **不推荐** — 可编译但有更好替代。
> DAG Vec:: 幻觉 -> api_reference_dag.md §2。

### 命名空间错误（禁止）

| 幻觉 API | 正确替代 | 说明 |
|---------|---------|------|
| `optiling::`（在 kernel 侧） | `tiling::` 命名空间 | kernel 侧 TilingData 在 `tiling::` 命名空间，`optiling::` 仅 host 侧可用 |

### 不存在的函数/方法（禁止）

| 幻觉 API | 正确替代 | 说明 |
|---------|---------|------|
| `SetWaitFlag()` | `SetFlag<HardEvent>()` + `WaitFlag<HardEvent>()` | SetWaitFlag 不是 Ascend C API |
| `CAST_B16_TO_B32`（作为函数名） | `Cast` + 相应参数 | 不存在此函数，类型转换用 Cast |
| `gert::RuntimeAttrs::GetAttrSize()` | `GetAttrNum()` 获取属性个数，`GetAttrPointer<T>(i)` 取值 | 无 GetAttrSize 方法 |
| `VSEL_SCALAR_TENSOR_MODE` | `SELMODE::VSEL_TENSOR_TENSOR_MODE` | 不存在 scalar-tensor 模式，用 Duplicate 先填充 tensor |
| `sqrtf()` / `fabsf()` / C 数学函数 | `Sqrt()` / `Abs()`（AscendC 张量操作） | 标准向量 kernel 中不可用标准 C 数学库 |
| `GetCompiledInfo()` 混淆 | `GetCompiledInfo<T>()` 在 TilingParseContext*（编译期）；`GetCompileInfo()` 在 TilingContext*（运行时）| 两者不同 |

### DAG Vec:: 不存在的操作 -> api_reference_dag.md §2

> 完整幻觉列表及替代方案见 `api_reference_dag.md §2`。速查：`Vec::Neg` -> Muls*-1、`Vec::Ln` -> `Vec::Log`、`Vec::Tanh/Sigmoid/Sign/Round/Clamp` -> 自定义 struct。

### Host 侧不存在的方法

| 幻觉 API | 正确替代 | 说明 |
|---------|---------|------|
| `gert::Shape::GetStorageShape()` | `storageShape->GetStorageShape()` | `GetStorageShape()` 是 `gert::StorageShape` 的方法。`context->GetInputShape(i)` 返回 `StorageShape*`，在其上调用有效 |
| `SetVar()` 作为独立 API | DAG scheduler 的 `SetVar<T, index>(value)` 方法 | SetVar 是 DAG scheduler（ElewiseSch, ReduceSch）上的方法，不是独立 API 或 BaseTiling 方法 |
| `using namespace optiling`（在 kernel 侧） | 直接引用 `tiling::` 命名空间类型 | kernel 侧无 optiling 命名空间，引入会导致编译错误 |
| `GetOptionalInputTensorSize()` 作为 TilingContext 方法 | 用户自定义 helper 函数 | 非 TilingContext 原生方法 |

### regbase/MicroAPI 范式 API（禁止在 membase 代码中使用）

> 以下 API 属于 regbase/MicroAPI 编程范式（ascend950），在 membase (ascend910b) 代码中**不可使用**。

| 禁止 API | 说明 |
|---------|------|
| `RegTensor` | regbase 范式的寄存器级 Tensor 类型，membase 不支持 |
| `MaskReg` | regbase 范式的 Mask 寄存器类型，membase 不支持 |
| `VEC_SCOPE` / `CUBE_SCOPE` | regbase 范式的作用域标记，membase 不使用 |
| `MicroAPI::*` | MicroAPI 命名空间下的所有函数均为 regbase 专用 |
| `CastTrait` | regbase 范式的类型转换特性模板，membase 使用不同的 Cast 调用方式 |
| `SetCtrlSpr<SPR_ID_VEC>` / `GetCtrlSpr<SPR_ID_VEC>` | SPR 控制寄存器操作，仅 ascend950 (`__NPU_ARCH__ == 3101`) 可用 |
| `SPR_ID_VEC` / `SPR_ID_CUBE` | SPR 寄存器 ID 枚举，仅 ascend950 可用 |
| `LoadDist::*` / `StoreDist::*`（regbase 专用分布模式） | regbase 的 `DataCopy<T, LoadDist>` / `DataCopy<T, StoreDist>` 模板形式，membase 使用普通 `DataCopy` |
| `MaskMergeMode` | regbase 范式的 mask 合并模式模板参数，membase 不支持 |
| `MaskPattern` (`ALL`, `VL1`, `H`, `ALLF`) | regbase 范式的 mask 模式枚举，membase 不使用 |
| `HighLowPart` (`LOWEST`, `HIGHEST`) | regbase 范式的高低位选择枚举，membase 不使用 |
| §A 基础计算 API（`Add`, `Sub`, `Mul`, `Div` 等 regbase 直接调用形式） | 这些带 repeat/stride 参数的低级向量 API 是 regbase 专用。membase 应使用高阶 API (§A+) 或 DAG Vec:: API (§D) |
| `DTYPE_X` / `DTYPE_Y` / `DTYPE_Z` 编译器注入宏 | 这些是 regbase `_apt.cpp` 范式的编译器注入宏，membase 使用不同的类型传递方式 |
