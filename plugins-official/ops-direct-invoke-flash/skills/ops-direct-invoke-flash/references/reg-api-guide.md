# Ascend950 Reg API Guide

Use this guide when generating or refactoring Ascend950 / `dav-3510` operators.

## Policy

- Use `AscendC::Reg` for vector compute, cast, and reduction code.
- Do not use `AscendC::MicroAPI`.
- Do not use Membase APIs, shims, compatibility layers, or fallbacks.
- Do not use raw `asc_*` C APIs except `asc_vf_call`.
- Treat classic AscendC tensor APIs as integration and data-movement helpers only. `AscendC::TPipe`, `TQue`, `TBuf`, `GlobalTensor`, `LocalTensor`, `DataCopyPad`, `DataCopy`, and `PipeBarrier` are allowed for queues, buffers, DMA, and ordering; compute/cast/reduce should go through Reg wrappers.
- **Configurable VF fusion limit:** By default there is no hard cap on the number of VF compute instructions fused inside one `__simd_vf__` function. If the user specifies a fusion limit `N` (via the skill request, `STATE.md`, or the design doc), each `__simd_vf__` MUST fuse at most `N` VF compute instructions (load/store and mask setup do not count); split longer chains into multiple `__simd_vf__` wrappers chained via separate `asc_vf_call` invocations, separated by `PipeBarrier<PIPE_V>()` when there is a data dependency. Rationale: longer fused chains can increase register pressure and degrade compiler scheduling on `dav-3510`; the right cap depends on the algorithm and tuning target, so the limit is user-configurable rather than hard-coded.

## Standard Code Shape

Reg compute should use three layers:

1. A `__simd_vf__` function that accepts `__ubuf__` pointers, declares `AscendC::Reg::RegTensor<T>` and `AscendC::Reg::MaskReg`, loads registers, computes, and stores registers.
2. A `__aicore__` wrapper that receives `AscendC::LocalTensor` values, converts them with `GetPhyAddr()`, computes `uint32_t` counts/chunks, and calls `asc_vf_call<...>()`.
3. The kernel class or harness layer that handles GM/UB movement, tiling, queues, and `PipeBarrier<PIPE_V>()`.

Default chunk loop:

```cpp
constexpr uint32_t vectorLength = AscendC::VECTOR_REG_WIDTH / sizeof(float);
uint32_t elementCount = static_cast<uint32_t>(count);
uint32_t chunkCount = (elementCount + vectorLength - 1) / vectorLength;
```

Inside the vector function:

```cpp
for (uint32_t chunk = 0; chunk < chunkCount; ++chunk) {
    uint32_t offset = chunk * vectorLength;
    uint32_t remaining = count - offset;
    AscendC::Reg::MaskReg mask = AscendC::Reg::UpdateMask<float>(remaining);
    AscendC::Reg::LoadAlign<float, AscendC::Reg::LoadDist::DIST_NORM>(srcReg, srcAddr + offset);
    // Reg compute here.
    AscendC::Reg::StoreAlign<float, AscendC::Reg::StoreDist::DIST_NORM_B32>(dstAddr + offset, dstReg, mask);
}
```

Masks take element counts, not byte counts. Tail loads, compute, and stores must use the tail mask.

## Allowed Reg Patterns

Use these observed patterns before inventing new ones:

- Types: `AscendC::Reg::RegTensor<T>`, `AscendC::Reg::MaskReg`, `AscendC::Reg::CastTrait`.
- Masks: `AscendC::Reg::CreateMask`, `AscendC::Reg::UpdateMask`.
- Load/store: `LoadAlign`, `LoadUnAlignPre`, `LoadUnAlign`, `StoreAlign`.
- Compute: `Duplicate`, `Add`, `Adds`, `Sub`, `Mul`, `Muls`, `Div`, `Max`, `Exp`, `Sqrt`.
- Reduce: `AscendC::Reg::Reduce<AscendC::Reg::ReduceType::SUM, ...>`.
- Cast: `AscendC::Reg::Cast<dst_t, src_t, trait>`.

When local target exemplars exist, copy their include style, launch shape, tiling structs, and file layout. Do not copy any non-Reg compute path from older operators into Ascend950 Reg code.

## Common Templates

Scalar reduce output should occupy a 32B slot:

```cpp
constexpr uint32_t reduceElems = 32 / sizeof(float);
AscendC::Reg::MaskReg scalarMask = AscendC::Reg::UpdateMask<float>(1);
// Store row i's scalar at dstAddr + i * reduceElems.
```

Do not pull reduced scalar values back through `LocalTensor::GetValue()` and then broadcast from C++ scalar arrays. Keep the finalization in Reg: load the scalar slot, divide or multiply under `scalarMask`, then broadcast with `Duplicate(..., regScalar, fullMask)`.

Sigmoid should be decomposed as Reg operations:

```cpp
AscendC::Reg::Muls(denomReg, srcReg, -1.0f, mask);
AscendC::Reg::Exp(denomReg, denomReg, mask);
AscendC::Reg::Adds(denomReg, denomReg, 1.0f, mask);
AscendC::Reg::Duplicate<float>(oneReg, 1.0f, mask);
AscendC::Reg::Div(dstReg, oneReg, denomReg, mask);
```

B16 input to float:

```cpp
static constexpr AscendC::Reg::CastTrait trait = {
    AscendC::Reg::RegLayout::ZERO,
    AscendC::Reg::SatMode::UNKNOWN,
    AscendC::Reg::MaskMergeMode::ZEROING,
    AscendC::RoundMode::UNKNOWN};
AscendC::Reg::LoadAlign<T, AscendC::Reg::LoadDist::DIST_UNPACK_B16>(srcReg, srcAddr + offset);
AscendC::Reg::Cast<float, T, trait>(dstReg, srcReg, mask);
AscendC::Reg::StoreAlign<float, AscendC::Reg::StoreDist::DIST_NORM_B32>(dstAddr + offset, dstReg, mask);
```

Float to B16 output:

```cpp
static constexpr AscendC::Reg::CastTrait trait = {
    AscendC::Reg::RegLayout::ZERO,
    AscendC::Reg::SatMode::NO_SAT,
    AscendC::Reg::MaskMergeMode::ZEROING,
    AscendC::RoundMode::CAST_RINT};
AscendC::Reg::LoadAlign<float, AscendC::Reg::LoadDist::DIST_NORM>(srcReg, srcAddr + offset);
AscendC::Reg::Cast<T, float, trait>(dstReg, srcReg, mask);
AscendC::Reg::StoreAlign<T, AscendC::Reg::StoreDist::DIST_PACK_B32>(dstAddr + offset, dstReg, mask);
```

Use `PipeBarrier<PIPE_V>()` between Reg wrappers when the next wrapper consumes data produced by the previous wrapper.

## Review Checklist

- No `AscendC::MicroAPI`, Membase, or raw `asc_*` calls other than `asc_vf_call`.
- No classic AscendC compute/cast/reduce calls in Ascend950 Reg paths.
- Every vector function has explicit mask and tail handling.
- Every Reg wrapper converts `LocalTensor` to `__ubuf__` via `GetPhyAddr()`.
- Cast paths specify `CastTrait`, `LoadDist`, and `StoreDist`.
- Reduction scalars use 32B slots and `scalarMask`.
- Large logical tensors are tiled so each Reg call count fits in `uint32_t`.
- If a VF fusion limit `N` has been specified for this operator, each `__simd_vf__` function fuses ≤ `N` VF compute instructions; otherwise this check is skipped.
