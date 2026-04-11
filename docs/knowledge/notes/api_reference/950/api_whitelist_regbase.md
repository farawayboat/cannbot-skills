<!-- @file: api_whitelist.md
     @topic: api, whitelist, hallucination, validation
     @agents: implementer, validator
     @platform: ascend950 -->
# Ascend C API 白名单 — ascend950 regbase 专用

本文件是 **ascend950 regbase (arch35/MicroAPI)** 算子开发中**所有可用 API 的权威清单**。生成代码时，只能使用本文件中列出的 API。任何不在此白名单中的 API 均应视为不存在。

> **审计日期**: 2026-02-23 | **三源交叉验证**: SDK 头文件 + CANN 官方文档 + 真实算子代码
> **适用平台**: ascend950 (regbase/arch35/MicroAPI)
> **编程范式**: `_apt.cpp` + `_regbase.h` + `arch35/`

---

<!-- @keywords: Abs, Exp, Log, Sqrt, Add, Sub, Mul, Div, Cast, ReduceMax, ReduceSum, Compare, Select, Duplicate, DataCopy, MaskMergeMode -->
## §A 基础计算 API（regbase/arch35 kernel 侧） -> api_reference_regbase.md

> 这些函数在 `AscendC::` 命名空间下，regbase 代码中直接调用（无前缀）。
> 许多函数支持 `MaskMergeMode` 模板参数，如 `Mul<float, MaskMergeMode::ZEROING>(...)`。
> 详细签名与用法示例见 `api_reference_regbase.md`。

### 一元运算
`Abs`, `Exp`, `Log`, `Ln`, `Relu`, `Sqrt`, `Rsqrt`, `Reciprocal`, `Erf`, `Truncate`, `Not`

### 二元 Tensor-Tensor 运算
`Add`, `Sub`, `Mul`, `Div`, `Max`, `Min`, `And`, `Or`, `Xor`, `Power`

### Tensor-Scalar 运算
`Adds`, `Muls`, `Mins`, `Maxs`, `Subs`, `Divs`, `ShiftLeft`, `ShiftLefts`, `ShiftRight`, `ShiftRights`, `Compares`

### 比较与选择
`Compare`（需指定 CMPMODE，支持 tensor 和 scalar 参数），`CompareScalar`, `Select`, `MaskSel`

### 类型转换
`Cast<DstT, SrcT, CastTrait>`, `Pack`, `UnPack`, `Move`

### 归约（基础）
`ReduceMax`, `ReduceMin`, `ReduceSum`, `WholeReduceMax`, `WholeReduceMin`, `WholeReduceSum`, `BlockReduceMax`, `BlockReduceMin`, `BlockReduceSum`

### 填充与索引
`Duplicate`, `Arange`, `CreateVecIndex`, `Brcb`

### 复合融合运算
`Axpy`, `FusedMulAdd`, `FusedMulDstAdd`, `FusedAbsSub`, `LeakyRelu`, `MulAddDst`, `AddRelu`, `SubRelu`, `Mull`

### 交错
`Interleave`, `DeInterleave`

### Scatter/Gather
`Gather`, `GatherMask`

### 数据变换
`Transpose`, `Copy`（VECIN/VECCALC/VECOUT 间传输，支持 MaskMergeMode）

### MaskMergeMode 模板用法（重要）
许多基础 API 支持 MaskMergeMode 模板参数，用于控制 mask 外元素行为：
```cpp
Mul<float, MaskMergeMode::ZEROING>(dst, src0, src1, mask, repeatTimes, ...);
Copy<float, MaskMergeMode::MERGING>(dst, src, mask, repeatTimes, ...);
Muls<float, float, MaskMergeMode::ZEROING>(dst, src, scalar, mask, ...);
```

---

<!-- @keywords: Sigmoid, Tanh, Gelu, Silu, SoftMax, LayerNorm, RmsNorm, Matmul, TopK, Sort, CumSum, Sin, Cos -->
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

<!-- @keywords: DataCopy, DataCopyPad, PipeBarrier, SetFlag, WaitFlag, CrossCoreSetFlag, SyncAll, DataCacheCleanAndInvalid, GetSubBlockIdx -->
## §B 内存管理与同步 API -> api_reference_membase.md §4, api_reference_sync.md

### 数据传输 -> api_reference_regbase.md §3
`DataCopy<T, LoadDist>`, `DataCopy<T, StoreDist>`, `DataCopyPad`（含 `PaddingMode::Compact` / `PaddingMode::Normal`）, `DataCopyCustom`, `DataCopyGather`, `DataCopyScatter`, `DataCopyUnAlign`, `DataCopyUnAlignPre`, `DataCopyUnAlignPost`

### 同步（通用） -> api_reference_sync.md §1
`PipeBarrier<PIPE_V>`, `PipeBarrier<PIPE_MTE2>`, `PipeBarrier<PIPE_MTE3>`, `PipeBarrier<PIPE_MTE1>`, `PipeBarrier<PIPE_M>`, `PipeBarrier<PIPE_FIX>`, `PipeBarrier<PIPE_ALL>`, `LocalMemBar`, `SyncAll`

### 同步（硬件事件） -> api_reference_sync.md §2-§4
`SetFlag<HardEvent>`, `WaitFlag<HardEvent>`, `GetTPipePtr()->FetchEventID()`, `GetTPipePtr()->AllocEventID()`, `GetTPipePtr()->ReleaseEventID()`, `CrossCoreSetFlag`, `CrossCoreWaitFlag`

### 缓存 -> api_reference_sync.md §6
`DataCacheCleanAndInvalid`

### 多核信息 -> api_reference_sync.md §5
`GetSubBlockIdx()`, `GetSubBlockNum()`

### 控制寄存器（SPR） -> api_reference_regbase.md §SPR
`SetCtrlSpr<SPR_ID_VEC, SPR_ID_CUBE>(value)`, `GetCtrlSpr<SPR_ID_VEC, SPR_ID_CUBE>()` — ascend950 专用（`__NPU_ARCH__ == 3101`）

---

<!-- @keywords: CreateMask, UpdateMask, GatherMask, MaskAnd, MaskOr, SetMaskCount, SetVectorMask, ResetMask -->
## §C Mask 操作

### Mask 创建与修改
`CreateMask`, `UpdateMask`, `GatherMask`, `MaskAnd`, `MaskOr`, `MaskXor`, `MaskNot`, `MaskPack`, `MaskUnPack`

### Mask 控制
`SetMaskCount`, `SetMaskNorm`, `SetVectorMask<T, MaskMode::COUNTER>`, `SetVectorMask<T, MaskMode::NORMAL>`, `ResetMask`

---

<!-- @keywords: Vec::, DAG, api_reference_dag.md, regbase不使用Vec -->
## §D DAG Vec:: 白名单（仅 kernel_mode == "dag" 时适用）

> DAG Vec:: 操作的完整列表、dtype 限制、幻觉操作替代方案、自定义 compute struct 模板见 `${PLATFORM_DIR}/dag/api_reference_dag.md`。
> **regbase 模式（kernel_mode == "regbase"）不使用 Vec:: 操作**，直接使用 §A 中的 MicroAPI。

---

<!-- @keywords: CMPMODE, RoundMode, LoadDist, StoreDist, SatMode, MaskMergeMode, HardEvent, QuePosition, TPosition, MemType -->
## §E 枚举与类型常量

### 比较模式（CMPMODE，无下划线）
`CMPMODE::GT`, `CMPMODE::GE`, `CMPMODE::LT`, `CMPMODE::LE`, `CMPMODE::EQ`, `CMPMODE::NE`

### RoundMode（直接用 `RoundMode::`，**不是** `MicroAPI::RoundMode::`）
`CAST_NONE`, `CAST_RINT`, `CAST_FLOOR`, `CAST_CEIL`, `CAST_ROUND`, `CAST_ODD`, `CAST_EVEN`, `CAST_TRUNC`, `CAST_HYBRID`

### LoadDist
`DIST_NORM`, `DIST_NORMAL`, `DIST_BRC_B32`, `DIST_BRC_B16`, `DIST_BRC_B8`, `DIST_UNPACK_B16`, `DIST_UNPACK_B8`, `DIST_UNPACK_B32`, `DIST_UNPACK4_B8`, `DIST_DINTLV_B`, `DIST_DINTLV_B16`, `DIST_DINTLV_B32`, `DIST_E2B_B16`, `DIST_E2B_B32`, `DIST_BLK`

### StoreDist
`DIST_NORM`, `DIST_NORMAL`, `DIST_NORM_B32`, `DIST_NORM_B16`, `DIST_NORM_B8`, `DIST_PACK_B32`, `DIST_PACK_B16`, `DIST_PACK4_B32`, `DIST_INTLV_B`, `DIST_INTLV_B32`, `DIST_INTLV_B16`, `DIST_FIRST_ELEMENT_B`, `DIST_FIRST_ELEMENT_B32`, `DIST_FIRST_ELEMENT_B16`

### SatMode
`NO_SAT`, `SAT`, `NONE`, `UNKNOWN`

### MaskMergeMode
`ZEROING`, `MERGING`, `NONE`

### RegLayout
`NORMAL`, `NORM`, `ZERO`

### HardEvent（用于 SetFlag/WaitFlag） -> api_reference_sync.md §2
`V_S`, `S_V`, `MTE2_V`, `V_MTE3`, `MTE3_MTE2`, `MTE2_MTE3`, `V_MTE2`, `MTE3_V`, `MTE1_MTE2`, `MTE2_MTE1`, `S_MTE2`, `MTE2_S`, `S_MTE3`, `MTE3_S`, `MTE1_M`, `M_MTE1`, `M_FIX`, `V_M`, `M_V`

### QuePosition（Queue 位置标识）
`VECIN`, `VECOUT`, `VECCALC`

### TPosition（Tensor 位置）
`VECCALC`, `GM`, `A1`, `A2`, `B1`, `B2`, `CO1`, `CO2`

### MemType（内存类型）
`UB`, `L1`, `VEC_STORE`, `VEC_LOAD`

### MaskPattern
`ALL`, `VL1`, `H`, `ALLF`

### MaskMode
`COUNTER`, `NORMAL`

### PaddingMode
`Compact`, `Normal`

### HighLowPart
`LOWEST`, `HIGHEST`

---

<!-- @keywords: BEGIN_TILING_DATA_DEF, REGISTER_TILING_DEFAULT, IMPL_OP_OPTILING, GET_TILING_DATA, TILING_KEY_IS, KERNEL_TASK_TYPE_DEFAULT, DTYPE_X, GetBlockIdx -->
## §F Tiling 与 Kernel 基础设施 -> api_reference_host.md

### TilingData 定义宏
`BEGIN_TILING_DATA_DEF(ClassName)`, `END_TILING_DATA_DEF`, `TILING_DATA_FIELD_DEF(type, name)`, `TILING_DATA_FIELD_DEF_ARR(type, count, name)`, `TILING_DATA_FIELD_DEF_STRUCT(StructType, name)`, `REGISTER_TILING_DATA_CLASS(ClassName)`

### Tiling 注册宏
`REGISTER_TILING_DEFAULT`, `REGISTER_TILING_TEMPLATE`, `REGISTER_OPS_TILING_TEMPLATE`, `REGISTER_TILING_FOR_TILINGKEY`

### Host 实现宏
`IMPL_OP_OPTILING(OpName)`, `IMPL_OP_INFERSHAPE(OpName)`, `IMPL_OP(OpName)`

### Kernel 侧宏与函数
`GET_TILING_DATA_WITH_STRUCT(TilingDataType, tilingPtr)`, `GET_TILING_DATA(var, type)`, `GET_TILING_DATA_PTR_WITH_STRUCT(type, ptr)`, `TILING_KEY_IS(key)`, `KERNEL_TASK_TYPE_DEFAULT`, `KERNEL_TASK_TYPE(type)`, `MAKE_CONST`, `GetBlockIdx()`, `GetBlockNum()`, `GetBlockDim()`

### 编译器注入宏
`DTYPE_X`, `DTYPE_Y`, `DTYPE_Z` — 构建系统通过 `-DDTYPE_X=<type>` 注入的类型宏，对应 `_def.cpp` 中的类型注册。在 `_apt.cpp` 中作为模板参数使用。

### 工具函数
`CeilDiv(a, b)`, `CeilAlign(a, align)`, `UintDiv(a, b)`, `GetVRegSize()`, `GetThreadNum()`, `GetThreadIdx()`, `GetTaskRation()`, `GetUserWorkspace()`, `SetSysWorkspace()`

### 类型与内存操作
`ReinterpretCast<T>()`, `GetPhyAddr()`, `AllocTensor<T>()`, `FreeTensor()`, `InitBuffer()`, `SetGlobalBuffer()`, `GetValue()`, `SetValue()`

### 调试
`KERNEL_LOG(fmt, ...)`, `KERNEL_LOG_ERROR(fmt, ...)`

---

<!-- @keywords: TilingContext, GetInputShape, GetOutputShape, GetAttrs, SetTilingKey, SetBlockDim, StorageShape, RuntimeAttrs, GetAttrPointer -->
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

<!-- @keywords: 幻觉API, MicroAPI::RoundMode, Neg不存在, SetWaitFlag不存在, sqrtf禁止, membase禁止, TPipe可用, 命名空间错误 -->
## §H 不存在 API 与常见幻觉

> 本节分为两类：(1) **禁止** — 确认不存在的 API，使用必定编译失败；(2) **不推荐** — 可编译但有更好替代。
> MicroAPI 幻觉完整表 -> api_reference_regbase.md §8；DAG Vec:: 幻觉 -> api_reference_dag.md §2。

### 命名空间错误（禁止）

| 幻觉 API | 正确替代 | 说明 |
|---------|---------|------|
| `MicroAPI::RoundMode::*` | `RoundMode::*`（无 MicroAPI 前缀） | RoundMode 在 AscendC 命名空间，不在 MicroAPI 内 |
| `MicroAPI::Neg()` | `Muls(dst, src, -1.0f)` | AscendC 无 Neg 函数，用 Muls 乘 -1 实现 |
| `MicroAPI::Reciprocal` | `Reciprocal()`（AscendC 基础 API）或 `Vec::Reciprocal`（DAG） | Reciprocal 存在，但不要加 MicroAPI:: 前缀 |
| `optiling::`（在 kernel 侧） | `tiling::` 命名空间 | kernel 侧 TilingData 在 `tiling::` 命名空间，`optiling::` 仅 host 侧可用 |

### 命名空间错误（不推荐，可编译但应避免）

| 不推荐 API | 推荐替代 | 说明 |
|---------|---------|------|
| `CMP_MODE::*`（带下划线） | `CMPMODE::GT`, `CMPMODE::EQ` 等 | `CMP_MODE::` 是 MicroAPI 别名，可编译但不推荐；优先用 `CMPMODE::` |

### 不存在的函数/方法（禁止）

| 幻觉 API | 正确替代 | 说明 |
|---------|---------|------|
| `SetWaitFlag()` | `SetFlag<HardEvent>()` + `WaitFlag<HardEvent>()` | SetWaitFlag 不是 Ascend C API |
| `CAST_B16_TO_B32`（作为函数名） | `Cast` + `CastTrait` 配置 | 不存在此函数，类型转换用 Cast 模板 |
| `gert::RuntimeAttrs::GetAttrSize()` | `GetAttrNum()` 获取属性个数，`GetAttrPointer<T>(i)` 取值 | 无 GetAttrSize 方法 |
| `VSEL_SCALAR_TENSOR_MODE` | `SELMODE::VSEL_TENSOR_TENSOR_MODE` | 不存在 scalar-tensor 模式，用 Duplicate 先填充 tensor |
| `sqrtf()` / `fabsf()` / C 数学函数 | `Sqrt()` / `Abs()`（AscendC 张量操作） | 标准向量 kernel 中不可用标准 C 数学库。例外：SIMT kernel（`_simt.h`）可使用，设备内置函数（`__expf`, `isinf`, `isnan`）可用 |
| `GetCompiledInfo()` 混淆 | `GetCompiledInfo<T>()` 在 TilingParseContext*（编译期）；`GetCompileInfo()` 在 TilingContext*（运行时）| 两者不同 |

### Host 侧不存在的方法

| 幻觉 API | 正确替代 | 说明 |
|---------|---------|------|
| `gert::Shape::GetStorageShape()` | `storageShape->GetStorageShape()` | `GetStorageShape()` 是 `gert::StorageShape` 的方法。`context->GetInputShape(i)` 返回 `StorageShape*`，在其上调用有效 |
| `SetVar()` 作为独立 API | DAG scheduler 的 `SetVar<T, index>(value)` 方法 | SetVar 是 DAG scheduler（ElewiseSch, ReduceSch）上的方法，不是独立 API 或 BaseTiling 方法 |
| `using namespace optiling`（在 kernel 侧） | 直接引用 `tiling::` 命名空间类型 | kernel 侧无 optiling 命名空间，引入会导致编译错误 |
| `GetOptionalInputTensorSize()` 作为 TilingContext 方法 | 用户自定义 helper 函数 | 非 TilingContext 原生方法 |

### membase 范式 API（禁止在 regbase 代码中使用）

> 以下 API 属于 membase 编程范式（ascend910b），在 regbase (ascend950) 代码中**不可使用**。

| 禁止 API | 说明 |
|---------|------|
| `DataCopy(dst_local, src_gm, ...)` 基于 LocalTensor 的 membase 数据搬运模式 | regbase 使用 `DataCopy<T, LoadDist>` / `DataCopy<T, StoreDist>` 模式 |
| `CopyIn()` / `Compute()` / `CopyOut()` 三阶段 membase 方法 | membase 范式的三阶段分离模式，regbase 使用不同的执行流程 |

> **澄清：TPipe/TQue/TBuf 在 regbase 中可以使用**
>
> 生产级 regbase 代码（如 `add_rms_norm_dynamic_quant_regbase_perf.h`）广泛使用 `TPipe pipe_`、`TQue<QuePosition::VECIN, 1>`、`TBuf<TPosition::VECCALC>` 进行 UB 内存分配和 DataCopy 管理。`_apt.cpp` 入口模板也要求 `TPipe pipe;`。
>
> **区别在于**：membase 把 `TQue` 作为标准三阶段执行骨架的一部分；regbase 的核心计算仍然在 `__VEC_SCOPE__` + `RegTensor` 中完成，但 GM↔UB 数据流默认也可通过 `TQue` 的 `EnQue/DeQue` 承接 MTE↔VEC 同步。换句话说，regbase 不是“只允许内存管理、不允许同步”，而是“计算语义不建在 membase 风格的 LocalTensor 算子链上”。
>
> 以下与 TQue 配合的 **membase 同步模式**仍然禁止：
> - 把 `TQue::EnQue()` / `TQue::DeQue()` 理解成“只能用于 membase、regbase 不能用”是错误的；真正禁止的是把 regbase 代码退化成 membase 风格的 LocalTensor 算子链
> - `CopyIn()` / `Compute()` / `CopyOut()` 三阶段 membase 分离模式
