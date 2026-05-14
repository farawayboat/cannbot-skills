# VF 化 / MicroAPI 实施模板（Ascend C arch35）

> 适用范围：arch35（ascend950 / DAV_3510）regbase 风格 kernel 中 Compute 路径的向量化实现。
> 目标：把标量级 Compute（`AscendC::Muls/Adds/Cast/...`）切到 `__VEC_SCOPE__` + `AscendC::MicroAPI::*` 的 VF（vector function）形态，对齐 quantize / dynamic_quant 等 arch35 算子的实现套路。
> 主要参考：`ops-nn/quant/quantize/op_kernel/arch35/quantize_per_channel_regbase.h:183-410`（最完整 VF Compute 样例）；`ops-nn/quant/quantize/op_kernel/arch35/quantize.h`（CastTrait 集中范式）。

---

## 0. 何时必须 VF 化

| 触发场景 | 必须切 VF |
|---|---|
| 算子目标平台含 ascend950（arch35 / DAV_3510） | ✅ |
| Compute 路径以 element-wise 向量算术为主（quant/dequant、fake-quant、激活、归一化前段） | ✅ |
| 算子需要进性能优化路径，对齐 quantize / dynamic_quant 现网套路 | ✅ |

**不必切 VF**：算子主体在矩阵单元（Cube）、或 Compute 路径就一两条 DataCopy + reduce、收益不明显。

---

## 1. VF Compute 函数骨架（**可粘贴模板**）

```cpp
__aicore__ inline void Compute(int64_t calCount)
{
    // 1) 拿 LocalTensor + Alloc 输出
    LocalTensor<T>       xLocal    = inQueueX_.DeQue<T>();
    LocalTensor<T>       yLocal    = outQueueY_.AllocTensor<T>();
    LocalTensor<uint8_t> maskLocal = outQueueMask_.AllocTensor<uint8_t>();

    // 2) 拿原始 UB 指针（MicroAPI::DataCopy 需要 __local_mem__ 裸指针）
    __local_mem__ T*       xAddr = (__local_mem__ T*)xLocal.GetPhyAddr();
    __local_mem__ T*       yAddr = (__local_mem__ T*)yLocal.GetPhyAddr();
    __local_mem__ uint8_t* mAddr = (__local_mem__ uint8_t*)maskLocal.GetPhyAddr();

    // 3) VL = 向量寄存器一次能装下的元素数（以 fp32 为基准）
    const uint16_t VL        = AscendC::VECTOR_REG_WIDTH / sizeof(float);
    const uint16_t vfLoopNum = static_cast<uint16_t>((calCount + VL - 1) / VL);

    // 4) host 端先把标量算好（per-tensor 优化点：scale/zp/qmin/qmax 一次性 cache）
    const float invScale = 1.0f / scaleValFp32_;
    const float qMinF    = static_cast<float>(quantMin_);
    const float qMaxF    = static_cast<float>(quantMax_);
    const float negZp    = -zpValFp32_;

    __VEC_SCOPE__
    {
        // 5) 声明寄存器
        AscendC::MicroAPI::RegTensor<float>   vregX, vregF, vregQ, vregY, vregMaskF;
        AscendC::MicroAPI::RegTensor<float>   vregOne, vregZero;
        AscendC::MicroAPI::RegTensor<int32_t> vregInt;
        AscendC::MicroAPI::RegTensor<int16_t> vregInt16;
        AscendC::MicroAPI::RegTensor<half>    vregHalf;
        AscendC::MicroAPI::RegTensor<uint8_t> vregU8;

        AscendC::MicroAPI::MaskReg mask, maskGe, maskLe;

        // 6) 常量 vreg 预填（用于 Select 的 true/false 分支）
        AscendC::MicroAPI::Duplicate(vregOne,  1.0f);
        AscendC::MicroAPI::Duplicate(vregZero, 0.0f);

        // 7) VF 主循环
        uint32_t count = static_cast<uint32_t>(calCount);
        for (uint16_t i = 0; i < vfLoopNum; ++i) {
            mask = AscendC::MicroAPI::UpdateMask<float>(count);  // 自动递减 count

            // Load
            AscendC::MicroAPI::DataCopy<float, AscendC::MicroAPI::LoadDist::DIST_NORM>(
                vregX, xAddr + i * VL);

            // ... compute ...

            // Store
            AscendC::MicroAPI::DataCopy<float, AscendC::MicroAPI::StoreDist::DIST_NORM>(
                yAddr + i * VL, vregY, mask);
        }
    }

    outQueueY_.EnQue<T>(yLocal);
    outQueueMask_.EnQue<uint8_t>(maskLocal);
    inQueueX_.FreeTensor(xLocal);
}
```

---

## 2. 核心 API 速查表（仅 arch35 / Ascend 950）

### 2.1 寄存器与 mask

| API | 用途 |
|---|---|
| `AscendC::MicroAPI::RegTensor<T>` | 声明向量寄存器（**不占 UB**） |
| `AscendC::MicroAPI::MaskReg` | 谓词寄存器；保存 Compare 结果 / VF 循环活元素掩码 |
| `MicroAPI::CreateMask<T>()` | 全 1 mask（计算 buffer 大小 = VL 时使用） |
| `MicroAPI::UpdateMask<T>(count)` | 按剩余 count 生成 mask 并把 count 减去当步处理量；**主循环每步必调** |
| `MicroAPI::Duplicate(vreg, scalar)` | 标量填充寄存器（用于 Select 的 true/false 操作数） |

### 2.2 数据搬运（UB ↔ 寄存器）

| API + 模板参 | 适用 dtype |
|---|---|
| `DataCopy<float, LoadDist::DIST_NORM>(vreg, addr)` | fp32 顺序加载 |
| `DataCopy<half, LoadDist::DIST_UNPACK_B16>(vreg, addr)` | fp16 / bf16 加载（编解码 16-bit pack） |
| `DataCopy<int8_t, LoadDist::DIST_UNPACK4_B8>(vreg, addr)` | int8 / uint8 加载 |
| `DataCopy<int32_t, LoadDist::DIST_NORM>(vreg, addr)` | int32 |
| `DataCopy<float, StoreDist::DIST_NORM>(addr, vreg, mask)` | fp32 顺序存储 |
| `DataCopy<uint8_t, StoreDist::DIST_PACK4_B32>(addr, vreg, mask)` | uint8（mask 输出常用） |
| `DataCopy<int8_t, StoreDist::DIST_PACK4_B32>(addr, vreg, mask)` | int8 落 GM |

> 入参顺序：**Load 是 (dst_vreg, src_addr)；Store 是 (dst_addr, src_vreg, mask)**。地址形式：`baseAddr + i * VL`。

### 2.3 算术

| API | 等价标量 API |
|---|---|
| `Muls(dst, src, scalar, mask)` | `AscendC::Muls` |
| `Adds(dst, src, scalar, mask)` | `AscendC::Adds` |
| `Mul(dst, src1, src2, mask)` | `AscendC::Mul` |
| `Add<T, MaskMergeMode::ZEROING>(dst, src1, src2, mask)` | `AscendC::Add` |
| `Sub(dst, src1, src2, mask)` | `AscendC::Sub`（量化族里常用 `Adds(neg_zp)` 等价替换） |
| `Div<float, &divMode>(dst, src1, src2, mask)` | `AscendC::Div`，`divMode = {MaskMergeMode::ZEROING, false}` |
| `Maxs(dst, src, scalar, mask)` | `AscendC::Maxs`（clamp 下界） |
| `Mins(dst, src, scalar, mask)` | `AscendC::Mins`（clamp 上界） |
| `Max(dst, src1, src2, mask)` / `Min(dst, src1, src2, mask)` | 张量版 |

### 2.4 比较与选择

| API | 用途 |
|---|---|
| `Compare<int32_t, CMPMODE::GE/LE/LT/GT/EQ/NE>(maskOut, src1, src2, mask)` | 张量比较，输出 MaskReg |
| `CompareScalar<float, CMPMODE::GE/LE/...>(maskOut, src, scalar, mask)` | 与标量比较（fake-quant mask 主用） |
| `Select(dst, trueSrc, falseSrc, maskCond)` | 按 mask 选；用于 `mask?1:0`、AND 合并、bypass |

### 2.5 Cast（必须先声明 CastTrait）

| API | 用途 |
|---|---|
| `Cast<DstT, SrcT, TRAIT>(dstVreg, srcVreg, mask)` | 类型转换 + round 模式 |

CastTrait 见 §3。

---

## 3. CastTrait 集中范式（**可粘贴模板**）

仿 `quantize.h:138-159` 风格，在算子专属 `*_base.h` 中集中声明，**不**写在 kernel 文件里。

```cpp
// op_kernel/arch35/xxx_base.h
#ifndef XXX_BASE_H_
#define XXX_BASE_H_

#include "kernel_operator.h"

namespace NsXxx {

struct XxxBase {
    // fp32 → int32，banker's rounding（round-half-to-even）
    static constexpr AscendC::MicroAPI::CastTrait CAST_TRAIT_FP32_TO_INT32_RINT = []() {
        AscendC::MicroAPI::CastTrait t;
        t.satMode    = AscendC::MicroAPI::SatMode::NO_SAT;
        t.roundMode  = AscendC::MicroAPI::RoundMode::CAST_RINT;
        t.maskMode   = AscendC::MicroAPI::MaskMergeMode::ZEROING;
        return t;
    }();

    // int32 → fp32（无 round）
    static constexpr AscendC::MicroAPI::CastTrait CAST_TRAIT_INT32_TO_FP32 = []() {
        AscendC::MicroAPI::CastTrait t;
        t.satMode   = AscendC::MicroAPI::SatMode::NO_SAT;
        t.roundMode = AscendC::MicroAPI::RoundMode::CAST_NONE;
        t.maskMode  = AscendC::MicroAPI::MaskMergeMode::ZEROING;
        return t;
    }();

    // fp32 → int16（量化 / mask 中转）
    static constexpr AscendC::MicroAPI::CastTrait CAST_TRAIT_FP32_TO_INT16 = /* ... CAST_RINT */;
    // int16 → half
    static constexpr AscendC::MicroAPI::CastTrait CAST_TRAIT_INT16_TO_HALF = /* ... CAST_NONE */;
    // half → uint8（mask 落盘最后一跳）
    static constexpr AscendC::MicroAPI::CastTrait CAST_TRAIT_HALF_TO_UINT8 = /* ... CAST_RINT */;

    // fp16/bf16 ↔ fp32（多 dtype 路径）
    static constexpr AscendC::MicroAPI::CastTrait CAST_TRAIT_HALF_TO_FP32 = /* ... */;
    static constexpr AscendC::MicroAPI::CastTrait CAST_TRAIT_BF16_TO_FP32 = /* ... */;
    // fp32 → 低 bit（real quant）
    static constexpr AscendC::MicroAPI::CastTrait CAST_TRAIT_FP32_TO_FP8E4M3 = /* ... */;
    static constexpr AscendC::MicroAPI::CastTrait CAST_TRAIT_FP32_TO_HIFP8  = /* ... */;
};

}  // namespace NsXxx
#endif
```

**字段速查**（CastTrait）：

| 字段 | 取值 |
|---|---|
| `satMode` | `NO_SAT` / `SAT`（饱和处理，float8 输出常用 SAT） |
| `roundMode` | `CAST_NONE` / `CAST_RINT` / `CAST_FLOOR` / `CAST_CEIL` / `CAST_TRUNC` / `CAST_ROUND` |
| `maskMode` | `ZEROING`（mask=0 处置零） / `MERGING`（mask=0 保留旧值） |

> 强约束：PyTorch 一类算子（如 fake-quant）用 `CAST_RINT`（round-half-to-even），与 NumPy `np.round` / `std::nearbyint` 一致；Golden 必须对齐。

---

## 4. 关键实施细节

### 4.1 per-tensor 标量优化

scale / zp / quant_min / quant_max 是 **per-tensor 标量**时，host 端一次性取到 `float`，VF 内直接做 `Muls(vreg, scalar)`，**不**给它们分 UB queue tensor、**不**走 per-element load：

```cpp
// host 端 Load 一次
__aicore__ inline void LoadScaleAndZp() {
    LocalTensor<T> sLocal = inQueueScale_.AllocTensor<T>();
    DataCopyPad(sLocal, scaleGm_, ...);
    inQueueScale_.EnQue(sLocal);
    sLocal = inQueueScale_.DeQue<T>();
    scaleValFp32_ = static_cast<float>(sLocal.GetValue(0));
    inQueueScale_.FreeTensor(sLocal);
    // zp 同理
}
```

per-channel 时 scale/zp 是向量，则必须按 §1 的 VL 步进做 `DataCopy<...>(vregS, sAddr + i*VL)` 逐 tile 加载（参考 `quantize_per_channel_regbase.h:249-315`）。

### 4.2 mask 链路（fake-quant 专用）

PyTorch `_fake_quantize_*_cachemask` 输出的 `mask` 是 bool，UB 内用 `uint8_t` 中转，最后落 `DT_BOOL`（字节直通，PyTorch 也这么做）。链路：

```
qF = round(x/scale) + zp                                    // fp32
maskGe = (qF >= qMin) ── CompareScalar<GE>  ──► MaskReg
maskLe = (qF <= qMax) ── CompareScalar<LE>  ──► MaskReg
maskF  = Select(vregOne, vregZero, maskGe)                  // 1 / 0 fp32
maskF  = Select(maskF,   vregZero, maskLe)                  // AND 合并
vregInt16 = Cast<int16, fp32, CAST_RINT>(maskF)
vregHalf  = Cast<half,  int16, CAST_NONE>(vregInt16)
vregU8    = Cast<uint8, half,  CAST_RINT>(vregHalf)
DataCopy<uint8, StoreDist::DIST_PACK4_B32>(mAddr+i*VL, vregU8, mask)
```

**字节合规论证**：cast 链最终输出严格 ∈ {0, 1}（来源是 1.0f 或 0.0f）；DT_BOOL 内存模型 = 1 byte，1=true / 0=false，与 uint8 直通无歧义。ST 必须有"mask 全 0 / 全 1 / 50% 混合"用例覆盖。

### 4.3 Compare 256B 对齐

`Compare` 一次处理 64 个 fp32（= 256 B），UB 上要保证 `tileLength % 64 == 0`（即按 VL 对齐）。尾段处理方式：

- **Compare 全长**（包括 padding 区），用 `UpdateMask` 限定有效位
- **DataCopyPad 仅写有效 numel**，padding 数据不出 UB
- **禁止**为对齐而把 GM 多写几个字节

### 4.4 PipeBarrier 显式标注

VF compute 块结束 → CopyOut 之前 **必须** 插同步点：

```cpp
__VEC_SCOPE__ { ... }
AscendC::PipeBarrier<PIPE_V>();          // VF 内部 vector unit 之间
// 或 PipeBarrier<PIPE_ALL>() 跨 unit
// 然后才 EnQue 输出
```

EnQue/DeQue 由 `TQue` 自动插事件，不要手动重复。

### 4.5 寄存器命名约定

| 后缀 | 含义 |
|---|---|
| `vregX` / `vregY` / `vregS` / `vregO` / `vregMaskF` | 与 LocalTensor 名对应的语义寄存器 |
| `vregFloat*` | 中间 fp32 临时（如 Cast 后） |
| `vregInt32` / `vregInt16` / `vregHalf` / `vregU8` | 中间 dtype 临时 |
| `vregTmp1` / `vregTmp2` | 一次性复用 |
| `mask` / `maskGe` / `maskLe` | 谓词寄存器 |

---

## 5. 常见报错与诊断

| 报错 | 根因 | 修法 |
|---|---|---|
| `couldn't infer template argument 'D_T_X'` | kernel 文件未 `#include` 对应的 `*_tiling_key.h`，codegen 解析不到 `ASCENDC_TPL_ARGS_DECL` | kernel 头加 include |
| `'__VEC_SCOPE__' was not declared` | `kernel_operator.h` 未引入 / 平台不是 arch35 | 确认 `OpAICoreConfig` 配置含 `ascend950` 且 kernel 走 `arch35/` 子目录 |
| `MicroAPI::Compare overload not viable` | 模板参 dtype 与寄存器实际 dtype 不一致；或 mask 类型错（int32_t 用 GE/LE 没问题，float 用 EQ 在某些 mode 受限） | 比较 fp32 用 `CompareScalar<float, CMPMODE::GE>`；fp16 路径要先 Cast 到 fp32 |
| 编译能过但 ST 精度漂 1 ULP | `roundMode` 选错（默认 `CAST_NONE` 截断而不是 round） | CastTrait 改 `CAST_RINT` |
| mask byte 出现非 {0,1} | Cast 链中间断点（fp32→uint8 直 Cast 不可靠） | 走 fp32→int16→half→uint8 三跳 |
| Tile 末尾几个元素结果错 | `UpdateMask` 没每步调用 / `count` 没递减 | 主循环每步 `mask = UpdateMask<float>(count);` |

---

## 6. 与 Tiling 的边界约定

- **VF 内 RegTensor 不占 UB**：UB 预算只算 `TQue/TBuf` 申请的 LocalTensor。
- **tileLength 必须按 VL 对齐**：fp32 VL=64，fp16 VL=128。Tiling 计算见 [tiling_dynamic.md](tiling_dynamic.md)。
- **dataPerRepeat = 256B / sizeof(dominant_type)**：Compute API 内部硬性约束，不必再算。

---

## 7. 现网参考清单

| 套路 | 参考 |
|---|---|
| 最完整 VF Compute（fp16/fp32/bf16 + int8/uint8/int4 + float8 全分支） | `ops-nn/quant/quantize/op_kernel/arch35/quantize_per_channel_regbase.h:183-410` |
| per-tensor 标量优化 | `ops-nn/quant/quantize/op_kernel/arch35/quantize_per_tensor_regbase.h` |
| CastTrait 集中 | `ops-nn/quant/quantize/op_kernel/arch35/quantize.h:138-159` |
| 动态归一（Reduce + VF） | `ops-nn/quant/dynamic_quant/op_kernel/arch35/dynamic_quant_regbase_*.h` |
| 模板分发入口 | `ops-nn/quant/quantize/op_kernel/quantize_apt.cpp:33-167` |
