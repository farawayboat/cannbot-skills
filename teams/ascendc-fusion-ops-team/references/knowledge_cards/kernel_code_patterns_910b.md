---
type: knowledge_card
platform: 910b-membase
verified: false
patterns: [tiling, memory_management]
tags: [kernel, code_patterns, membase, CopyIn, Compute, CopyOut, TPipe]
related_apis: [Adds, AllocTensor, DataCopy, DeQue, EnQue, FreeTensor, ReduceMax, ReduceSum, Vec::Xxx]
note_id: kc_kernel_code_patterns_910b
aliases: [kc_kernel_code_patterns_910b]
---
# Kernel Code Patterns and Error Analysis (ascend910b)

## Executive Summary

This document covers kernel code patterns, common errors, and prevention strategies for ascend910b (membase paradigm). The ascend910b platform uses membase programming with explicit `<op>.cpp` + `<op>.h` files and hand-written tiling.

---

## Category 1: Common Error Patterns

### Pattern A: Paradigm Mixing

The most critical error is mixing regbase (ascend950) patterns into membase (ascend910b) code.

**Key differences to remember:**

| Aspect | ascend910b (membase) | ascend950 (regbase) |
|--------|---------------------|---------------------|
| Programming model | membase | MicroAPI / DAG |
| File convention | `<op>.cpp` + `<op>.h` | `_apt.cpp` + `_regbase.h` + `arch35/` |
| Memory management | `TPipe`, `TBuf`, `TQue` | `TPipe`, `TBuf`, `GlobalTensor` |
| Compute scope | Standard membase stages | `__VEC_SCOPE__` with register ops |
| Tiling | Hand-written host tiling | Hand-written or EleBaseTilingData |

**Never use in ascend910b code:**
- `__VEC_SCOPE__` blocks
- `RegTensor<T>` register tensors
- `MaskReg` mask registers
- `UpdateMask<T>()` calls
- `CAST_B16_TO_B32` / `CAST_B32_TO_B16` cast modes
- `LoadDist::DIST_UNPACK_B16` / `StoreDist::DIST_PACK_B32`
- DAG framework (`Bind<Vec::Xxx>`, `ElementwiseSch`, `DAGSch`)

### Pattern B: TilingKey and Config Mismatch

This error is common across both platforms:

```ini
; simplified_key.ini must NOT be empty
; Must match TILING_KEY_IS() dispatch in kernel code

[OpName]
101=fp16
102=fp32
103=bf16
```

The kernel's `TILING_KEY_IS(XXX)` values must exactly match the INI entries.

### Pattern C: API Signature Errors

Do not use regbase API signatures in membase code. Specifically:
- Regbase ReduceMax/ReduceSum use `(dst, src, workBuf, count)` with 3-parameter signature conventions from arch35
- Membase has its own API conventions -- always refer to `api_reference_membase.md`

---

## Category 2: Correct membase Pattern

### Standard Operator Structure

```cpp
// op_name.h - Operator class definition
template <typename T>
class OpNameKernel {
public:
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR tiling);
    __aicore__ inline void Process();

private:
    __aicore__ inline void CopyIn(uint32_t progress);
    __aicore__ inline void Compute(uint32_t progress);
    __aicore__ inline void CopyOut(uint32_t progress);

    TPipe pipe;
    TQue<QuePosition::VECIN, 2> inQueue;     // Double-buffer input queue
    TQue<QuePosition::VECOUT, 2> outQueue;   // Double-buffer output queue
    GlobalTensor<T> xGm;
    GlobalTensor<T> yGm;

    uint32_t blockLength;
    uint32_t tileNum;
    uint32_t tileLength;
};
```

### Init Pattern
```cpp
template <typename T>
__aicore__ inline void OpNameKernel<T>::Init(GM_ADDR x, GM_ADDR y, GM_ADDR tiling) {
    // Get tiling data
    GET_TILING_DATA(tilingData, tiling);

    // Initialize GM tensors
    xGm.SetGlobalBuffer((__gm__ T*)x + blockIdx * blockLength, blockLength);
    yGm.SetGlobalBuffer((__gm__ T*)y + blockIdx * blockLength, blockLength);

    // Initialize queues
    pipe.InitBuffer(inQueue, 2, tileLength * sizeof(T));
    pipe.InitBuffer(outQueue, 2, tileLength * sizeof(T));
}
```

### Process Pattern (3-stage pipeline)
```cpp
template <typename T>
__aicore__ inline void OpNameKernel<T>::Process() {
    for (uint32_t i = 0; i < tileNum; i++) {
        CopyIn(i);
        Compute(i);
        CopyOut(i);
    }
}

template <typename T>
__aicore__ inline void OpNameKernel<T>::CopyIn(uint32_t progress) {
    LocalTensor<T> xLocal = inQueue.AllocTensor<T>();
    DataCopy(xLocal, xGm[progress * tileLength], tileLength);
    inQueue.EnQue(xLocal);
}

template <typename T>
__aicore__ inline void OpNameKernel<T>::Compute(uint32_t progress) {
    LocalTensor<T> xLocal = inQueue.DeQue<T>();
    LocalTensor<T> yLocal = outQueue.AllocTensor<T>();

    // Compute operations here
    // e.g., Adds(yLocal, xLocal, scalar, tileLength);

    outQueue.EnQue(yLocal);
    inQueue.FreeTensor(xLocal);
}

template <typename T>
__aicore__ inline void OpNameKernel<T>::CopyOut(uint32_t progress) {
    LocalTensor<T> yLocal = outQueue.DeQue<T>();
    DataCopy(yGm[progress * tileLength], yLocal, tileLength);
    outQueue.FreeTensor(yLocal);
}
```

---

## Category 3: Configuration File Patterns

### Working `simplified_key.ini`
```ini
[OpName]
101=fp16
102=fp32
103=bf16
```

**Rules:**
- Must NOT be empty (causes validation failure, compilation skipped)
- Must be parseable INI format
- TilingKey numbers must match `TILING_KEY_IS(XXX)` in kernel entry
- dtype strings must match the actual template instantiations

### _def.cpp Configuration
```cpp
// Must include ascend910b in AddConfig
REG_OP(OpName)
    .INPUT(x, TensorType({DT_FLOAT16, DT_FLOAT, DT_BF16}))
    .OUTPUT(y, TensorType({DT_FLOAT16, DT_FLOAT, DT_BF16}))
    .OP_END_FACTORY_REG(OpName);

void OpName_AddConfig() {
    AddConfig("ascend910b", "OpName");  // <- Must target ascend910b
}
```

### CMakeLists.txt
```cmake
# SUPPORT_COMPUTE_UNIT must match _def.cpp AddConfig
set(SUPPORT_COMPUTE_UNIT ascend910b)
```

---

## Prevention Checklist for AI Implementer

- [ ] **Platform Target**: Verify `_def.cpp` AddConfig and CMakeLists.txt target `ascend910b`
- [ ] **No Regbase APIs**: Do not use `__VEC_SCOPE__`, `RegTensor`, `MaskReg`, or MicroAPI calls
- [ ] **No DAG Framework**: Do not use `Bind<Vec::Xxx>`, `ElementwiseSch`, or `DAGSch` on ascend910b
- [ ] **membase Structure**: Use standard 3-stage CopyIn/Compute/CopyOut with `TQue`
- [ ] **TilingKey Mapping**: Match `TILING_KEY_IS(XXX)` in kernel with entries in `simplified_key.ini`
- [ ] **Config File Validation**: `simplified_key.ini` must NOT be empty; must be parseable INI
- [ ] **Dtype Consistency**: Template dispatch must match TilingKey numbers exactly
- [ ] **API Signatures**: Use membase API signatures, not regbase signatures

## Related

- [[kc_double_buffer_tque_910b]] — shared: AllocTensor, DeQue, EnQue, FreeTensor
- [[kc_operator_classification_common]] — shared: DataCopy, ReduceMax, ReduceSum, tiling
- [[kc_performance_patterns_910b]] — shared: membase, Adds, DataCopy, ReduceMax, ReduceSum
- [[kc_reduce_kernel_patterns_910b]] — shared: kernel, membase, Adds, DataCopy, ReduceMax
- [[kc_reduction_optimization_910b]] — shared: membase, Adds, DataCopy, ReduceMax, ReduceSum
- [[oc_elewise_membase_template]] — shared: membase, Adds, DataCopy
- [[pit_p025-reducemax-reducesum-需要-4-参数形式（含-workbuf）]] — shared: ReduceMax, ReduceSum
- [[api_Adds]] — related_apis references Adds
- [[api_AllocTensor]] — related_apis references AllocTensor
- [[api_DataCopy]] — related_apis references DataCopy
