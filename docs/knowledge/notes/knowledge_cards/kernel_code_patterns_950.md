---
type: knowledge_card
platform: 950-regbase
verified: false
patterns: [tiling, memory_management]
tags: [kernel, code_patterns, DAG, regbase, ElementwiseSch, MicroAPI]
related_apis: [Adds, AscendC::MicroAPI, AscendC::VECTOR_REG_WIDTH, Cast, DataCopy, DataCopyPad, Exp, HardEvent, Muls, Rsqrt, SetFlag, Vec::Adds, Vec::Cast, Vec::CopyIn, Vec::CopyOut, Vec::ElemwiseUnaryOP, Vec::Erf, Vec::Mul, Vec::Muls, Vec::Ops, Vec::Xxx, WaitFlag]
note_id: kc_kernel_code_patterns_950
aliases: [kc_kernel_code_patterns_950]
---
# Detailed Kernel Code Analysis: Working vs Failed Operators (ascend950)

## Executive Summary

AI-generated code shows a critical pattern where **DAG-based operators (ElementwiseSch path) compile successfully while Regbase-based operators encounter configuration/API mismatches**.

The fundamental issue is that the implementer Agent sometimes mixes two incompatible programming paradigms:
1. **DAG Framework** (atvoss): High-level, composition-based (Vec::Ops + Bind)
2. **Regbase Framework** (MicroAPI): Low-level, imperative (explicit register operations)

---

## Category 1: SUCCESSFUL - DAG-Based Simple Elementwise Operators

### Pattern: neg, rsqrt
**Files**: `neg_apt.cpp`, `neg_dag.h`, `rsqrt_apt.cpp`, `rsqrt_dag.h`

#### Key Characteristics:

**1. APT (kernel entry) file structure:**
```cpp
// neg_apt.cpp (WORKING)
#include "arch35/neg_dag.h"
#include "atvoss/elewise/elewise_sch.h"  // <- ElementwiseSch scheduler

extern "C" __global__ __aicore__ void neg(GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling) {
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT(NegTilingData);
    GET_TILING_DATA_WITH_STRUCT(NegTilingData, tilingData, tiling);

    TPipe pipe;
    if (TILING_KEY_IS(101UL)) {
        ElementwiseSch<0UL, NegDag<bfloat16_t, float>::OpDag> sch(&(tilingData.baseTiling), &pipe);
        sch.Init(x, y);
        sch.Process();
    } else if (TILING_KEY_IS(102UL)) {
        if constexpr (std::is_same<DTYPE_X, half>::value) {
            ElementwiseSch<0UL, NegDag<half, half>::OpDag> sch(&(tilingData.baseTiling), &pipe);
            sch.Init(x, y);
            sch.Process();
        } else if constexpr (std::is_same<DTYPE_X, float>::value) {
            ElementwiseSch<0UL, NegDag<float, float>::OpDag> sch(&(tilingData.baseTiling), &pipe);
            sch.Init(x, y);
            sch.Process();
        } else if constexpr (std::is_same<DTYPE_X, int32_t>::value) {
            ElementwiseSch<0UL, NegDag<int32_t, int32_t>::OpDag> sch(&(tilingData.baseTiling), &pipe);
            sch.Init(x, y);
            sch.Process();
        } else if constexpr (std::is_same<DTYPE_X, int64_t>::value) {
            ElementwiseSch<0UL, NegDag<int64_t, int64_t>::OpDag> sch(&(tilingData.baseTiling), &pipe);
            sch.Init(x, y);
            sch.Process();
        }
    }
    return;
}
```

**2. DAG definition (compositional, semantic):**
```cpp
// neg_dag.h (WORKING)
template <typename U, typename T = float>
struct NegDag {
    // Input: read from memory
    using OpCopyIn0 = Bind<Vec::CopyIn<U>, Placeholder::In0<U>>;

    // Cast to compute dtype (if needed)
    using OpCopyIn0Cast = Bind<Vec::Cast<T, U, 0>, OpCopyIn0>;

    // Negation: multiply by -1.0
    using NegConst = MAKE_CONST(T, -1.0f);
    using OpResult = Bind<Vec::Muls<T>, OpCopyIn0Cast, NegConst>;

    // Cast back to output dtype
    using OpResultCast = Bind<Vec::Cast<U, T, 1>, OpResult>;

    // Output: write to memory
    using OpCopyOut = Bind<Vec::CopyOut<U>, Placeholder::Out0<U>, OpResultCast>;

    using Outputs = Elems<OpCopyOut>;
    using MemCfg = MemOptCfg<MemLevel::LEVEL_2>;
    using OpDag = DAGSch<Outputs, void, MemCfg>;
};
```

**3. TilingData structure (minimal, inherits base):**
```cpp
// neg_struct.h (WORKING)
namespace NegNs {
struct NegTilingData {
    EleBaseTilingData baseTiling;  // <- Contains totalLength, blockDim, etc.
};
}
```

#### Success Factors:
- Uses DAG `Bind<Vec::Xxx<T>, ...>` composition
- Avoids raw `MicroAPI::Xxx` calls
- TilingKey (101, 102, ...) maps cleanly to dtype variants
- `simplified_key.ini` correctly populated
- No kernel-side include of host headers

---

## Category 2: FAILED (but FIXED) - Regbase-Based Operators

### Pattern A: ELU (Complex computation, Ascend950 only)
**Files**: `elu_apt.cpp`, `elu_regbase.h`, `elu_struct.h`

#### Key Characteristics:

**1. APT (kernel entry) file structure:**
```cpp
// elu_apt.cpp (FIXED - originally had issues)
#include "arch35/elu_regbase.h"
#include "elu_struct.h"

extern "C" __global__ __aicore__ void elu(
    GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT(EluTilingData);
    GET_TILING_DATA_WITH_STRUCT(EluTilingData, tilingData, tiling);

    // NO TPipe - not needed for simple instantiation

    if (TILING_KEY_IS(101UL)) {
        EluRegbase<bfloat16_t> op;           // <- Direct class instantiation
        op.Init(x, y, &tilingData);
        op.Process();
    } else if (TILING_KEY_IS(102UL)) {
        if constexpr (std::is_same<DTYPE_X, half>::value) {
            EluRegbase<half> op;
            op.Init(x, y, &tilingData);
            op.Process();
        } else if constexpr (std::is_same<DTYPE_X, float>::value) {
            EluRegbase<float> op;
            op.Init(x, y, &tilingData);
            op.Process();
        }
    }
}
```

**2. Regbase implementation (imperative, MicroAPI):**
```cpp
// elu_regbase.h (excerpt)
template <typename T>
class EluRegbase {
public:
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, EluTilingData* tilingData);
    __aicore__ inline void Process();
private:
    TPipe pipe;
    TQue<QuePosition::VECIN, 2> inQue;     // 输入队列，depth=2 双缓冲
    TQue<QuePosition::VECOUT, 2> outQue;   // 输出队列，depth=2 双缓冲
    TBuf<TPosition::VECCALC> tmpBuf;       // 中间计算 buffer（类型提升等）
    GlobalTensor<T> inputGM;
    GlobalTensor<T> outputGM;
    int64_t totalLength, tileLength, tileNum;
    float alpha, scale, inputScale;
};

template <typename T>
__aicore__ inline void ComputeElu(
    __local_mem__ T* inAddr, __local_mem__ T* outAddr,
    uint32_t count, float alpha, float scale, float inputScale)
{
    float outScale = scale * inputScale;
    float negScale = outScale * alpha;

    constexpr uint32_t VL = AscendC::VECTOR_REG_WIDTH / sizeof(float);
    uint16_t loopNum = (count + VL - 1) / VL;
    uint32_t sreg = count;

    __VEC_SCOPE__ {
        RegTensor<float> vregIn, vregExp, vregNeg, vregPos, vregOut;
        RegTensor<T> vregT;
        MaskReg maskGt, maskFinal;

        for (uint16_t i = 0; i < loopNum; i++) {
            maskFinal = UpdateMask<float>(sreg);

            if constexpr (!IsSameType<T, float>::value) {
                DataCopy<T, LoadDist::DIST_UNPACK_B16>(vregT, inAddr + i * VL);
                Cast<float, T, CAST_B16_TO_B32>(vregIn, vregT, maskFinal);
            } else {
                DataCopy(vregIn, inAddr + i * VL);
            }

            // ELU computation: if x > 0: y = scale*x, else: y = scale*(alpha*(exp(x)-1))
            Exp(vregExp, vregIn, maskFinal);
            Subs(vregExp, vregExp, 1.0f, maskFinal);
            Muls(vregNeg, vregExp, negScale, maskFinal);      // <- MicroAPI::Muls

            Muls(vregPos, vregIn, outScale, maskFinal);

            Compare<float, BinaryCmpMode::GT>(maskGt, vregIn, 0.0f, maskFinal);

            Select(vregOut, maskGt, vregPos, vregNeg, maskFinal);

            if constexpr (!IsSameType<T, float>::value) {
                Cast<T, float, CAST_B32_TO_B16>(vregT, vregOut, maskFinal);
                DataCopy<T, StoreDist::DIST_PACK_B32>(outAddr + i * VL, vregT, maskFinal);
            } else {
                DataCopy(outAddr + i * VL, vregOut, maskFinal);
            }

            sreg -= VL;
        }
    }
}
```

**3. TilingData structure (extended, custom fields):**
```cpp
// elu_struct.h
#include "atvoss/elewise/elewise_base_struct.h"

using namespace Ops::Base;

namespace EluOp {

// <- Still inherits EleBaseTilingData, but kept minimal
struct EluTilingData {
    EleBaseTilingData baseTiling;
};

}
```

#### Key Differences from DAG Path:
- **Direct class usage**: `EluRegbase<half> op;` instead of `ElementwiseSch<>`
- **Explicit memory management**: `TPipe`, `TQue<VECIN/VECOUT>` (depth=2 双缓冲), `TBuf<VECCALC>` (中间计算), `GlobalTensor`
- **MicroAPI calls**: `Exp()`, `Cast()`, `Compare()`, `Select()` invoked directly
- **Custom computation logic**: Loop with explicit register ops vs DAG composition

#### Why This Works:
- All `MicroAPI::Xxx` functions used are **actually defined** in the API
- Consistent dtype handling (only half/float for 102, bfloat16_t for 101)
- No mixing of DAG and Regbase APIs
- Config files (`simplified_key.ini`) correct

---

## Category 3: FAILED - Mixing DAG and Regbase Inappropriately

### Pattern B: GELU (Complex composition, attempted DAG mixing)
**Files**: `gelu_apt.cpp`, `gelu_dag.h`

#### Original Error:
```
{workspace_root}/ops-nn/build/tbe/dynamic/../ascendc/gelu/arch35/gelu_dag.h:75:31:
error: no member named 'Erf' in namespace 'AscendC::MicroAPI'
    MicroAPI::Erf(erfOut, xScaled, mask);
    ~~~~~~~~~~^
```

#### What Went Wrong (Original Code):
```cpp
// ORIGINAL gelu_dag.h (BROKEN)
template<class T>
struct GeluCalc : public Vec::ElemwiseUnaryOP<T, T> {
    RegTensor<T> vregIn, vregOut;
    RegTensor<T> erfOut, expOut;
    MaskReg mask;

    __aicore__ inline GeluCalc(...) {
        DataCopy(vregIn, inAddr);
        // ERROR: Trying to call MicroAPI functions from within DAG structure
        MicroAPI::Erf(erfOut, vregIn, mask);        // <- DOES NOT EXIST IN MicroAPI
        // ... more MicroAPI calls
    }
};

template <typename U, typename T = float>
struct GeluCompute {
    using OpResult = Bind<GeluCalc<U>, OpCopyIn0>;  // <- Wrong binding target
    // ...
};
```

**Root Cause**: Attempted to write a custom Vec operation class that directly calls `MicroAPI::Erf`, but:
1. `MicroAPI::Erf` is **not a direct function** - it's wrapped in Vec API
2. The DAG framework expects `Bind<Vec::Xxx<T>, ...>` patterns, not custom MicroAPI calls
3. Mixing paradigms = compiler can't resolve the API

#### Corrected Code:
```cpp
// FIXED gelu_dag.h
template <typename U, typename T = float>
struct GeluCompute {
    // Input
    using OpCopyIn0 = Bind<Vec::CopyIn<U>, Placeholder::In0<U>>;
    using OpCopyIn0Cast = Bind<Vec::Cast<T, U, GELU_CAST_MODE_NONE>, OpCopyIn0>;

    // Computation: y = x * 0.5 * (1 + erf(x / sqrt(2)))
    using ConstInvSqrt2 = MAKE_CONST(T, 0.7071067811865475f);
    using OpXScaled = Bind<Vec::Muls<T>, OpCopyIn0Cast, ConstInvSqrt2>;

    // <- Key fix: Use Vec::Erf, NOT MicroAPI::Erf
    using OpErfOut = Bind<Vec::Erf<T>, OpXScaled>;

    using ConstOne = MAKE_CONST(T, 1.0f);
    using OpOnePlusErf = Bind<Vec::Adds<T>, OpErfOut, ConstOne>;

    using ConstHalf = MAKE_CONST(T, 0.5f);
    using OpXHalf = Bind<Vec::Muls<T>, OpCopyIn0Cast, ConstHalf>;

    // <- Use Vec::Mul (element-wise mul), not Vec::Muls (mul-by-scalar)
    using OpGelu = Bind<Vec::Mul<T>, OpXHalf, OpOnePlusErf>;

    using OpResultCast = Bind<Vec::Cast<U, T, GELU_CAST_MODE_RINT>, OpGelu>;
    using OpCopyOut = Bind<Vec::CopyOut<U>, Placeholder::Out0<U>, OpResultCast>;

    using Outputs = Elems<OpCopyOut>;
    using MemCfg = MemOptCfg<MemLevel::LEVEL_2>;
    using OpDag = DAGSch<Outputs, void, MemCfg>;
};
```

#### Key Fixes:
- Use `Vec::Erf<T>` (composition API) instead of `MicroAPI::Erf` (imperative API)
- Use `Vec::Mul<T>` for element-wise multiply instead of creating custom classes
- Stayed within DAG composition pattern throughout

---

### Pattern C: LeakyRelu (Regbase path, missing config)
**Files**: `leaky_relu_apt.cpp`, `leaky_relu_regbase.h`

#### Original Error:
```
:0: error: Validation errors found, skipping compilation
```

#### Root Cause:
`leaky_relu_simplified_key.ini` was **empty** (0 bytes).

#### Config File Fix:
```ini
; leaky_relu_simplified_key.ini (BEFORE - broken)
(empty file)

; leaky_relu_simplified_key.ini (AFTER - fixed)
[LeakyRelu]
101=fp16
102=fp32
103=bf16
```

#### Why This Matters:
- The OPC compilation tool reads `simplified_key.ini` **before** compiling
- It maps TilingKey values to dtype strings
- Empty file -> OPC validation fails -> compilation skipped
- This is a **configuration error, not a code error**

#### Code Pattern (Correct):
```cpp
// leaky_relu_apt.cpp (structure is correct)
if (TILING_KEY_IS(101UL)) {
    LeakyReluRegbase<half> op;                   // <- TilingKey 101 = fp16
    op.Init(x, y, &tilingData);
    op.Process();
} else if (TILING_KEY_IS(102UL)) {
    LeakyReluRegbase<float> op;                  // <- TilingKey 102 = fp32
    op.Init(x, y, &tilingData);
    op.Process();
} else if (TILING_KEY_IS(103UL)) {
    LeakyReluRegbase<bfloat16_t> op;             // <- TilingKey 103 = bf16
    op.Init(x, y, &tilingData);
    op.Process();
}
```

Must match config:
```ini
101=fp16       # <- half
102=fp32       # <- float
103=bf16       # <- bfloat16_t
```

---

## Comparative Analysis: API Patterns

### Vec::Muls vs Vec::Mul

| Operation | API | Input Signature | Use Case |
|-----------|-----|-----------------|----------|
| **Scalar Multiply** | `Vec::Muls<T>` | `Bind<Vec::Muls<T>, OpA, SCALAR>` | Multiply vector by scalar constant |
| **Element-wise Multiply** | `Vec::Mul<T>` | `Bind<Vec::Mul<T>, OpA, OpB>` | Multiply two vectors |

**Example from GELU**:
```cpp
using ConstHalf = MAKE_CONST(T, 0.5f);
using OpXHalf = Bind<Vec::Muls<T>, OpCopyIn0Cast, ConstHalf>;  // <- Scalar mul
using OpGelu = Bind<Vec::Mul<T>, OpXHalf, OpOnePlusErf>;       // <- Vector mul
```

**Example from NEG**:
```cpp
using NegConst = MAKE_CONST(T, -1.0f);
using OpResult = Bind<Vec::Muls<T>, OpCopyIn0Cast, NegConst>;  // <- Scalar mul only
```

---

## Summary Table: Architecture Decision Trees

### When to Use DAG Framework
```
Simple elementwise ops? (neg, rsqrt, erf)
|- Yes: Use DAG composition
|  |- Includes: arch35/*.h with Vec::Xxx patterns
|  |- APT uses: ElementwiseSch<0UL, OpDag>
|  |- TilingData: Minimal, inherits EleBaseTilingData
|  +- Config: Consistent TilingKey -> dtype mapping
+- No: Consider Regbase
```

### When to Use Regbase Framework
```
Complex stateful computation? (elu, leaky_relu)
|- Yes: Use Regbase
|  |- Includes: arch35/*_regbase.h
|  |- APT uses: Direct operator instantiation
|  |- Memory: Explicit TPipe, TQue<VECIN/VECOUT>(depth=2), TBuf<VECCALC>, GlobalTensor
|  |- Compute: __VEC_SCOPE__ with MicroAPI calls
|  +- Config: TilingKey must match constexpr dispatch
+- No: Use DAG
```

### Never Mix These
```
- DAG structure calling MicroAPI::Erf
- DAG structure with custom Vec::Xxx subclass + MicroAPI
- Regbase class inside DAG Bind<>
- DAG field computation in __aicore__ kernel
```

---

## Configuration File Patterns

### Working `simplified_key.ini` (DAG-based: rsqrt, neg)
```ini
[Rsqrt]
default=0
```
or
```ini
[Neg]
default=0
```

**Note**: DAG-based ops can use `default=0` because ElementwiseSch handles dtype routing internally.

### Working `simplified_key.ini` (Regbase-based: elu, leaky_relu)
```ini
[Elu]
101=fp16
102=fp32
103=bf16
```
or
```ini
[LeakyRelu]
101=fp16
102=fp32
103=bf16
```

**Note**: Regbase ops must **explicitly list** all TilingKey<->dtype mappings because `TILING_KEY_IS(XXX)` dispatch is hardcoded.

---

## Prevention Checklist for AI Implementer

- [ ] **API Namespace**: Never call `MicroAPI::Xxx` directly from DAG struct; wrap in `Vec::Xxx`
- [ ] **Framework Consistency**: If using DAG, use only `Bind<Vec::Xxx>` composition; if using Regbase, use only MicroAPI
- [ ] **TilingKey Mapping**: Match `TILING_KEY_IS(XXX)` in APT with entries in `simplified_key.ini`
- [ ] **Config File Validation**: `simplified_key.ini` must NOT be empty; must be parseable INI
- [ ] **Struct Minimalism**: TilingData should extend base class; avoid large custom fields unless needed
- [ ] **Kernel Includes**: Kernel-side code (gelu.cpp) should NOT `#include` host-side headers (gelu_tiling_data.h)
- [ ] **Dtype Consistency**: Regbase `if constexpr` dispatch must match TilingKey numbers exactly

---

## Verified Direct-Invoke Regbase Patterns

### Pattern 1: `uint8` 尾块写回优先 `DataCopyPad`

**适用场景**：
- 输出是逐行 `uint8`
- `K % 32 != 0`
- direct invoke / regbase kernel 需要把有效尾块直接写回 GM

**经验结论**：
- 不能默认写 `DataCopy(yGlobal[offset], yLocal, validK)` 后就认为尾块安全
- 对 `uint8` 行输出，尾块优先走 `DataCopyPad`
- 本地 UB 行缓存按 32B 对齐分配，先把 padding 区清 0，再按有效字节数写回

**推荐模式**：
```cpp
uint32_t alignedK = AlignUp(validK, 32U);
// yLocal 大小按 alignedK 分配，尾部 padding 先清零
for (uint32_t i = validK; i < alignedK; ++i) {
    yLocal.SetValue(i, 0);
}

AscendC::DataCopyExtParams yCopyParams{
    1,
    validK * sizeof(uint8_t),
    (alignedK - validK) / 32U,
    0,
    0
};
AscendC::DataCopyPad(yGlobal[offset], yLocal, yCopyParams);
```

**不要依赖**：
- “`validK` 本身是正确的，所以 `DataCopy(validK)` 一定安全”
- 只测 `K` 为 32 对齐 case

**验证要求**：
- 至少同时验证一个 aligned case 和一个 tail case
- 这类写回问题建议固定带一个 `K=95` 或等价尾块 case

### Pattern 2: 同一个 `TBuf` 的 GM→UB→局部修改→UB→GM 需要显式硬事件同步

**适用场景**：
- 同一个 `TBuf<TPosition::VECCALC>` 先从 GM 搬入
- 在 UB 内做 `SetValue()`、标量补零、局部修正等修改
- 再从同一个 UB buffer 搬回 GM
- 下一轮循环还要复用同一个 `TBuf`

**经验结论**：
- 这种 read-modify-write 路径不能只依赖“代码顺序”
- 至少要把 `MTE2_V / V_MTE3 / MTE3_MTE2` 这一组事件关系写清楚
- 否则常见现象是输出全 0、读到旧值或 cannsim 下出现不稳定写回

**推荐顺序**：
```cpp
// 1. GM -> UB
AscendC::DataCopyPad(scaleLocal, scaleInGlobal_[offset], inCopyParams, inPadParams);
event_t eventIDMte2ToV =
    static_cast<event_t>(GetTPipePtr()->FetchEventID(AscendC::HardEvent::MTE2_V));
AscendC::SetFlag<AscendC::HardEvent::MTE2_V>(eventIDMte2ToV);
AscendC::WaitFlag<AscendC::HardEvent::MTE2_V>(eventIDMte2ToV);

// 2. UB 内局部修改
for (uint32_t idx = numBlocks; idx < scaleAlignFp32; ++idx) {
    scaleLocal.SetValue(idx, 0.0f);
}

// 3. UB -> GM
event_t eventIDVToMte3 =
    static_cast<event_t>(GetTPipePtr()->FetchEventID(AscendC::HardEvent::V_MTE3));
AscendC::SetFlag<AscendC::HardEvent::V_MTE3>(eventIDVToMte3);
AscendC::WaitFlag<AscendC::HardEvent::V_MTE3>(eventIDVToMte3);
AscendC::DataCopyPad(scaleOutGlobal_[offset], scaleLocal, outCopyParams);

// 4. 下一轮复用同一个 TBuf 前，等待 MTE3 释放
event_t eventIDMte3ToMte2 =
    static_cast<event_t>(GetTPipePtr()->FetchEventID(AscendC::HardEvent::MTE3_MTE2));
AscendC::SetFlag<AscendC::HardEvent::MTE3_MTE2>(eventIDMte3ToMte2);
AscendC::WaitFlag<AscendC::HardEvent::MTE3_MTE2>(eventIDMte3ToMte2);
```

**实操规则**：
- `MTE2_V`：保证 GM→UB 搬入完成后，V/标量读写再开始
- `V_MTE3`：保证 UB 内修改完成后，再启动 UB→GM 写回
- `MTE3_MTE2`：保证写回完成后，下一轮再复用同一个 `TBuf`

**相关参考**：
- `docs/knowledge/notes/api_reference/950/api_reference_sync.md` §7
- `docs/knowledge/notes/api_reference/950/api_whitelist_regbase.md` 的同步 API 白名单

## Related

- [[kc_operator_classification_common]] — shared: DataCopy, Exp, tiling
- [[kc_performance_patterns_950]] — shared: regbase, Adds, Cast, DataCopy, Exp
- [[kc_reduction_optimization_950]] — shared: regbase, Adds, DataCopy, Exp
- [[kc_tiling_pattern_loss_950]] — shared: DAG, regbase, Cast, Vec::Cast, Vec::CopyIn
- [[kc_tiling_pattern_reduction_950]] — shared: regbase, Cast, Vec::Cast, Vec::CopyIn, Vec::CopyOut
- [[oc_dynamic_mx_quant]] — shared: Adds, Cast, DataCopy, MicroAPI, Muls
- [[api_Rsqrt]] — related_apis references Rsqrt
