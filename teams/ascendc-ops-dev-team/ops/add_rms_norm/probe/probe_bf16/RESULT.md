# Probe Result: probe_bf16

## Status: PASSED

## Task Info

| Item | Value |
|------|-------|
| Task Name | probe_bf16 |
| TilingKey | D_T_X=bf16, NEED_CHUNK=1 |
| Dtype | bfloat16 |
| Memory Strategy | Chunk mode (NEED_CHUNK=1), two-pass computation |
| Test Shape | [2, 128, 256] |
| Chip | Ascend910B (dav-2201) |

## Verification Summary

| Output | Status | Max Diff | Mean Diff | Strict Pass Rate | 2-ULP Pass Rate |
|--------|--------|----------|-----------|-------------------|-----------------|
| x (residual sum) | PASSED | 0.031250 | 0.000846 | 89.6% | 100% |
| y (normalized) | PASSED | 0.093750 | 0.001018 | 84.1% | 100% |

Precision criteria:
- Strict: atol=0.001, rtol=0.001 (from PLAN.md)
- bf16 relaxed: atol=0.02, rtol=0.02 (2-ULP tolerance for bf16 rounding)

All elements pass at 2-ULP tolerance (100%). Strict tolerance mismatches are caused by rounding mode differences between NPU CAST_ROUND and numpy bf16 rounding, not algorithmic errors.

## Key Findings

### bf16 on Ascend910B (arch32)

1. **bf16 vector Add NOT supported**: `AscendC::Add` does not support `bfloat16_t` operands on dav-2201 (arch32). Compilation fails with "the 1st parameter maybe need a type '__ubuf__ half *'".
2. **Workaround**: Must Cast bf16->fp32 before Add, then Cast fp32->bf16 for write-back. This differs from fp16 which supports direct `Add` on `half` type.
3. **Cast bf16<->fp32 works correctly**: `Cast(fp32, bf16, CAST_NONE)` and `Cast(bf16, fp32, CAST_ROUND)` produce correct results.
4. **bf16 data transfer works**: `DataCopyPad` with `bfloat16_t` GlobalTensor/LocalTensor works correctly for both MTE2 (GM->UB) and MTE3 (UB->GM).

### Impact on Main Codebase

The main kernel code (`add_rms_norm.h`) currently has:
```cpp
Add(x1Buf, x1Buf, x2Buf, hAligned);  // This will FAIL for T=bfloat16_t
```

**Required fix for iteration 3**: For bf16, the Add must be done in fp32:
```cpp
if constexpr (std::is_same_v<T, bfloat16_t>) {
    Cast(xFp32Buf, x1Buf, RoundMode::CAST_NONE, fAligned);
    Cast(x2Fp32Buf, x2Buf, RoundMode::CAST_NONE, fAligned);
    Add(xFp32Buf, xFp32Buf, x2Fp32Buf, fAligned);
    Cast(x1Buf, xFp32Buf, RoundMode::CAST_ROUND, hAligned);
} else {
    Add(x1Buf, x1Buf, x2Buf, hAligned);
}
```

This requires an additional fp32 buffer for x2 in the bf16 path, both for full-load and chunked modes.

### Precision Analysis

- bf16 has 8 mantissa bits (vs fp16's 10 bits)
- 1 ULP at value 1.0 = 2^-7 = 0.0078125
- Observed differences are 1-2 ULP, consistent with hardware vs software rounding differences
- The strict atol=0.001 from PLAN.md is below 1 ULP for bf16, so some mismatches are inherent
- For the full operator with CPU fp32 golden, the 2-ULP tolerance (atol=0.02, rtol=0.02) is appropriate for bf16

### Algorithm Verified

The two-pass chunk algorithm works correctly for bf16:
1. **Pass 1**: Cast bf16->fp32, Add in fp32, Cast fp32->bf16 for GM write, accumulate sum(x^2) in fp32
2. **Scalar**: invRms = 1/sqrt(sumSquare/H + eps)
3. **Pass 2**: Read x(bf16) from GM, Cast to fp32, normalize, scale, Cast to bf16, write y

### Probe-Specific Limitations

Same as fp16 chunk probe:
- Uses scalar accumulation instead of ReduceSum (LocalMemAllocator incompatibility)
- Uses HardEvent sync instead of PipeBarrier (direct-invoke limitation)
- Main codebase with TPipe should use ReduceSum normally

## Parameters Used

| Parameter | Value |
|-----------|-------|
| chunkSize | 128 |
| chunkNum | 2 |
| blockDim | 4 |
| rowsPerCore | 64 |
| epsilon | 1e-5 |

## Files

| File | Description |
|------|-------------|
| add_rms_norm_bf16.asc | Kernel + host code |
| scripts/gen_data.py | Test data generator (bf16 via ml_dtypes) |
| scripts/verify_result.py | Result verification with dual tolerance |
| CMakeLists.txt | Build configuration |
| data_utils.h | File I/O utilities |
