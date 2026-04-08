<!-- @file: api_reference.md
     @topic: api, kernel, regbase, ascend950
     @agents: implementer, compile_debugger
     @platform: ascend950 -->
# ascend950 regbase Kernel API Reference

> 本文件覆盖 ascend950 (arch35) regbase 编程范式的 Kernel 侧 API。
> 消费者：implementer（ascend950 算子）、compile_debugger
> 前置条件：`#if (__NPU_ARCH__ == 3101)` 或 `#ifdef __CCE_AICORE__`

> **⚠ 范式隔离警告（PARADIGM ISOLATION WARNING）**
>
> 本文件描述的是 **regbase（MicroAPI / RegTensor）** 接口，与 membase（LocalTensor / TPipe）是**完全不同的编程范式**。
>
> **CANN 官方文档（`ascendc_dev_guide/04_API参考/`）中 1435+ 次出现 `LocalTensor`、0 次出现 `RegTensor`**——
> 官方文档的 API 约束（地址重叠规则、参数签名、count 语义等）**仅适用于 membase**，不可直接套用到 regbase。
>
> 关键区别速查（详见 `common_pitfalls.md` §33）：
>
> | 维度 | regbase (本文件) | membase (`api_reference_membase.md`) |
> |------|-----------------|--------------------------------------|
> | 类型 | `RegTensor<T>` | `LocalTensor<T>` |
> | Cast 签名 | `Cast<DstT, SrcT, CastTrait>(dst, src, mask)` | `Cast(dst, src, RoundMode, count)` |
> | Cast 原地 | **不支持**（dst/src 必须不同寄存器） | 支持（via ReinterpretCast 共享 UB 地址） |
> | 元素控制 | `MaskReg`（硬件掩码寄存器） | `uint32_t count`（元素计数） |
> | 地址重叠 | 不适用（寄存器无地址概念） | 有约束（单次完全重叠或完全不重叠） |
> | 命名空间 | `AscendC::MicroAPI::` | `AscendC::` |
> | 作用域 | 必须在 `__VEC_SCOPE__` 内 | 无作用域限制 |

本文件从以下来源整合：
- `api_reference.md` §3.1–3.7（原始 regbase 接口节）
- `setctrlspr_guide.md`（完整合并为 §SPR 节）
- `ops-nn/` 和 `ops-transformer/` 中 arch35/ 目录的实际算子代码

---

<!-- @keywords: RegTensor, MaskReg, __VEC_SCOPE__, CreateMask, UpdateMask, regbase, arch35, using声明, 寄存器作用域, MicroAPI -->
## §1 RegTensor / MaskReg / __VEC_SCOPE__

### §1.1 标准 using 声明

```cpp
// 所有 regbase 文件必需
using AscendC::Mul;
using AscendC::Add;
using AscendC::Sub;
using AscendC::Abs;
using AscendC::RegTensor;
using AscendC::MaskReg;
using AscendC::CreateMask;
using AscendC::UpdateMask;
```

### §1.2 核心类型与作用域

```cpp
// __VEC_SCOPE__：regbase 计算作用域（所有 MicroAPI 调用必须在此作用域内）
__VEC_SCOPE__ {
    // RegTensor：寄存器级 Tensor（自动管理寄存器分配）
    RegTensor<float> regX, regY, regTmp;

    // MaskReg：掩码寄存器
    MaskReg maskReg;
    CreateMask(maskReg, count);  // 创建 count 个元素的掩码
    UpdateMask(maskReg);          // 应用掩码
}
```

---

<!-- @keywords: MicroAPI, Abs, Exp, Relu, Sqrt, Reciprocal, Mul, Add, Sub, Muls, Adds, Compare, Select, 一元指令, 二元指令, 标量运算 -->
## §2 MicroAPI 计算指令

```cpp
__VEC_SCOPE__ {
    RegTensor<float> regX, regY, regTmp;

    // 一元
    Abs(regY, regX);
    Exp(regY, regX);
    Relu(regY, regX);
    Sqrt(regY, regX);
    Reciprocal(regY, regX);

    // 二元
    Mul(regY, regX, regTmp);
    Add(regY, regX, regTmp);
    Sub(regY, regX, regTmp);

    // 标量运算
    Muls(regY, regX, 0.5f);
    Adds(regY, regX, 1.0f);

    // 比较 + 选择
    Compare(cmpResult, regX, regTmp);
    Select(regY, regX, regTmp, selMask);
}
```

---

<!-- @keywords: LoadDist, StoreDist, GM, DIST_UNPACK_B16, DIST_NORM, DIST_BRC_B32, DIST_DINTLV_B32, DIST_PACK_B32, bf16, fp16, broadcast, deinterleave -->
## §3 LoadDist / StoreDist

```cpp
// 从 GM 加载到 RegTensor
LoadDist(regX, gmAddr, loadParams);

// 从 RegTensor 写回 GM
StoreDist(gmAddr, regY, storeParams);

// 加载 Trait（常用常量）
LoadDist::DIST_UNPACK_B16    // 解包 bf16/fp16 到 fp32
LoadDist::DIST_NORM           // 正常加载（fp32）
LoadDist::DIST_BRC_B32        // 广播加载（单元素 broadcast 至全寄存器）
LoadDist::DIST_DINTLV_B32     // deinterleave 加载（奇偶交叉分离）
LoadDist::DIST_FIRST_ELEMENT_B32  // 仅加载/存储第一个元素
StoreDist::DIST_PACK_B32      // 打包存储（fp32→fp16/bf16）
StoreDist::DIST_FIRST_ELEMENT_B32 // 仅写入第一个元素
```

---

<!-- @keywords: CastTrait, Cast, RegLayout, SatMode, MaskMergeMode, RoundMode, CAST_RINT, CAST_B16_TO_B32, CAST_B32_TO_B16, fp16, bf16, fp32, 精度转换 -->
## §4 CastTrait 定义

```cpp
// 精度转换 Trait（控制 Cast 行为）
CastTrait castTrait;
castTrait.RegLayout = RegLayout::NORMAL;
castTrait.SatMode = SatMode::NONE;
castTrait.MaskMergeMode = MaskMergeMode::NONE;
castTrait.RoundMode = RoundMode::CAST_RINT;
```

常用 Cast constexpr Trait（从 arch35 算子代码提取）：

```cpp
// ======== Style A: 简单 activation（elu, leaky_relu, celu_v2）========
// 来源: ops-nn/activation/elu, leaky_relu, celu_v2
static constexpr CastTrait CAST_B16_TO_B32 = {
    RegLayout::NORMAL, SatMode::NONE, MaskMergeMode::NONE, RoundMode::UNKNOWN
};
static constexpr CastTrait CAST_B32_TO_B16 = {
    RegLayout::NORMAL, SatMode::NONE, MaskMergeMode::NONE, RoundMode::CAST_RINT
};

// ======== Style B: norm/reduce/optim（bias_add_grad, hard_shrink 等 20+ 算子）========
// 来源: ops-math/math/bias_add_grad, ops-nn/activation/hard_shrink 等
static constexpr CastTrait CAST_B16_TO_B32 = {
    RegLayout::ZERO, SatMode::UNKNOWN, MaskMergeMode::ZEROING, RoundMode::UNKNOWN
};
static constexpr CastTrait CAST_B32_TO_B16 = {
    RegLayout::ZERO, SatMode::NO_SAT, MaskMergeMode::ZEROING, RoundMode::CAST_RINT
};

// 选择规则:
// - 简单 activation 类   → Style A（RegLayout::NORMAL, MaskMergeMode::NONE）
// - norm/reduce/optim 类 → Style B（RegLayout::ZERO, MaskMergeMode::ZEROING）
// - 不确定时查参考算子同类实现
```

---

<!-- @keywords: VL, GetVRegSize, 向量寄存器长度, fp32, fp16, half, 寄存器宽度, 元素数量 -->
## §5 VL 常量

```cpp
// 获取向量寄存器长度（元素数）
uint32_t vl = GetVRegSize<float>();   // fp32: 8
uint32_t vl = GetVRegSize<half>();    // fp16: 16
```

---

<!-- @keywords: MicroAPI白名单, Abs, Exp, Ln, Relu, Sqrt, Rsqrt, Reciprocal, Sigmoid, Tanh, LeakyRelu, Add, Sub, Mul, Div, Max, Min, Adds, Muls, Cast, Arange, Duplicate, ReduceSum, DataCopy, LoadDist, StoreDist, SetCtrlSpr, GetCtrlSpr, 幻觉函数 -->
## §6 MicroAPI 函数白名单

> 此白名单针对 MicroAPI 命名空间（regbase/arch35 Kernel 侧 `__VEC_SCOPE__` 内）。
>
> **关键区分**：`api_whitelist.md`（§A）中列出的更多 API（如 `CreateVecIndex`, `Gather`）可能**仅有 LocalTensor 版本**，不能在 `__VEC_SCOPE__` 内操作 RegTensor。在 `__VEC_SCOPE__` 内使用任何不在下表中的 API 前，**必须先搜索 ops-\* 仓库的 arch35/regbase 代码确认实际用法**。

**不在此表中的函数均为 LLM 幻觉，不可使用。**

| 类别 | 函数 | 签名 |
|------|------|------|
| 一元 | `Abs` | `Abs(dst, src)` |
| 一元 | `Exp` | `Exp(dst, src)` |
| 一元 | `Ln` | `Ln(dst, src)` |
| 一元 | `Relu` | `Relu(dst, src)` |
| 一元 | `Sqrt` | `Sqrt(dst, src)` |
| 一元 | `Rsqrt` | `Rsqrt(dst, src)` |
| 一元 | `Reciprocal` | `Reciprocal(dst, src)` |
| 一元 | `Sigmoid` | `Sigmoid(dst, src)` |
| 一元 | `Tanh` | `Tanh(dst, src)` |
| 一元 | `LeakyRelu` | `LeakyRelu(dst, src, negativeSlope, mask)` — 带 slope 参数和 mask |
| 二元 | `Add` | `Add(dst, src0, src1)` |
| 二元 | `Sub` | `Sub(dst, src0, src1)` |
| 二元 | `Mul` | `Mul(dst, src0, src1)` |
| 二元 | `Div` / `Divs` | `Div(dst, src0, src1)` / `Divs(dst, src, scalar)` |
| 二元 | `Max` | `Max(dst, src0, src1)` / `Max(dst, src0, src1, mask)` |
| 二元 | `Min` | `Min(dst, src0, src1)` |
| 三元（扩展） | `Div<T, &mode>` | `Div<float, &divMode>(dst, src0, src1, mask)` — 带 DivSpecificMode |
| 三元（扩展） | `Exp<&mode>` | `Exp<float, &expMode>(dst, src, mask)` — 带 ExpSpecificMode |
| 标量 | `Adds` | `Adds(dst, src, scalar)` |
| 标量 | `Muls` | `Muls(dst, src, scalar)` |
| 标量 | `Muls<mask>` | `Muls(dst, src, scalar, mask)` — 带 mask 版本 |
| 比较 | `Compare` | `Compare(cmpResult, src0, src1)` |
| 选择 | `Select` | `Select(dst, maskGt, src0, src1, mask)` |
| 掩码 | `CreateMask` | `CreateMask(maskReg, count)` |
| 掩码 | `UpdateMask<T>` | `MaskReg m = UpdateMask<float>(sreg)` — sreg 为 uint32_t 元素计数 |
| 掩码 | `UpdateMask<T, RegTraitNumOne>` | `MaskReg m = UpdateMask<float, RegTraitNumOne>(sreg)` — 单寄存器宽度 |
| 类型转换 | `Cast<DstT, SrcT, Trait>` | `Cast(dst, src)` / `Cast(dst, src, mask)` — 需 dst/src 类型不同 |
| 索引 | `Arange` | `Arange(dst, startVal)` — 填充 `[startVal, startVal+1, ..., startVal+VL-1]` |
| 填充 | `Duplicate` | `Duplicate(dst, scalar)` / `Duplicate(dst, scalar, mask)` — 全元素填充同一标量值 |
| 归约 | `ReduceSum` | `ReduceSum(dstReg, srcReg, mask)` — 将 srcReg 中所有有效元素求和写入 dstReg |
| 数据传输 | `DataCopy<T>` | `DataCopy(regDst, ubAddr)` / `DataCopy(ubAddr, regSrc, mask)` — Reg<->UB |
| 数据传输 | `DataCopy<T, LoadDist>` | `DataCopy<float, LoadDist::DIST_UNPACK_B16>(regDst, ubAddr)` |
| 数据传输 | `DataCopy<T, StoreDist>` | `DataCopy<T, StoreDist::DIST_PACK_B32>(ubAddr, regSrc, mask)` |
| 数据传输 | `DataCopyGather` | `DataCopyGather(regDst, ubAddr, regIdx, mask)` — 源**必须是 UB 地址**，不能是 RegTensor |
| 数据传输 | `DataCopyUnAlignPre` | `DataCopyUnAlignPre(u, addr)` — 非对齐读前置，见 §7.2 |
| 数据传输 | `DataCopyUnAlign<T, Post>` | 非对齐读/写主体，见 §7.2 |
| 数据传输 | `DataCopyUnAlignPost` | `DataCopyUnAlignPost(addr, u, commit)` — 非对齐写提交，见 §7.2 |
| 数据传输 | `LoadDist` | `LoadDist(regDst, gmAddr, params)` — GM->Reg |
| 数据传输 | `StoreDist` | `StoreDist(gmAddr, regSrc, params)` — Reg->GM |
| 打包 | `Pack` | `Pack((RegTensor<uint16_t>&)dst, (RegTensor<uint32_t>&)src)` — 32->16 位打包 |
| 内存屏障 | `LocalMemBar<MemType, MemType>` | `LocalMemBar<MemType::VEC_STORE, MemType::VEC_LOAD>()` — 见 §7.3 |
| 控制寄存器 | `SetCtrlSpr<ID, ID>` | `SetCtrlSpr<60, 60>(value)` — 写 SPR，需条件编译保护，见 §SPR |
| 控制寄存器 | `GetCtrlSpr<ID, ID>` | `int64_t v = GetCtrlSpr<60, 60>()` — 读 SPR，见 §SPR |
| 特殊寄存器 | `GetSpr<AR>` | `GetSpr<SpecialPurposeReg::AR>()` — 读 AR 寄存器，见 §7.5 |
| 特殊寄存器 | `ClearSpr<AR>` | `ClearSpr<SpecialPurposeReg::AR>()` — 清零 AR 寄存器，见 §7.5 |

---

<!-- @keywords: DataCopyUnAlignPre, DataCopyUnAlignPost, DataCopyUnAlign, UnalignReg, DivSpecificMode, ExpSpecificMode, MulAddDst, PairReduceSum, LocalMemBar, RegTraitNumOne, RegTraitNumTwo, GetSpr, ClearSpr, IsSameType, NumericLimits, 非对齐访问, 内存屏障 -->
## §7 新增 API（补全）

### §7.1 UnalignReg + DataCopyUnAlignPre/Post

**用途**：访问**非向量对齐**（非 32 字节对齐）的本地内存地址时使用。适用于 NHWC 格式下逐通道读写、stride 不规则的场景（max_pool_v3、pool_3d、max_pool3d_with_argmax_v2 等均使用）。

```cpp
// 签名
struct MicroAPI::UnalignReg { ... };  // 不透明类型，持有非对齐状态

// 非对齐读（Load from local mem -> RegTensor）
// 步骤1：准备（只在读方向需要）
void MicroAPI::DataCopyUnAlignPre(UnalignReg& u, const __local_mem__ T* addr);
// 步骤2：执行拷贝
void MicroAPI::DataCopyUnAlign(RegTensor<T>& dst, UnalignReg& u,
                                const __local_mem__ T* addr, uint32_t num);

// 非对齐写（RegTensor -> local mem）
// 步骤1：执行拷贝（写方向不需要 Pre）
void MicroAPI::DataCopyUnAlign(__local_mem__ T* dst, RegTensor<T>& src,
                                UnalignReg& u, uint32_t num);
// 步骤2：提交（commit=0 表示更新地址，commit=1 表示最后一次写入并刷新）
void MicroAPI::DataCopyUnAlignPost(__local_mem__ T* addr, UnalignReg& u,
                                    int commit = 0);

// 带 PostLiteral 的变体（ops-transformer regbase 使用）
// MicroAPI::PostLiteral::POST_MODE_UPDATE — 更新 unalign 状态
void MicroAPI::DataCopyUnAlign<T, MicroAPI::PostLiteral::POST_MODE_UPDATE>(
    __local_mem__ T* dst, RegTensor<T>& src, UnalignReg& u, uint32_t num);
```

**读示例**（来源：`{workspace_root}/ops-nn/pooling/max_pool_v3/op_kernel/arch35/max_pool_v3_common.h`）：

```cpp
MicroAPI::UnalignReg u0;
auto srcAddr = (__local_mem__ T*)(input) + offset;
MicroAPI::DataCopyUnAlignPre(u0, srcAddr);          // 读前置
MicroAPI::DataCopyUnAlign(dst, u0, srcAddr, 1);     // 读1个元素
```

**写示例**（来源：`{workspace_root}/ops-nn/pooling/pool_3d_common/op_kernel/arch35/pool_3d_ncdhw_big_kernel.h`）：

```cpp
MicroAPI::UnalignReg u0, u1;
MicroAPI::RegTensor<T> res;
// 先读（带 Pre）
MicroAPI::DataCopyUnAlignPre(u0, srcAddr);
MicroAPI::DataCopyUnAlign(res, u0, srcAddr, ONE);
// 再写（无需 Pre）
MicroAPI::DataCopyUnAlign(dstAddr, res, u1, ONE);
MicroAPI::DataCopyUnAlignPost(dstAddr, u1, 0);      // commit=0，更新地址
```

**POST_MODE_UPDATE 示例**（来源：`{workspace_root}/ops-transformer/moe/moe_gating_top_k/op_kernel/arch35/moe_gating_top_k_regbase.h`）：

```cpp
MicroAPI::DataCopyUnAlign<float, MicroAPI::PostLiteral::POST_MODE_UPDATE>(
    outputAddr, vreg2, u0, 1);
```

---

### §7.2 DivSpecificMode

**用途**：为 `Div` 指令提供 mask 合并模式和溢出行为控制，常见于量化算子（quantize_per_channel 等）。

```cpp
// 签名
struct MicroAPI::DivSpecificMode {
    MicroAPI::MaskMergeMode maskMergeMode;  // 例如 MaskMergeMode::ZEROING
    bool                    overflowSat;     // false = 不饱和（产生 INF）
};

// 使用
template <typename T, const DivSpecificMode* mode>
void MicroAPI::Div(RegTensor<T>& dst, RegTensor<T>& src0,
                   RegTensor<T>& src1, MaskReg mask);
```

**示例**（来源：`{workspace_root}/ops-nn/quant/quantize/op_kernel/arch35/quantize_per_channel_no_offset_regbase.h`）：

```cpp
static constexpr AscendC::MicroAPI::DivSpecificMode divMode = {
    AscendC::MicroAPI::MaskMergeMode::ZEROING, false};
AscendC::MicroAPI::Div<float, &divMode>(vregFloatY, vregFloatX, vregFloatS, mask);
```

---

### §7.3 ExpSpecificMode

**用途**：为 `Exp` 指令提供精度模式和 FTZ（flush-to-zero）控制，Transformer 系算子（attention_update）使用。

```cpp
// 签名
struct MicroAPI::ExpSpecificMode {
    MicroAPI::MaskMergeMode maskMergeMode;  // 例如 MaskMergeMode::ZEROING
    AscendC::ExpAlgo        algo;           // 例如 ExpAlgo::PRECISION_1ULP_FTZ_FALSE
};

// 使用
template <typename T, const ExpSpecificMode* mode>
void MicroAPI::Exp(RegTensor<T>& dst, RegTensor<T>& src, MaskReg mask);

// ExpAlgo 枚举（已观察到）
AscendC::ExpAlgo::PRECISION_1ULP_FTZ_FALSE  // 1 ULP 精度，不 flush-to-zero
```

**示例**（来源：`{workspace_root}/ops-transformer/attention/attention_update/op_kernel/arch35/attention_update_with_lse_regbase.h`）：

```cpp
static constexpr AscendC::MicroAPI::ExpSpecificMode mode = {
    AscendC::MicroAPI::MaskMergeMode::ZEROING,
    AscendC::ExpAlgo::PRECISION_1ULP_FTZ_FALSE};
// ...
AscendC::MicroAPI::Exp<float, &mode>(dst, src, mask);
```

---

### §7.4 MulAddDst

**用途**：`dst += src0 * src1`，即原地乘加（multiply-add into destination）。常见于 MSD（多尺度量化）场景下累加多组 scale x activation 的结果。

注意：`MulAddDst` 是 `AscendC::MulAddDst`（不在 `MicroAPI::` 命名空间），用于 **LocalTensor**（UB 侧），不需要 `__VEC_SCOPE__`。

```cpp
// 签名（两种重载）
template <typename T_dst, typename T_src, bool broadcastSrc1 = false>
void AscendC::MulAddDst(
    LocalTensor<T_dst>& dst,
    LocalTensor<T_src>& src0,
    LocalTensor<T_src>& src1,
    uint64_t mask,
    uint32_t repeatTimes,
    const RepeatParams& repeatParams);

// 简化版（无模板，自动推断）
void AscendC::MulAddDst(
    LocalTensor<float>& dst,
    LocalTensor<float>& src0,
    LocalTensor<float>& src1,
    uint64_t mask,
    uint32_t repeatTimes,
    const RepeatParams& repeatParams);
```

**示例一**（来源：`{workspace_root}/ops-nn/matmul/weight_quant_batch_matmul_v2/op_kernel/weight_quant_batch_matmul_v2_msd_split_k.h`）：

```cpp
AscendC::MulAddDst<float, float, false>(
    cF32Tensor_[idxM * tiling_->taskSingleCoreNSize],
    aSumComputeOffsetTensor_[sumOffset],
    scaleOffsetProductTensor_[scaleOffset],
    FP32_MAX_MASK_SIZE, repeatTimes, repeatParams);
```

**示例二**（来源：`{workspace_root}/ops-transformer/posembedding/norm_rope_concat/op_kernel/norm_rope_concat_base.h`）：

```cpp
// dst[0:totalRopeDim] += src0[totalRopeDim:2*totalRopeDim] * sin_
MulAddDst(x, x[totalRopeDim_], sin_, totalRopeDim_);
```

---

### §7.5 PairReduceSum

**用途**：将相邻两个元素求和归约为一个元素（类似 SIMD pair-wise reduction）。常用于 MoE gating top-k、scale 聚合等场景，可在 `MicroAPI::` 命名空间（regbase）或 `AscendC::` 命名空间（LocalTensor）下使用。

```cpp
// RegBase 版本（在 __VEC_SCOPE__ 内使用 MicroAPI::PairReduceSum）
void MicroAPI::PairReduceSum(RegTensor<T>& dst, RegTensor<T>& src, MaskReg mask);

// LocalTensor 版本（UB 侧，带 repeat 参数）
template <typename T>
void AscendC::PairReduceSum(
    LocalTensor<T>& dst,
    LocalTensor<T>& src,
    uint32_t repeatTimes,
    uint64_t mask,
    uint8_t dstRepStride,
    uint8_t src0RepStride,
    uint8_t blkStride);
```

**示例一（regbase MicroAPI 版本）**（来源：`{workspace_root}/ops-transformer/moe/moe_gating_top_k/op_kernel/arch35/moe_gating_top_k_regbase.h`）：

```cpp
MicroAPI::DataCopy<float, MicroAPI::LoadDist::DIST_DINTLV_B32>(
    vreg0, vreg1, inputAddr + i * perGroupExpertCountAlign0 * 2);
MicroAPI::PairReduceSum(vreg2, vreg0, preg0);
MicroAPI::DataCopyUnAlign<float, MicroAPI::PostLiteral::POST_MODE_UPDATE>(
    outputAddr, vreg2, u0, 1);
```

**示例二（LocalTensor 版本）**（来源：`{workspace_root}/ops-transformer/moe/moe_gating_top_k/op_kernel/moe_gating_top_k_generalized.h`）：

```cpp
// 计算每个组前两个数的和
PairReduceSum(topValueInGroupTensor, valueSelectedFromGroupTensor,
              Ceil(groupCount_ * sizeof(float) * 2, REPEAT_BYTES),
              REPEAT_BYTES / sizeof(float), 1, 1, CONSTANT_EIGHT);
```

**示例三（LocalTensor 版本）**（来源：`{workspace_root}/ops-transformer/gmm/grouped_matmul/op_kernel/grouped_matmul_antiquant_a8w4_msd_new.h`）：

```cpp
AscendC::PairReduceSum<float>(
    scaleInUb2.ReinterpretCast<float>(),
    scaleInUb2.ReinterpretCast<float>(),
    repeatCast, maskCast, 1, 1, 8);
```

---

### §7.6 LocalMemBar\<MemType, MemType\>

**用途**：在同一核内的内存操作之间插入屏障，防止读写乱序。常见于 regbase 代码中将写入 UB 后紧接着从同一地址读回时使用（类似 store-load fence）。

```cpp
// 签名（MicroAPI 命名空间内和不带命名空间版本均存在）
template <MicroAPI::MemType Write, MicroAPI::MemType Read>
void MicroAPI::LocalMemBar();

// 常用枚举
MicroAPI::MemType::VEC_STORE   // vector store 操作
MicroAPI::MemType::VEC_LOAD    // vector load 操作
```

**示例一**（来源：`{workspace_root}/ops-nn/norm/add_rms_norm_mxfp8_quant/op_kernel/arch35/add_rms_norm_mxfp8_quant_regbase_full_load.h`）：

```cpp
// 存储完成后屏障，确保后续 load 能看到最新写入
LocalMemBar<MemType::VEC_STORE, MemType::VEC_LOAD>();
for (uint16_t i = 0; i < mergeRepeats; ++i) {
    pregLoop = UpdateMask<float>(mergeSreg);
    DataCopy(mainA, binAddAddr + (i * 2 + 0) * V_LENGTH);
    DataCopy(mainB, binAddAddr + (i * 2 + 1) * V_LENGTH);
    Add(mainA, mainA, mainB, pregLoop);
}
```

**示例二**（来源：`{workspace_root}/ops-nn/pooling/max_pool_v3/op_kernel/arch35/max_pool_v3_nhwc_big_kernel.h`）：

```cpp
MicroAPI::LocalMemBar<MicroAPI::MemType::VEC_STORE, MicroAPI::MemType::VEC_LOAD>();
AscendC::MicroAPI::DataCopyUnAlignPre(u0, curSrcAddr);
AscendC::MicroAPI::DataCopyUnAlign(lastRes, u0, curSrcAddr, num);
```

**示例三**（来源：`{workspace_root}/ops-transformer/moe/moe_finalize_routing_v2_grad/op_kernel/arch35/moe_finalize_routing_v2_grad_regbase.h`）：

```cpp
MicroAPI::LocalMemBar<MicroAPI::MemType::VEC_STORE, MicroAPI::MemType::VEC_LOAD>();
```

---

### §7.7 RegTraitNumOne / RegTraitNumTwo

**用途**：`RegTensor` 的第二个模板参数，控制寄存器宽度（占用寄存器数量）。`RegTraitNumOne` 表示单寄存器（8 x fp32 = 一个向量寄存器宽度），`RegTraitNumTwo` 表示双寄存器（适合 int64_t 或需要两倍宽度的类型）。

```cpp
// 签名
template <typename T, typename RegTrait = RegTraitDefault>
struct MicroAPI::RegTensor { ... };

// 枚举值
MicroAPI::RegTraitNumOne  // 单宽度（默认，等同于 RegTraitDefault）
MicroAPI::RegTraitNumTwo  // 双宽度（适合 int64_t 或双精度中间值）
```

**示例一（RegTraitNumOne — 精确控制 UpdateMask 掩码范围）**（来源：`{workspace_root}/ops-transformer/attention/attention_update/op_kernel/arch35/attention_update_with_lse_regbase.h`）：

```cpp
AscendC::MicroAPI::RegTensor<float, MicroAPI::RegTraitNumOne> denominator;
// UpdateMask 指定单寄存器宽度
preg1 = AscendC::MicroAPI::UpdateMask<float, MicroAPI::RegTraitNumOne>(sreg);
AscendC::MicroAPI::Duplicate(vreg4, 0, preg1);
```

**示例二（RegTraitNumTwo — 双宽度寄存器 for int64_t）**（来源：`{workspace_root}/ops-nn/pooling/max_pool_grad_with_argmax_common/op_kernel/max_pool_grad_with_argmax_nhwc_kernel_common.h`）：

```cpp
// T2 = int64_t，用双宽度寄存器承载
AscendC::MicroAPI::RegTensor<T2, AscendC::MicroAPI::RegTraitNumTwo> argmaxRegTwo;
AscendC::MicroAPI::DataCopy(argmaxRegTwo, argmaxAddr + argmaxOffset);
argmaxReg = (AscendC::MicroAPI::RegTensor<T3>&)argmaxRegTwo.reg[0];
```

**示例三（RegTraitNumTwo — UpdateMask 用于双宽度）**（来源：`{workspace_root}/ops-nn/pooling/max_pool_grad_with_argmax_common/op_kernel/max_pool_grad_with_argmax_base_common.h`）：

```cpp
reg = AscendC::MicroAPI::UpdateMask<T2, AscendC::MicroAPI::RegTraitNumTwo>(maskCount);
```

---

### §7.8 GetSpr\<SpecialPurposeReg::AR\> / ClearSpr\<SpecialPurposeReg::AR\>

**用途**：访问硬件 AR（Address Register / Accumulation Register）。用于 scatter/index_add 类算子中统计唯一索引数量——利用硬件原子计数机制，`ClearSpr` 清零，执行若干次 scatter 操作后，`GetSpr` 读取计数结果。

```cpp
// 签名（MicroAPI 命名空间内）
template <AscendC::SpecialPurposeReg SPR>
void MicroAPI::ClearSpr();

template <AscendC::SpecialPurposeReg SPR>
uint64_t MicroAPI::GetSpr();

// 枚举
AscendC::SpecialPurposeReg::AR   // Address Register（硬件地址/计数寄存器）
```

**示例**（来源：`{workspace_root}/ops-nn/index/inplace_index_add/op_kernel/arch35/inplace_index_add_determinstic.h`）：

```cpp
AscendC::MicroAPI::ClearSpr<AscendC::SpecialPurposeReg::AR>();  // 清零计数

for (uint16_t i = 0; i < loopCnt; ++i) {
    AscendC::MicroAPI::Arange(orderReg, i * vfLen);
    maskReg = AscendC::MicroAPI::UpdateMask<IDX_T>(counter);
    // ... scatter 类操作，硬件自动累计写入次数 ...
}

// 读取唯一 ID 数量（结果以字节数表示，除以 sizeof(int32_t) 再减 1 得到元素数）
uniqueIdNum_ = ((AscendC::MicroAPI::GetSpr<AscendC::SpecialPurposeReg::AR>())
                 / sizeof(int32_t)) - 1;
```

**示例二**（来源：`{workspace_root}/ops-nn/index/scatter_add/op_kernel/arch35/scatter_add_deterministic.h`）：

```cpp
AscendC::MicroAPI::ClearSpr<AscendC::SpecialPurposeReg::AR>();
// ... 循环 scatter ...
uniqueIdNum_ = ((AscendC::MicroAPI::GetSpr<AscendC::SpecialPurposeReg::AR>())
                 / sizeof(int32_t)) - 1;
```

---

### §7.9 IsSameType\<T1, T2\>

**用途**：编译期类型比较，用于 `if constexpr` 分支。等价于 `std::is_same_v<T1, T2>`，但使用 AscendC 命名空间，兼容 CCE 编译器。

```cpp
// 签名
template <typename T1, typename T2>
struct AscendC::IsSameType {
    static constexpr bool value;
};
// 用法：IsSameType<T, float>::value
```

**示例一（dtype 分支）**（来源：`{workspace_root}/ops-nn/activation/elu/op_kernel/arch35/elu_regbase.h`）：

```cpp
if constexpr (!IsSameType<T, float>::value) {
    // fp16/bf16 路径：先 unpack 到 fp32
    DataCopy<T, LoadDist::DIST_UNPACK_B16>(vregT, inAddr + i * VL);
    Cast<float, T, CAST_B16_TO_B32>(vregIn, vregT, maskFinal);
} else {
    // fp32 路径：直接 load
    DataCopy<float>(vregIn, inAddr + i * VL);
}
```

**示例二（双 dtype 检查）**（来源：`{workspace_root}/ops-nn/activation/log_softmax_v2/op_kernel/arch35/log_softmax_v2_base.h`）：

```cpp
if constexpr (IsSameType<T, half>::value || IsSameType<T, bfloat16_t>::value) {
    __VEC_SCOPE__ { ... }
}
```

**示例三（量化 dtype 检查）**（来源：`docs/knowledge/setctrlspr_guide.md`）：

```cpp
if constexpr (
    IsSameType<yDtype, hifloat8_t>::value ||
    IsSameType<yDtype, fp8_e5m2_t>::value  ||
    IsSameType<yDtype, fp8_e4m3fn_t>::value) {
    AscendC::SetCtrlSpr<FLOAT_OVERFLOW_MODE_CTRL, FLOAT_OVERFLOW_MODE_CTRL>(0);
}
```

---

### §7.10 NumericLimits\<T\>

**用途**：获取数值类型的边界值，常见于 max pooling、argmax 算子中初始化最大值。支持 fp16、float、bfloat16 等类型。

```cpp
// 签名（AscendC 命名空间）
template <typename T>
struct AscendC::NumericLimits {
    // 标量版本（SIMT 风格）
    static T Lowest();           // 最小有限值（最负值）
    static T NegativeInfinity(); // 负无穷（fp 类型专用）

    // Tensor 版本（在 UB 上填充）
    static void NegativeInfinity(LocalTensor<T>& dst, uint32_t rows);
};
```

**示例一（标量，max pooling 初始化）**（来源：`{workspace_root}/ops-nn/pooling/max_pool_with_argmax/op_kernel/arch35/max_pool_with_argmax_simt.h`）：

```cpp
VALUE_T maxVal = AscendC::NumericLimits<VALUE_T>::Lowest();
TYPE_T maxIdx = -1;
```

**示例二（标量，NegativeInfinity）**（来源：`{workspace_root}/ops-nn/pooling/adaptive_pool3d_common/op_kernel/arch35/adaptive_max_pool3d_simt.h`）：

```cpp
VALUE_T maxVal = AscendC::NumericLimits<VALUE_T>::NegativeInfinity();
```

**示例三（Tensor 填充版本）**（来源：`{workspace_root}/ops-nn/norm/add_layer_norm_quant/op_kernel/arch35/add_layer_norm_quant_empty_input_kernel.h`）：

```cpp
// 将 LocalTensor 的前 curRows 行填充为 -inf
AscendC::NumericLimits<float>::NegativeInfinity(dstAddr, curRows);
```

---

<!-- @keywords: SetCtrlSpr, GetCtrlSpr, SPR, FLOAT_OVERFLOW_MODE_CTRL, HALF_OVERFLOW_MODE_CTRL, SAT_POS, 饱和截断, 溢出模式, fp8, hifloat8_t, fp8_e5m2_t, fp8_e4m3fn_t, 量化, 条件编译, NPU_ARCH -->
## §SPR 控制寄存器（SetCtrlSpr / GetCtrlSpr）

> 完整内容合并自 `setctrlspr_guide.md`

### 概述

`SetCtrlSpr` 和 `GetCtrlSpr` 是 Ascend C 的**控制寄存器（SPR）读写接口**，用于在 kernel 执行期间修改硬件行为，如浮点溢出模式、饱和截断模式等。

**仅适用于 ascend950（arch35 / regbase 范式）**，需要用 `#if (__NPU_ARCH__ == 3101)` 条件编译保护。

### 函数签名

```cpp
// 写控制寄存器
template <int SPR_ID_VEC, int SPR_ID_CUBE>
void AscendC::SetCtrlSpr(int64_t value);

// 读控制寄存器
template <int SPR_ID_VEC, int SPR_ID_CUBE>
int64_t AscendC::GetCtrlSpr();
```

- `SPR_ID_VEC`：Vector 核的 SPR 位置
- `SPR_ID_CUBE`：Cube 核的 SPR 位置
- 通常两个参数取相同值

> **注意**：在 regbase 范式（arch35）中，部分算子直接使用 `SetCtrlSpr` 而不加 `AscendC::` 命名空间前缀。两种写法等价。

### 常用控制位

| 常量名 | 值 | 控制功能 | 典型场景 |
|--------|-----|---------|---------|
| `FLOAT_OVERFLOW_MODE_CTRL` | 60 | fp32 溢出模式（饱和/非饱和） | quant 类算子（fp8/fp4 量化） |
| `HALF_OVERFLOW_MODE_CTRL` | 48 | fp16 溢出模式 | pooling（adaptive_max_pool3d） |
| `SAT_POS` / `OVERFLOW_MODE_CTRL` | 60 | 饱和截断控制 | div, pow, floor_div, random, moe |

### 常量定义方式

```cpp
// 方式一：宏定义（quant 系列常用）
#define FLOAT_OVERFLOW_MODE_CTRL 60

// 方式二：constexpr（math 系列常用）
constexpr int8_t SAT_POS = 60;

// 方式三：直接使用字面量
SetCtrlSpr<60, 60>(0);
```

### 值含义

| 值 | 含义 |
|----|------|
| `0` | **关闭饱和** — 溢出时产生 INF/NaN，不截断 |
| `1` | **开启饱和** — 溢出时截断到类型最大/最小值 |

### 标准使用模式

#### 模式一：保存-修改-恢复（推荐）

适用于需要临时关闭饱和、计算完恢复的场景。**大多数 quant 算子使用此模式。**

```cpp
// 在 kernel 入口函数中
__global__ __aicore__ void my_kernel(GM_ADDR x, GM_ADDR y, GM_ADDR tiling) {
#if (__NPU_ARCH__ == 3101)
    // 1. 保存原始值
    int64_t oriOverflowMode = AscendC::GetCtrlSpr<FLOAT_OVERFLOW_MODE_CTRL,
                                                   FLOAT_OVERFLOW_MODE_CTRL>();
#endif

    // ... 初始化 pipe、op 对象 ...

#if (__NPU_ARCH__ == 3101)
    // 2. 恢复原始值
    AscendC::SetCtrlSpr<FLOAT_OVERFLOW_MODE_CTRL,
                         FLOAT_OVERFLOW_MODE_CTRL>(oriOverflowMode);
#endif
}
```

在 arch35 子文件中关闭饱和：

```cpp
// arch35/my_op_kernel.h
__aicore__ inline void MyOp::Process() {
    AscendC::SetCtrlSpr<FLOAT_OVERFLOW_MODE_CTRL, FLOAT_OVERFLOW_MODE_CTRL>(0);  // 关闭饱和
    // ... fp8/fp4 量化计算 ...
    // 恢复由外层 kernel 入口负责
}
```

#### 模式二：局部关闭-恢复

适用于在一个函数内完成设置和恢复的场景。**math 算子常用。**

```cpp
__aicore__ inline void CastOverFlow(LocalTensor<R>& dst, LocalTensor<T>& src,
                                     const uint32_t& count) {
#ifdef __CCE_AICORE__
    SetCtrlSpr<SAT_POS, SAT_POS>(0);  // 关闭饱和截断

    __VEC_SCOPE__ {
        // ... MicroAPI 计算 ...
    }

    SetCtrlSpr<SAT_POS, SAT_POS>(1);  // 恢复饱和截断
#endif
}
```

#### 模式三：Init 阶段设置

适用于整个算子生命周期都需要修改控制位的场景。

```cpp
__aicore__ inline void AdaptiveMaxPool3d::Init(...) {
    // ... 初始化 ...
    if constexpr (IsSameType<T, half>::value) {
        SetCtrlSpr<HALF_OVERFLOW_MODE_CTRL, HALF_OVERFLOW_MODE_CTRL>(1);  // 开启 fp16 饱和
    }
}
```

### 典型应用场景

#### 1. 量化算子（最常见）

fp8/fp4 量化需要关闭浮点饱和模式以正确处理溢出：

```
dynamic_quant, dynamic_quant_v2, dynamic_block_quant,
dynamic_mx_quant, dynamic_mx_quant_with_dual_axis,
dynamic_dual_level_mx_quant, grouped_dynamic_mx_quant,
grouped_dynamic_block_quant, quantize, ascend_quant_v2
```

**条件触发**：仅当输出 dtype 为 fp8 系列（hifloat8_t, fp8_e5m2_t, fp8_e4m3fn_t）时需要设置。

```cpp
template <typename yDtype>
__aicore__ inline void SetFloatOverflowModeForRegbase() {
#if (__NPU_ARCH__ == 3101)
    if constexpr (
        IsSameType<yDtype, hifloat8_t>::value ||
        IsSameType<yDtype, fp8_e5m2_t>::value ||
        IsSameType<yDtype, fp8_e4m3fn_t>::value) {
        AscendC::SetCtrlSpr<FLOAT_OVERFLOW_MODE_CTRL, FLOAT_OVERFLOW_MODE_CTRL>(0);
    }
#endif
}
```

#### 2. 数学算子

div、pow、floor_div 等在 Cast 操作时关闭饱和截断，避免 Cast 结果被意外截断：

```
div, pow, floor_div, math_floor_div
```

#### 3. 随机数算子

random_uniform_int_v2、random_common 在位操作构造浮点数时关闭饱和，避免中间结果被截断：

```
random_uniform_int_v2, random_common
```

#### 4. MOE / Transformer 算子

moe_distribute_dispatch_v2、moe_init_routing_v3、grouped_matmul_swiglu_quant_v2 中的量化子流程。

### 注意事项

1. **必须用条件编译保护**：`#if (__NPU_ARCH__ == 3101)` 或 `#ifdef __CCE_AICORE__`，910b 不支持此接口
2. **必须恢复原值**：不恢复会影响后续算子的计算行为
3. **恢复位置要正确**：保存在 kernel 入口，恢复在 kernel 出口（所有分支都要恢复）
4. **`FLOAT_OVERFLOW_MODE_CTRL` 和 `SAT_POS` 值相同（都是 60）**，只是命名约定不同
5. **`HALF_OVERFLOW_MODE_CTRL` 值为 48**，与上述不同，用于 fp16 溢出控制
6. **不要在 910b 代码中使用**：此接口属于 regbase/MicroAPI 编程模型

在 MicroAPI 白名单表中的对应条目：

| 控制寄存器 | `SetCtrlSpr` | `SetCtrlSpr<SPR_ID_VEC, SPR_ID_CUBE>(value)` — 写 SPR |
| 控制寄存器 | `GetCtrlSpr` | `int64_t v = GetCtrlSpr<SPR_ID_VEC, SPR_ID_CUBE>()` — 读 SPR |

---

<!-- @keywords: LLM幻觉, MicroAPI::Neg, MicroAPI::Sign, MicroAPI::Log, MicroAPI::Pow, AddrReg, CreateAddrReg, RegLayout::ZERO, RegLayout::ONE, 不存在函数, 正确替代, Ln, Muls -->
## §8 常见 LLM 幻觉函数

**不存在的函数，不可使用：**

| 幻觉函数 | 说明 | 正确替代 |
|----------|------|---------|
| `MicroAPI::Neg(dst, src)` | 不存在 | `Muls(dst, src, -1.0f)` |
| `MicroAPI::Sign(dst, src)` | 不存在 | 用 `Compare` + `Select` 组合实现 |
| `MicroAPI::Log(dst, src)` | 不存在 | 使用 `Ln(dst, src)` |
| `MicroAPI::Div(regA, regB, mask)` | Div 存在但签名不同 | 正确签名：`Div(dst, src0, src1)` 或 `Div<T, &mode>(dst, src0, src1, mask)` |
| `MicroAPI::Pow(dst, src, exp)` | 不存在 | 用 `Ln` + `Muls` + `Exp` 组合实现 |
| `MicroAPI::AddrReg` | 未在 ops-nn/ops-transformer arch35 代码中发现 | 若需要地址操作，使用 `__local_mem__ T* addr` 指针算术 |
| `MicroAPI::CreateAddrReg` | 未在 ops-nn/ops-transformer arch35 代码中发现 | 同上 |
| `MicroAPI::RegLayout::ZERO` | CastTrait 初始化中使用（Style B: norm/reduce） | `CastTrait{RegLayout::ZERO, ...}` |
| `MicroAPI::RegLayout::NORMAL` | CastTrait 初始化中使用（Style A: 简单 activation） | `CastTrait{RegLayout::NORMAL, ...}` |

> **搜索结论**：`RegLayout::ZERO` 和 `RegLayout::NORMAL` 已在 §4 Style A/B 中确认为已验证用法（来自 20+ 个 ops-nn 算子）。`AddrReg`、`CreateAddrReg`、`RegLayout::ONE` 在 ops-nn/ops-transformer 全库未找到 arch35 用法，不可盲目使用。

---

<!-- @keywords: regbase模板, _regbase.h, __VEC_SCOPE__, UpdateMask, IsSameType, DataCopy, Cast, SetCtrlSpr, LoadDist, StoreDist, DIST_UNPACK_B16, DIST_PACK_B32, 算子结构, 参考代码, arch35 -->
## §9 典型 regbase 算子结构（参考模板）

```cpp
// arch35/my_op_regbase.h
#pragma once
#include "kernel_operator.h"

namespace MyOp {

using namespace AscendC;
using namespace AscendC::MicroAPI;

constexpr uint32_t VL = 8;   // fp32 向量长度
constexpr int FLOAT_OVERFLOW_MODE_CTRL = 60;

template <typename T>
__aicore__ inline void ComputeKernel(
    __local_mem__ T* dstAddr,
    const __local_mem__ T* srcAddr,
    uint32_t count)
{
#ifdef __CCE_AICORE__
    // 可选：关闭饱和
    SetCtrlSpr<FLOAT_OVERFLOW_MODE_CTRL, FLOAT_OVERFLOW_MODE_CTRL>(0);

    uint32_t sreg = count;
    uint32_t loops = (count + VL - 1) / VL;

    __VEC_SCOPE__ {
        RegTensor<float> vregIn, vregOut;
        RegTensor<T> vregT;
        MaskReg preg;

        for (uint16_t i = 0; i < loops; ++i) {
            preg = UpdateMask<float>(sreg);

            if constexpr (!IsSameType<T, float>::value) {
                DataCopy<T, LoadDist::DIST_UNPACK_B16>(vregT, srcAddr + i * VL);
                Cast<float, T, CAST_B16_TO_B32>(vregIn, vregT, preg);
            } else {
                DataCopy<float>(vregIn, srcAddr + i * VL);
            }

            // ... 计算 ...
            Exp(vregOut, vregIn, preg);

            if constexpr (!IsSameType<T, float>::value) {
                Cast<T, float, CAST_B32_TO_B16>(vregT, vregOut, preg);
                DataCopy<T, StoreDist::DIST_PACK_B32>(dstAddr + i * VL, vregT, preg);
            } else {
                DataCopy(dstAddr + i * VL, vregOut, preg);
            }

            sreg = sreg > VL ? sreg - VL : 0;
        }
    }

    // 恢复饱和
    SetCtrlSpr<FLOAT_OVERFLOW_MODE_CTRL, FLOAT_OVERFLOW_MODE_CTRL>(1);
#endif
}

} // namespace MyOp
```
