# Common Failure Modes

## Troubleshooting Template

Append entries to `asc-kernel/docs/{OP}/plans/troubleshooting.md` using:

```markdown
## [Phase N.M] Brief problem title

**Symptom:** What went wrong.
**Root Cause:** The underlying cause.
**Solution:** What changed and why.
**Lesson:** One-line takeaway for future operators.
**Prevention:** What should change in the workflow, checklist, or design rules.
```

## UB Copy Paths

- Do not treat UB-to-UB `DataCopy` as arbitrary-length `memcpy`.
- Reason in bytes, not just elements.
- Make `32B` block alignment explicit.
- `32B` corresponds to `16` fp16 elements or `8` fp32 elements.
- If the logical length is not block-aligned, use padding, masking, or a dedicated tail path.
- Use vector ops as a movement workaround only when arithmetic semantics are acceptable and bitwise-preserving copy semantics are not required.
- If you use a vector-op workaround, verify behavior for `NaN`, `Inf`, signed zero, rounding, and dtype conversion.
- Block sizes and transfer counts must be validated per dtype: `count * sizeof(T) >= 32B`. A block size of 8 that works for fp32 (32B) produces only 16B for fp16 — below the DMA minimum.

## Device Helper Calls

- `__aicore__` functions cannot call regular host-side helpers — the compiler rejects them.
- Known offenders (failed 3+ times): `ceil_div`, `align_down`, `align_up`.
- **Always** replace with inline arithmetic in kernel code: e.g., `(a + b - 1) / b` instead of `ceil_div(a, b)`.
- Before first compile of any new kernel, grep the source for host-only helper names and replace them.
- Namespace placement is irrelevant — the issue is calling convention, not visibility.

## Test Naming Collisions

- If `{OP}` collides with a standard library symbol such as `erf`, `sinh`, `cosh`, `exp`, or `log`, avoid top-level `namespace {OP}` in tests.
- Prefer `namespace {OP}_op::test` or a project namespace.

## Remote Build Freshness

- If remote behavior looks stale, first verify synced revision and remote build logs.
- Only then suspect timestamp-preserving sync behavior or incremental-build staleness.
- Force a clean remote rebuild when needed before chasing deeper logic bugs.
- Clock skew between local and remote machines can cause cmake to see remote object files as newer than rsynced source. Use `build.sh --clean` when behavior seems stale after a sync.

## Iterative Accumulation Precision

- Reference code (especially TBE) often uses iterative accumulation (`acc += step` per chunk) that drifts with chunk count.
- At ~560 chunks (n=65536), fp32 rounding error can exceed `1e-3` — well above standard test tolerances.
- For linear-progression or sequence-generation operators, prefer direct computation: `base + i * step` instead of `acc += step`.
- Treat any iterative accumulation pattern in the source as a precision risk during Phase 3 analysis.

## AscendC Cast Support Matrix

- AscendC `Cast` does not support all dtype pairs. Notable gap: `float -> int8` is not supported.
- int8 output requires `half` as the source type. Use a two-step chain: `float -> half` (CAST_NONE) then `half -> int8` (CAST_ROUND).
- Always verify each Cast step against the AscendC Cast type support matrix before assuming a direct path exists.
- When output dtype differs from compute dtype, design the cast chain during Phase 4, not as a Phase 6 fix.

## TBuf Lifecycle

- `TBuf::Get<T>()` on a buffer not initialized with `pipe.InitBuffer()` is undefined behavior.
- Symptom: works on single core, fails with ACL error 507035 on multi-core dispatch.
- Guard every `TBuf::Get()` call with the same `if constexpr` condition that guards its `pipe.InitBuffer()`.
- If a buffer is only needed for one dtype path, both allocation and access must be inside that path's compile-time branch.

## Ascend950 Reg API Drift

- Ascend950 Reg kernels must not use `AscendC::MicroAPI`, Membase, or raw `asc_*` APIs other than `asc_vf_call`.
- Classic AscendC compute/cast/reduce calls such as `AscendC::Mul`, `AscendC::Cast`, `AscendC::ReduceSum`, `AscendC::Sigmoid`, `AscendC::Sqrt`, `AscendC::Duplicate`, `AscendC::Adds`, and `AscendC::Muls` defeat the Reg-native path.
- Use `__simd_vf__` Reg wrappers for vector compute and call them through `asc_vf_call` from `__aicore__` wrappers.

## Reg Tail Masks

- Reg masks are element counts, not bytes.
- Tail stores must use the same logical tail mask as compute. A masked compute followed by an unmasked store can overwrite padded UB contents.
- For float compute lanes over B16 data, use the float lane count pattern unless target exemplars prove a different valid shape.

## Reg Scalar Reductions

- Store scalar reduction results in 32B slots, e.g. `reduceElems = 32 / sizeof(float)`.
- Use `UpdateMask<float>(1)` for scalar arithmetic on reduction slots.
- Avoid `LocalTensor::GetValue()` to pull a Reg-produced scalar into host-style scalar code. Keep finalization and broadcast in Reg wrappers using `Div`, `Mul`, and `Duplicate`.

## Reg Cast Dist Modes

- B16 input to float should use `LoadDist::DIST_UNPACK_B16`, `Cast<float, T, trait>`, and `StoreDist::DIST_NORM_B32`.
- Float to B16 output should use `LoadDist::DIST_NORM`, `Cast<T, float, trait>`, and `StoreDist::DIST_PACK_B32`.
- Missing `CastTrait` fields or wrong dist modes are common compile or accuracy risks.
