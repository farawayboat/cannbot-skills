# Implementer Module: ascend950 regbase（纯 regbase，无 DAG）

> 条件加载模块。加载条件：`kernel_mode == "regbase"`
> 前提：已读取 agents/ascendc-fusion-ops/implementer/main.md 核心部分。

## ascend950 实现模板（regbase）

### 概述：regbase vs membase 差异

ascend950 使用 **regbase** API 风格，与 ascend910b 的 membase 风格有根本性差异：

| 维度 | membase (ascend910b) | regbase (ascend950) |
|------|---------------------|---------------------|
| **计算域** | 直接在 LocalTensor 上操作 | `__VEC_SCOPE__` + RegTensor + MaskReg |
| **数据搬运** | DataCopy(GM↔UB) | DataCopy with LoadDist/StoreDist 模式 |
| **同步机制** | TQue EnQue/DeQue 驱动 membase 自动同步 | TQue EnQue/DeQue 提供 MTE↔VEC 同步（推荐）；`__VEC_SCOPE__` 内部由 framework 自动流水；禁止默认使用 `PipeBarrier<PIPE_ALL>` |
| **计算指令** | AscendC::Add/Mul/... | MicroAPI::Add/Mul/Cast/... |
| **掩码控制** | 由长度参数隐式推断 | MaskReg 显式控制有效元素 |
| **半精度处理** | Cast(fp16→fp32) 显式转换 | LoadDist::DIST_UNPACK_B16 + CastTrait |
| **地址访问** | LocalTensor 直接索引 | `__local_mem__ T*` 指针 + offset |
| **Init/Process** | 签名相同 | 签名相同（pipe.InitBuffer 等完全一致） |


> **⛔ 禁止空 Process()**：`_regbase.h` 中 `void Process()` 必须包含完整的 CopyIn→Compute→CopyOut 调用链。`void Process() {}` 或仅含注释的空实现会被 gate check 自动拒绝。每个 Process() 内部必须至少有 `__VEC_SCOPE__` 块和 DataCopy 操作。

#### UB 分配决策树

1. 需要 GM↔UB 搬运？
   - 是 → **默认使用 `TQue<VECIN/VECOUT, 2>`**（双缓冲 + 自动 MTE↔VEC 同步）
   - 单次搬运、无双缓冲收益、常量表一次性加载？ → 允许 `TBuf + DataCopy`，但 `design.md` 必须写清理由
2. 需要 VEC 内纯中间量（reduce scratch、类型提升 temp）？
   - 是 → **使用 `TBuf<VECCALC>`**，通过 `.Get<T>()` 取 LocalTensor
3. 禁用：`LocalMemAllocator`（遗留 API）

### 核心 API 速查

#### 标准 using 声明（所有 regbase 文件必需）

```cpp
namespace {OpName} {
using namespace AscendC;
using namespace AscendC::MicroAPI;
using AscendC::MicroAPI::CreateMask;
using AscendC::MicroAPI::LoadDist;
using AscendC::MicroAPI::LocalMemBar;
using AscendC::MicroAPI::MaskPattern;
using AscendC::MicroAPI::MaskReg;
using AscendC::MicroAPI::MemType;
using AscendC::MicroAPI::RegTensor;
using AscendC::MicroAPI::StoreDist;
using AscendC::MicroAPI::UpdateMask;
```

#### RegTensor / MaskReg / __VEC_SCOPE__

```cpp
__VEC_SCOPE__
{
    // RegTensor: 声明必须在 VEC_SCOPE 内部
    RegTensor<float> vReg, vRegTmp;
    RegTensor<half> xFp16Reg;

    // MaskReg: 控制向量运算的有效元素
    MaskReg maskReg;

    // 动态 mask（根据剩余元素数）
    uint32_t sreg = (uint32_t)calCount;
    maskReg = UpdateMask<float>(sreg);  // sreg 会被自动减少 VL

    // 预定义 mask 模式
    MaskReg pregFull = CreateMask<float, MaskPattern::ALL>();
    MaskReg pregOne  = CreateMask<float, MaskPattern::VL1>();
    MaskReg pregHalf = CreateMask<float, MaskPattern::H>();

    // 循环变量必须为 uint16_t
    for (uint16_t i = 0; i < repeatTimes; i++) {
        maskReg = UpdateMask<float>(sreg);
        // ... 计算
    }
}
```

**规则**：
- 所有 RegTensor/MaskReg 的**声明必须在 `__VEC_SCOPE__` 内部**
- `__VEC_SCOPE__` 内不能调用含有自己 `__VEC_SCOPE__` 的函数
- **循环变量必须用 `uint16_t`**
- UB 地址访问通过 `__local_mem__ T*` 指针（`GetPhyAddr()` 获取）
- **UB 地址 32B 对齐**：所有 DataCopy 的 UB 端地址必须 32 字节对齐（所有方向：GM↔UB、寄存器↔UB）。当目标/源偏移来自运行时参数时，不能假设对齐——必须检查 `offset * sizeof(T) % 32 == 0`，不满足时改用 StoreUnAlign / DataCopyUnAlign。cannsim 不校验此约束。详见 pitfalls_structure.md §1.4

#### MicroAPI 计算指令

| 指令 | 签名 | 说明 |
|------|------|------|
| `Mul` | `Mul(dst, src1, src2, mask)` | 向量乘 |
| `Muls` | `Muls(dst, src, scalar, mask)` | 向量标量乘 |
| `Add` | `Add(dst, src1, src2, mask)` | 向量加 |
| `Adds` | `Adds(dst, src, scalar, mask)` | 向量标量加 |
| `Sub` | `Sub(dst, src1, src2, mask)` | 向量减 |
| `Div` | `Div(dst, src1, src2, mask)` | 向量除 |
| `Mula` | `Mula(acc, src1, src2, mask)` | 乘加 (acc += src1 * src2) |
| `Abs` | `Abs(dst, src, mask)` | 绝对值 |
| `Sqrt` | `Sqrt(dst, src, mask)` | 平方根 |
| `Duplicate` | `Duplicate(reg, value, mask)` | 填充常数 |
| `ReduceSum` | regbase: `ReduceSum(dst, src, mask)` / membase: `ReduceSum(dst, src, workBuf, count)` | 归约求和 — **membase 必须提供 workBuf** |
| `ReduceMax` | regbase: `ReduceMax(dst, src, mask)` / membase: `ReduceMax(dst, src, workBuf, count)` | 归约最大 — **membase 必须提供 workBuf** |
| `Select` | `Select(dst, val, src, cmpReg)` | 条件选择 |
| `CompareScalar` | `CompareScalar(cmpReg, src, scalar, mask)` | 比较生成 mask |
| `Cast` | `Cast<DstT, SrcT, trait>(dst, src, mask)` | 类型转换 |
| `ShiftLefts` | `ShiftLefts(dst, src, shift, mask)` | 位左移 |
| `Pack` | `Pack(dst, src)` | 打包 (uint32→uint16) |

#### LoadDist / StoreDist 模式

```cpp
// 加载 half/bf16 解包到 32-bit 寄存器布局
DataCopy<half, LoadDist::DIST_UNPACK_B16>(xFp16Reg, srcAddr + offset);
DataCopy<bfloat16_t, LoadDist::DIST_UNPACK_B16>(xBf16Reg, srcAddr + offset);

// 加载 float 普通方式
DataCopy<float, LoadDist::DIST_NORM>(dst, srcAddr + offset);

// 广播加载单个 float 到所有通道
DataCopy<float, LoadDist::DIST_BRC_B32>(rstdReg, rstdAddr + offset);

// 存储 float→half/bf16（打包）
DataCopy<DX, StoreDist::DIST_PACK_B32>(yAddr + offset, yB16Reg, maskReg);

// 存储 float 普通方式
DataCopy<float, StoreDist::DIST_NORM>(dstAddr + offset, srcReg, maskReg);

// 存储第一个元素（归约结果）
DataCopy<float, StoreDist::DIST_FIRST_ELEMENT_B32>(dstAddr + idx, sumReg, pregOne);
```

#### CastTrait 定义

CastTrait 是 `{RegLayout, SatMode, MaskMergeMode, RoundMode}` 四元组：

```cpp
// 半精度→fp32（加载解包后的 Cast）
constexpr static CastTrait CAST_B16_TO_B32 = {
    RegLayout::ZERO, SatMode::UNKNOWN, MaskMergeMode::ZEROING, RoundMode::UNKNOWN};

// fp32→半精度（存储前的 Cast）
constexpr static CastTrait CAST_B32_TO_B16 = {
    RegLayout::ZERO, SatMode::NO_SAT, MaskMergeMode::ZEROING, RoundMode::CAST_RINT};

// fp32→int16（量化中间步骤）
constexpr static CastTrait CAST_F32_TO_I16 = {
    RegLayout::ZERO, SatMode::NO_SAT, MaskMergeMode::ZEROING, RoundMode::CAST_RINT};

// fp16→int8（量化输出）
constexpr static CastTrait CAST_F16_TO_I8 = {
    RegLayout::ZERO, SatMode::NO_SAT, MaskMergeMode::ZEROING, RoundMode::CAST_TRUNC};
```

#### VL 常量获取

```cpp
// 方式 1：编译期常量
constexpr uint32_t VL = AscendC::VECTOR_REG_WIDTH / sizeof(float);

// 方式 2：平台 API
constexpr uint32_t VL_FP32 = platform::GetVRegSize() / sizeof(float);
```

### 文件结构与构建

#### 文件组织

```
<op_name>/
├── op_kernel/
│   ├── arch35/
│   │   ├── <op_name>_regbase.h          # regbase Kernel（核心）
│   │   └── <op_name>_regbase_common.h   # 公共计算函数（如有）
│   ├── <op_name>_struct.h               # TilingData
│   └── <op_name>_apt.cpp                # 核函数入口
├── op_host/
│   ├── arch35/
│   │   ├── <op_name>_tiling_arch35.h
│   │   └── <op_name>_tiling_arch35.cpp
│   ├── <op_name>_def.cpp
│   └── <op_name>_infershape.cpp
├── CMakeLists.txt
├── examples/
└── README.md
```

#### CMakeLists.txt

**ops-math 仓库**（add_all_modules_sources）：
```cmake
set(SUPPORT_COMPUTE_UNIT "ascend950")
set(SUPPORT_TILING_DIR "arch35")

add_all_modules_sources(
    OPTYPE {op_name}
    ACLNNTYPE aclnn
    COMPUTE_UNIT ${SUPPORT_COMPUTE_UNIT}
    TILING_DIR ${SUPPORT_TILING_DIR}
    DISABLE_IN_OPP TRUE
)
```

**ops-nn 仓库**（add_modules_sources，两种模式参见 ascend910b 的"模式 A/B"）：
```cmake
# 模式 A：算子根目录直接调用（简单算子）
set(SUPPORT_COMPUTE_UNIT "ascend950")
set(SUPPORT_TILING_DIR "arch35")
add_modules_sources(HOSTNAME ${OPHOST_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR}
    OPTYPE {op_name} ACLNNTYPE aclnn COMPUTE_UNIT ${SUPPORT_COMPUTE_UNIT}
    TILING_DIR ${SUPPORT_TILING_DIR} DISABLE_IN_OPP TRUE)

# 模式 B：op_host/CMakeLists.txt（复杂算子）
add_modules_sources(HOSTNAME ${OPHOST_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR}
    OPTYPE {op_name} ACLNNTYPE aclnn DEPENDENCIES {dep_if_any})
# 此时 COMPUTE_UNIT/TILING_DIR 在算子根目录的 CMakeLists.txt 中设置
```

### TilingData（regbase 手写 tiling 结构）

regbase 模式使用 `BEGIN_TILING_DATA_DEF` 手写 tiling 结构。不使用 `EleBaseTilingData`（那是 DAG 框架的 tiling 结构）。

```cpp
#ifndef {OP_NAME_UPPER}_STRUCT_H
#define {OP_NAME_UPPER}_STRUCT_H

#include "register/tilingdata_base.h"

namespace {ClassName}Ns {

BEGIN_TILING_DATA_DEF({ClassName}TilingData)
    TILING_DATA_FIELD_DEF(uint32_t, totalLength);
    TILING_DATA_FIELD_DEF(uint32_t, tileLength);
    TILING_DATA_FIELD_DEF(uint32_t, blockNum);
    // 自定义属性字段（如有）
    // TILING_DATA_FIELD_DEF(float, alpha);
END_TILING_DATA_DEF;

}  // namespace {ClassName}Ns
#endif // {OP_NAME_UPPER}_STRUCT_H
```

> **注意**：`BEGIN_TILING_DATA_DEF` 生成的字段在 host 侧需要通过 `set_xxx()`/`get_xxx()` 访问（private 成员），但在 kernel 侧通过 `GET_TILING_DATA_WITH_STRUCT` 直接访问。

### Kernel 实现模式

#### 模式 A：简单一元/二元（regbase 基础）

regbase kernel 的 Compute 方法在 `__VEC_SCOPE__` 内使用 MicroAPI 指令：

```cpp
// op_kernel/arch35/<op_name>_regbase.h
template <typename T>
__aicore__ inline void ComputeVF(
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

            // Load（半精度需 UNPACK）
            if constexpr (!IsSameType<T, float>::value) {
                DataCopy<T, LoadDist::DIST_UNPACK_B16>(vregT, inAddr + i * VL);
                Cast<float, T, CAST_B16_TO_B32>(vregIn, vregT, mask);
            } else {
                DataCopy(vregIn, inAddr + i * VL);
            }

            // Compute in float（替换为实际计算）
            Mul(vregOut, vregIn, vregIn, mask);  // 示例：square

            // Store（半精度需 PACK）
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

#### 模式 B：归一化（rms_norm regbase）

基于 rms_norm_regbase.h / rms_norm_regbase_common.h。

**类继承结构**：多变体（标准版 / 性能版 / D 维切分版），均包含 `__VEC_SCOPE__` 内的归约计算。

**核心模式** — 双流水线优化：将 numCol 分成两半（addr1/addr2），用两组 RegTensor 并行处理。

**通用辅助函数**（可提取为公共模板）：
```cpp
template <typename T>
__aicore__ inline void LoadAndCastToFp32(
    __local_mem__ T* input, RegTensor<float>& dst, MaskReg& preg, uint32_t offset)
{
    if constexpr (IsSameType<T, half>::value) {
        RegTensor<half> xFp16;
        DataCopy<half, LoadDist::DIST_UNPACK_B16>(xFp16, input + offset);
        Cast<float, half, CAST_B16_TO_B32>(dst, xFp16, preg);
    } else if constexpr (IsSameType<T, bfloat16_t>::value) {
        RegTensor<bfloat16_t> xBf16;
        DataCopy<bfloat16_t, LoadDist::DIST_UNPACK_B16>(xBf16, input + offset);
        Cast<float, bfloat16_t, CAST_B16_TO_B32>(dst, xBf16, preg);
    } else {
        DataCopy(dst, (__local_mem__ float*)(input) + offset);
    }
}

template <typename T>
__aicore__ inline void CastAndStore(
    __local_mem__ T* dst, RegTensor<float>& src, MaskReg& preg, uint32_t offset)
{
    if constexpr (IsSameType<T, float>::value) {
        DataCopy<T, StoreDist::DIST_NORM>(dst + offset, src, preg);
    } else {
        RegTensor<T> packed;
        Cast<T, float, CAST_B32_TO_B16>(packed, src, preg);
        DataCopy<T, StoreDist::DIST_PACK_B32>(dst + offset, packed, preg);
    }
}
```

#### 模式 C：量化（dynamic_quant regbase）

基于 dynamic_quant_regbase_*.h。

**类继承结构**：基类管理 TPipe 指针 + TBuf，子类实现不同量化策略。

**量化链路（int8）**：
```
fp32 → Cast<int16, float, F32ToI16> → Cast<half, int16, I16ToF16>
→ Cast<int8, half, F16ToI8> → StoreDist::DIST_PACK4_B32
```

**特殊 API**：`DataCopyUnAlign` / `DataCopyUnAlignPost` 用于非对齐的量化输出。

#### 模式 D：注意力（flash_attention regbase）

flash_attention 系列是最复杂的 regbase 算子，不提供完整模板。以下为结构概述和参考路径。

**架构特征**：
- 19 个 constexpr 模板参数（KernelTypeKey, ImplMode, DataType, Layout, Bmm1Format, 等）
- Cube+Vector 混合：AIC 执行 BMM1/BMM2 (Matmul)，AIV 执行 softmax/mask/dropout
- 使用 `REGIST_MATMUL_OBJ` 注册矩阵乘法对象
- TilingData 内嵌 `TCubeTiling`（Matmul 的 tiling 参数）

**Cube+Vector 分派模式**：
```cpp
// flash_attention_score 的 kernel 入口
template <uint64_t ...constexpr_params>
__global__ __aicore__ void flash_attention_score(...) {
#ifdef __DAV_C220_CUBE__
    // AIC 核：执行 BMM1 (Q*K) 和 BMM2 (Attn*V)
    FlashAttentionScoreCube<...> op;
    op.Init(...); op.Process();
#else
    // AIV 核：执行 softmax、mask、dropout
    FlashAttentionScoreVector<...> op;
    op.Init(...); op.Process();
#endif
}
```

**关键 API**：
- `ASCEND_IS_AIV` / `ASCEND_IS_AIC` — 运行时核类型判断
- `REGIST_MATMUL_OBJ(&pipe, matmulObj)` — 注册 Cube matmul 对象
- `KERNEL_TYPE_MIX_AIC_1_0` — Cube+Vector 混合模式声明

**参考算子**（按复杂度递增）：
1. `ops-transformer/attention/scatter_pa_kv_cache/` — 10 种 mode，纯数据搬运
2. `ops-transformer/attention/flash_attention_score/` — 22 个 kernel 文件
3. `ops-transformer/attention/incre_flash_attention/` — 36 个 kernel 文件，多架构
4. `ops-transformer/attention/prompt_flash_attention/` — 73 个 kernel 文件，最复杂

> 注意：自定义算子通常不需要实现 flash_attention 级别的复杂度。
> 如需 Cube+Vector 混合（如量化+matmul），参考 `ops-nn/quant/flat_quant/` 更为合适。

### 核函数入口与 TILING_KEY 分发

```cpp
// op_kernel/<op_name>_apt.cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "arch35/<op_name>_regbase.h"
#include "<op_name>_struct.h"

using namespace AscendC;
using namespace {ClassName}Ns;

extern "C" __global__ __aicore__ void {op_name}(
    GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);  // regbase 必须声明
    REGISTER_TILING_DEFAULT({ClassName}TilingData);
    GET_TILING_DATA_WITH_STRUCT({ClassName}TilingData, tilingData, tiling);

    TPipe pipe;
    if (TILING_KEY_IS(5000UL)) {
        // 标准 regbase
        {ClassName}Regbase<DTYPE_X> op;
        op.Init(x, y, &tilingData);
        op.Process();
    } else if (TILING_KEY_IS(5001UL)) {
        // SplitD 变体
        {ClassName}RegbaseSplitD<DTYPE_X> op;
        op.Init(x, y, &tilingData);
        op.Process();
    }
}
```

**多 TILING_KEY regbase 分发**

实际 regbase 算子常有 3+ 个 TilingKey 变体。组织方式：

```cpp
// 为每种变体使用语义化 TilingKey
#define REGBASE_NORMAL     5000UL
#define REGBASE_SPLITD     5001UL
#define REGBASE_FULLLOAD   5002UL
#define REGBASE_EMPTY      5003UL  // 空 tensor 快速路径

extern "C" __global__ __aicore__ void {op_name}(..., GM_ADDR tiling) {
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT({ClassName}TilingData);
    GET_TILING_DATA_WITH_STRUCT({ClassName}TilingData, tilingData, tiling);
    TPipe pipe;

    if (TILING_KEY_IS(REGBASE_NORMAL)) {
        {ClassName}Regbase<DTYPE_X> op; op.Init(...); op.Process();
    } else if (TILING_KEY_IS(REGBASE_SPLITD)) {
        {ClassName}RegbaseSplitD<DTYPE_X> op; op.Init(...); op.Process();
    } else if (TILING_KEY_IS(REGBASE_FULLLOAD)) {
        {ClassName}RegbaseFullLoad<DTYPE_X> op; op.Init(...); op.Process();
    } else if (TILING_KEY_IS(REGBASE_EMPTY)) {
        return;  // 空 tensor 直接返回
    }
}
```

> **regbase TilingKey 分配约定**：5000-5999 为 regbase 专用范围（membase 用 0-4999）。
> 双平台算子中，避免两种 API 风格的 TilingKey 冲突。

### _apt.cpp 必须包含的完整元素清单

生成 `_apt.cpp` 时，必须确保以下 6 个元素**全部存在**，缺少任何一个都会导致编译或运行时错误：

1. **Include 头文件**：`kernel_operator.h` + `kernel_tiling/kernel_tiling.h` + `arch35/<op_name>_regbase.h` + `<op_name>_struct.h`
2. **KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)**：regbase 核函数必须声明此宏，否则运行时调度失败
3. **REGISTER_TILING_DEFAULT({ClassName}TilingData)**：TilingParse 注册宏，告诉运行时如何解析 tiling buffer。**遗漏此行会导致 tiling 数据无法传入 kernel，所有 tiling 字段读到零值**
4. **GET_TILING_DATA_WITH_STRUCT({ClassName}TilingData, tilingData, tiling)**：实际解析 tiling buffer 为结构体
5. **TPipe pipe;**：regbase 模式需要声明 TPipe，且**可以使用 TQue/TBuf** 进行 UB 内存分配（生产代码普遍使用）
6. **所有 TilingKey 分支的 if/else if 链**：每个 `SetTilingKey` 的值都必须有对应的 `TILING_KEY_IS` 分支

**常见遗漏**：第 3 项 `REGISTER_TILING_DEFAULT` 最容易被遗漏，因为参考代码中有时与 `GET_TILING_DATA_WITH_STRUCT` 写在一起不容易分辨。两者缺一不可。

**`.cpp` 文件格式提醒**：`_apt.cpp` 是 `.cpp` 实现文件，**不需要 include guard**（`#ifndef/#define/#endif`）。Include guard 仅用于 `.h` 头文件。

### 半精度处理（LoadDist::DIST_UNPACK_B16 + CastTrait）

regbase 的半精度处理统一模式：
1. 用 `DataCopy<half, LoadDist::DIST_UNPACK_B16>` 加载到 `RegTensor<half>`
2. 用 `Cast<float, half, CAST_B16_TO_B32>` 转为 `RegTensor<float>`
3. 在 float 域做所有计算
4. 用 `Cast<T, float, CAST_B32_TO_B16>` 转回
5. 用 `DataCopy<T, StoreDist::DIST_PACK_B32>` 存储

---

## ascend950（regbase）特有规则

29. **opFile.value 带 _apt 后缀**：用 `"{op_name}_apt"`
30. **Tiling 目录名为 arch35/**：`op_host/arch35/`，对应 CMakeLists.txt 中 `TILING_DIR "arch35"`
31. **TilingData 使用手写 tiling 结构**：使用 `BEGIN_TILING_DATA_DEF` 手写 tiling 结构（非 DAG 模式下不使用 EleBaseTilingData）
32. **regbase kernel 文件放在 arch35/ 下**：命名通常含 `_regbase` 后缀
33. **__VEC_SCOPE__ 包裹向量计算**：regbase 的向量操作必须在 `__VEC_SCOPE__` 内执行。尽量把计算逻辑融合在同一个 `__VEC_SCOPE__` 内——硬件对 VF block 内的指令做流水调度，跨 block 有额外开销。辅助函数用 `__simd_callee__` 会被内联到调用者的 VF block 中。详见 pitfalls_api.md §25a
34. **MaskReg 控制有效元素**：通过 `UpdateMask<float>(sreg)` 动态设置，sreg 自动递减
34a. **UpdateMask 计数器必须在外层循环内重置**：`UpdateMask<T>(sreg)` 会原地修改 sreg（`sreg -= VL`）。如果尾块的 tailReminder 等计数变量在行循环外初始化而未在每行开始时重置，第二行起 uint32 下溢为极大值，mask 变满掩码导致越界。正确做法：用 const 保存原始值，每行 `uint32_t tailRem = tailRemConst;` 重新赋值后再传给 UpdateMask
35. **VEC_SCOPE 内循环变量必须为 uint16_t**：编译器要求
36. **KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)**：regbase 核函数入口必须声明
37. **LoadDist/StoreDist 模式选择**：半精度用 DIST_UNPACK_B16/DIST_PACK_B32，float 用 DIST_NORM，广播用 DIST_BRC_B32
38. **CastTrait 四元组格式**：`{RegLayout, SatMode, MaskMergeMode, RoundMode}` — 按需求查表定义

46. **KERNEL_TYPE_MIX_AIV_1_0 使用场景**：当 AIV 核间需要通过 workspace 同步/通信时
    （如索引算子的跨核去重），使用 MIX_AIV_1_0 替代 AIV_ONLY。
    必须配套 SetSysWorkspace(workspace)

47. **TilingKey 范围分区**：双平台算子中，membase 使用 0-4999，regbase 使用 5000-5999，
    避免 TilingKey 冲突

48. **多模板参数入口函数**：除 schMode 外，可增加 dType、Reduction、quantMode 等
    uint64_t constexpr 参数。每增加一维，须在 ASCENDC_TPL_ARGS_DECL 中声明并在
    ASCENDC_TPL_SEL 中枚举所有组合

49. **aclnnSupport.value 配置键**：部分算子（如 embedding_dense_grad、fused_mat_mul）
    使用 ExtendCfgInfo("aclnnSupport.value", "support_aclnn") 替代 opFile.value，
    用于指定 aclnn 层支持方式

61. **GLU 系列 InferShape 头文件**：GLU 系列算子（glu, swi_glu, ge_glu 等）的 infershape
    需要做 dimension split 检查，会用到 `OP_CHECK_NULL_WITH_CONTEXT`、`OP_LOGE` 等宏。
    这些宏来自 `Ops::Base` 命名空间（使用 `using namespace Ops::Base;` 是正确的）。
    **必须确保包含以下头文件**：`#include "register/op_impl_registry.h"` 和
    `#include "graph/utils/type_utils.h"`（提供 shape 工具函数）。缺少这些 include 是
    GLU 系列算子编译失败的首要原因（6/19 编译失败）。

64. **禁止在 _tiling_arch35.h 中继承 TilingBaseClass（致命）**：
    arch35 tiling 必须使用**函数式 DoTiling 模式**（自由函数 + `IMPL_OP_OPTILING` 宏注册）。
    禁止定义继承 `TilingBaseClass` 的 class（含 `RunTiling`/`CalcTilingParams`/`DoOpTiling`
    等方法）。`TilingBaseClass` 是 membase/ops-nn 索引算子专属基类，arch35 编译单元无此
    头文件和链接库，使用后产生 28+ 编译错误（`has not been declared`/`does not name a type`）。
    正确模式：定义 `ge::graphStatus TilingArch35{OpName}(gert::TilingContext* context)`
    自由函数，通过 `IMPL_OP_OPTILING({OpName}).Tiling(...)` 注册（见本文 §Tiling 逻辑模板）。
    _tiling_arch35.h 必需 include 清单见 `${PLATFORM_DIR}/regbase/pitfalls_*.md` §9.2b。

---

### 手写 Tiling 完整模板（regbase 模式专用）

#### _struct.h（kernel 侧 TilingData）

regbase 模式下，`_struct.h` 使用 `BEGIN_TILING_DATA_DEF` 宏定义 tiling 结构：

```cpp
#ifndef {OP_NAME_UPPER}_STRUCT_H
#define {OP_NAME_UPPER}_STRUCT_H

#include "register/tilingdata_base.h"

namespace {ClassName}Ns {

BEGIN_TILING_DATA_DEF({ClassName}TilingData)
    TILING_DATA_FIELD_DEF(uint32_t, totalLength);
    TILING_DATA_FIELD_DEF(uint32_t, tileLength);
    TILING_DATA_FIELD_DEF(uint32_t, blockNum);
    // 自定义属性字段（如有）
    // TILING_DATA_FIELD_DEF(float, alpha);
END_TILING_DATA_DEF;

}  // namespace {ClassName}Ns
#endif // {OP_NAME_UPPER}_STRUCT_H
```

> **注意**：`BEGIN_TILING_DATA_DEF` 生成的字段在 host 侧需要通过 `set_xxx()`/`get_xxx()` 访问（private 成员），但在 kernel 侧通过 `GET_TILING_DATA_WITH_STRUCT` 直接访问。

#### _tiling_arch35.h（Tiling 声明）

```cpp
#ifndef OP_IMPL_{OP_NAME}_TILING_ARCH35_H_
#define OP_IMPL_{OP_NAME}_TILING_ARCH35_H_

#include "register/tilingdata_base.h"
#include "register/op_impl_registry.h"

namespace optiling {
ge::graphStatus TilingArch35{ClassName}(gert::TilingContext* context);
}  // namespace optiling
#endif
```

#### _tiling_arch35.cpp（手写 Tiling 实现）

手写 tiling 不使用 `ElewiseBaseTiling::DoTiling`，而是直接计算分片参数：

```cpp
#include "<op_name>_tiling_arch35.h"
#include "../../op_kernel/<op_name>_struct.h"
#include "register/op_def_registry.h"
#include "tiling/platform/platform_ascendc.h"

using namespace ge;

namespace optiling {

static ge::graphStatus TilingArch35{ClassName}(gert::TilingContext* context) {
    auto platformInfo = context->GetPlatformInfo();
    auto platform = platform_ascendc::PlatformAscendC(platformInfo);
    uint32_t coreNum = platform.GetCoreNumAiv();
    uint64_t ubSize = 0;
    platform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);

    auto inputShape = context->GetInputShape(0);
    uint32_t totalLength = 1;
    for (uint32_t i = 0; i < inputShape->GetStorageShape().GetDimNum(); i++) {
        totalLength *= inputShape->GetStorageShape().GetDim(i);
    }

    // 计算分片
    uint32_t tileLength = ubSize / (2 * sizeof(float));  // 双 buffer
    tileLength = (tileLength / 32) * 32;  // 32 字节对齐
    uint32_t blockNum = (totalLength + tileLength - 1) / tileLength;
    blockNum = std::min(blockNum, coreNum);

    auto tiling = context->GetTilingData<{ClassName}Ns::{ClassName}TilingData>();
    tiling->set_totalLength(totalLength);
    tiling->set_tileLength(tileLength);
    tiling->set_blockNum(blockNum);

    context->SetTilingKey(5000UL);
    context->SetBlockDim(blockNum);
    size_t* ws = context->GetWorkspaceSizes(1);
    ws[0] = 0;
    return ge::GRAPH_SUCCESS;
}

IMPL_OP_OPTILING({ClassName}).Tiling(TilingArch35{ClassName});

}  // namespace optiling
```

#### _apt.cpp（regbase 入口，无 DAG 调度器）

regbase 模式的 `_apt.cpp` 不含 `elewise_sch.h`：

```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "arch35/<op_name>_regbase.h"
#include "<op_name>_struct.h"

using namespace AscendC;
using namespace {ClassName}Ns;

extern "C" __global__ __aicore__ void {op_name}(
    GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT({ClassName}TilingData);
    GET_TILING_DATA_WITH_STRUCT({ClassName}TilingData, tilingData, tiling);
    TPipe pipe;
    if (TILING_KEY_IS(5000UL)) {
        {ClassName}Regbase<DTYPE_X> op;
        op.Init(x, y, &tilingData);
        op.Process();
    }
}
```

---

### 参考算子列表（regbase 模式）

以下算子使用纯 regbase 模式（无 DAG），可作为参考：

| 算子 | 仓库 | 特点 |
|------|------|------|
| celu_v2 | ops-nn | 带属性的一元 activation，手写 tiling |
| elu | ops-nn | 一元 activation，手写 tiling |
| segsum | ops-math | 归约类 regbase 算子 |
| foreach_add_scalar | ops-math | foreach 模式 regbase |
| rms_norm | ops-nn | 归一化 regbase（多变体 TilingKey）|

---

### 性能硬约束

65. **向量化归约（强制）**：归约操作（max, sum, min, mean）必须使用 `ReduceMax` / `ReduceSum` API。
    禁止 `for` 循环 + `GetValue()` 标量逐元素归约。ReduceMax/ReduceSum 需要 work buffer
65a. **优先向量操作，避免标量操作**：Vector 单元每周期处理一整个向量（64 float），
    标量逐元素处理性能差 1~2 个数量级。计算逻辑优先用向量 API（Mul/Add/Abs/Cast/ReduceMax 等），
    条件分支用 Compare+Select 替代 if-else 逐元素判断，常量填充用 Duplicate 不要循环 SetValue。
    标量操作仅限于：读取归约结果、索引计算、VEC_SCOPE 外的控制流。详见 pitfalls_api.md §4.0a
    （大小 = count 元素），参考 `${PLATFORM_DIR}/performance_patterns.md` §2。

65b. **MTE 搬运尽量大块、对齐**：MTE2/MTE3 按 Cache Line 粒度（128B/256B/512B）访问 GM，
    小块多次搬运效率远低于大块一次搬运（>=16KB 时流水满载）。优先用 blockCount>1 合并多行搬运，
    GM 地址对齐到 512B（理想）或至少 32B，blockLen 对齐到 32B。
    输出为多段拼接时在 UB 内拼好后一次搬出，避免碎片化搬运。详见 performance_patterns.md §3a

66. **Full-Load 快速路径**：如果 design.md 标注 full_load 可行，必须实现 full-load 路径。
    full-load 路径：整行数据驻留 UB，所有 pass 在 UB 内完成，无 workspace 写回。
    使用独立 TilingKey 范围（如 201-299）与 non-full-load 路径（101-199）区分。

67. **Multi-Pass 同步屏障**：3-pass 归约算子的 non-full-load 路径，Pass 2 写回 workspace 后、
    Pass 3 读取 workspace 前，必须插入 `PipeBarrier<PIPE_ALL>()`。缺失同步 = 数据一致性 bug。

68. **Workspace 上限保护**：tiling 代码中分配 workspace 时必须检查上限（256MB）。超限时
    调整 blockFactor 或切换 recompute 策略。

69. **实现前读取性能文档**：实现归约/normalization 类算子前，必须 Read `${PLATFORM_DIR}/performance_patterns.md`
    确认最优策略，不可跳过。
