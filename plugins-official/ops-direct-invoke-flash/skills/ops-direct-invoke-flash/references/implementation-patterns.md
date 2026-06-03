# Implementation Patterns

## Reference Operator

Choose one completed operator in `asc-kernel/` as a structural reference for:

- public header shape
- source file layout
- test organization
- case-matrix structure
- kernel entry structure

Do not cargo-cult a specific operator's math. Reuse structure, not semantics.

## Build And Stub Phase

- Create `include/{OP}.h` with signatures that match the operator arity.
- Create a stub `src/{OP}.cpp` that returns `Status::Ok()`.
- Add CMake targets for the library and test.
- Keep `-xasc` compile flags in place from the stub phase; do not defer them until kernel implementation.

## Definition Doc Expectations

Document:

- formula
- input/output meaning
- dtype strategy
- edge cases
- CPU reference pseudocode

The implementation should follow this doc, not invent math in code first.

## Iterative Accumulation Pattern Analysis

When the source reference uses iterative accumulation (e.g., `acc += step` inside a loop over chunks), evaluate whether floating-point rounding error grows with the number of iterations. This pattern is common in TBE code but can appear in any reference implementation. For sequence-generation and linear-progression operators, the cumulative error is proportional to the chunk count and can exceed fp32 test tolerances on large arrays (e.g., max_diff > 0.001 after ~560 iterations).

Prefer direct per-element computation:
- Instead of `workUnit += workStep` each iteration, compute `base + globalIdx * step`.
- This bounds the error to a single multiply-add regardless of position in the array.

Flag any iterative accumulation pattern during Phase 3 source analysis and record the decision (iterative vs. direct) in the definition doc.

## Design Doc Expectations

Document:

- computation strategy
- UB buffer inventory
- `liveBytesPerElem`
- tiling formula
- vector instruction sequence

If the operator uses local copy paths, document byte counts, alignment assumptions, and tail handling explicitly.

## Test Suite Expectations

- Start with a compiling placeholder test.
- Add CPU reference logic before kernel implementation.
- Add host helper tests and parameterized NPU tests.
- Keep generated inputs inside the operator's valid domain unless a case explicitly targets boundary or failure behavior.

## Kernel Implementation

Implement in this order:

1. `CalcTiling<T>()`
2. tile processing routine
3. kernel entry
4. host dispatch
5. public API wiring

After each meaningful step:

- build
- run tests
- compare against definition and design docs

## Ascend950 Reg API Pattern

For Ascend950 / `dav-3510`, vector compute, cast, and reductions should be written with `AscendC::Reg`. Use [reg-api-guide.md](reg-api-guide.md) as the detailed reference.

Default wrapper shape:

```cpp
__simd_vf__ inline void OpRegVf(__ubuf__ float *dstAddr, __ubuf__ float *srcAddr,
                                uint32_t count, uint32_t chunkCount)
{
    constexpr uint32_t vectorLength = AscendC::VECTOR_REG_WIDTH / sizeof(float);
    AscendC::Reg::RegTensor<float> dstReg;
    AscendC::Reg::RegTensor<float> srcReg;

    for (uint32_t chunk = 0; chunk < chunkCount; ++chunk) {
        uint32_t offset = chunk * vectorLength;
        uint32_t remaining = count - offset;
        AscendC::Reg::MaskReg mask = AscendC::Reg::UpdateMask<float>(remaining);
        AscendC::Reg::LoadAlign<float, AscendC::Reg::LoadDist::DIST_NORM>(srcReg, srcAddr + offset);
        // AscendC::Reg compute.
        AscendC::Reg::StoreAlign<float, AscendC::Reg::StoreDist::DIST_NORM_B32>(dstAddr + offset, dstReg, mask);
    }
}

__aicore__ inline void OpReg(const AscendC::LocalTensor<float> &dst,
                             const AscendC::LocalTensor<float> &src,
                             int64_t count)
{
    __ubuf__ float *dstAddr = (__ubuf__ float *)dst.GetPhyAddr();
    __ubuf__ float *srcAddr = (__ubuf__ float *)src.GetPhyAddr();
    constexpr uint32_t vectorLength = AscendC::VECTOR_REG_WIDTH / sizeof(float);
    uint32_t elementCount = static_cast<uint32_t>(count);
    uint32_t chunkCount = (elementCount + vectorLength - 1) / vectorLength;
    asc_vf_call<OpRegVf>(dstAddr, srcAddr, elementCount, chunkCount);
}
```

Reg reduction scalars should use 32B slots:

```cpp
constexpr uint32_t reduceElems = 32 / sizeof(float);
AscendC::Reg::MaskReg scalarMask = AscendC::Reg::UpdateMask<float>(1);
```

Store row `i` at `dstAddr + i * reduceElems`. Avoid `LocalTensor::GetValue()` for values produced by Reg reductions; keep scalar finalization and broadcast inside Reg wrappers.

Reg sigmoid should be decomposed as `Muls(-1) -> Exp -> Adds(1) -> Div(1, denom)`. Do not call classic `AscendC::Sigmoid` in Ascend950 Reg paths.

B16 casts should use `AscendC::Reg::CastTrait`, `LoadDist::DIST_UNPACK_B16` for B16 input, and `StoreDist::DIST_PACK_B32` for B16 output. Keep `VECTOR_REG_WIDTH / sizeof(float)` lane logic for float compute paths unless a local exemplar proves a different valid shape.

## Critical Conventions

- `DataCopyPad` `blockLen` is in bytes, not elements.
- `PipeBarrier<PIPE_V>()` should follow true dependency and hazard ordering; using one after every vector op is safe but conservative.
- UB-to-UB `DataCopy` is not arbitrary-length `memcpy`.
- When computing DMA block sizes or transfer element counts, evaluate `count * sizeof(T)` for every supported dtype. A count that satisfies the 32B DMA minimum for `float` (8 elements) may be below-minimum for `half` (needs 16 elements). Use `32 / sizeof(T)` as the minimum element count.
- `ascend.cmake` must be included before `project()` in `CMakeLists.txt`.
- Explicit template instantiations are required for both `std::uint16_t` and `float`.
- Use RAII for device memory management in host dispatch code.
- In Ascend950 Reg paths, `asc_vf_call` is the only allowed raw `asc_*` call.
- In Ascend950 Reg paths, classic AscendC compute/cast/reduce calls should be replaced with `AscendC::Reg` wrappers.

## Cast Type Support Matrix

AscendC `Cast` does not support all source-to-destination type pairs. In particular:

- `float -> int8_t` is **not supported**. Use a two-step chain: `float -> half` (CAST_NONE) then `half -> int8_t` (CAST_ROUND).
- Always verify each Cast step against the AscendC documentation before assuming a direct path exists.

When the output dtype differs from the compute dtype, plan the Cast chain during design (Phase 4) and document each intermediate buffer in the UB buffer inventory.

## TBuf Lifecycle Rules

- Every `TBuf::Get<T>()` call must be guarded by the same `if constexpr` condition that guards the corresponding `pipe.InitBuffer()`.
- Calling `Get()` on an uninitialized `TBuf` is undefined behavior. It may appear to work in single-core testing but corrupt pipe management under multi-core dispatch (ACL error 507035).
- When a buffer is only needed for certain dtype paths, both `InitBuffer()` and all `Get()` calls must live inside the same compile-time guard.
