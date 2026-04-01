# Iteration 2 Integration Report - AddRmsNormCustom

## Integration Summary

**Goal**: Integrate full-load (NEED_CHUNK=0) and chunked (NEED_CHUNK=1) TilingKey variants into the main operator code.

**Status**: Compilation PASS | Partial precision issues for large hiddenSize

## Changes Made

### 1. TilingKey Definition (`op_kernel/arch32/add_rms_norm_tiling_key.h`)

- **Before (Iter1)**: Only `NEED_CHUNK=1` declared and compiled
- **After (Iter2)**: Both `NEED_CHUNK=0` and `NEED_CHUNK=1` declared and compiled
- Kernel binary now contains two variants: `_1` (NEED_CHUNK=0) and `_257` (NEED_CHUNK=1)

### 2. Tiling Logic (`op_host/arch32/add_rms_norm_tiling.cpp`)

- **Before (Iter1)**: `needChunkVal` forced to 1 for all shapes
- **After (Iter2)**: Dynamic selection based on `CalcTotalBufferSize` vs UB capacity
- `CalcTotalBufferSize` updated to reflect actual simultaneous buffer allocation (no reuse assumed)
- Added `UB_SAFETY_MARGIN` (2048 bytes) for TPipe overhead and alignment
- `REDUCE_TMP_MIN_SIZE` increased from 4096 to 8192 bytes for larger ReduceSum counts
- `ASCENDC_TPL_SEL_PARAM(context, dTypeX, needChunkVal)` passes dynamic `needChunkVal`

### 3. Kernel Implementation (`op_kernel/arch32/add_rms_norm.h`)

- **Full-load path (NEED_CHUNK=0)**: TPipe and TBuf allocated once outside row loop. Single-pass computation per row.
- **Chunked path (NEED_CHUNK=1)**: Per-row TPipe allocation (proven stable pattern from Iter1). Two-pass algorithm with PipeBarrier synchronization.
- Both paths: ReduceSum temp buffer increased to 8192 bytes
- Both paths: `gmRstd.SetValue()` for rstd output

### 4. Installation Fix

Discovered that `build.sh --st` / `.run --install-path` does NOT reliably update the `libcust_opmaster_rt2.0.so` tiling library in the `opp/vendors/` path. Manual copy is required after install for the tiling changes to take effect.

## Verification Results

### Compilation

| Check | Status |
|-------|--------|
| Host libs (cust_optiling, cust_opapi, cust_op_proto) | PASS |
| Kernel binary generated | PASS |
| Kernel contains NEED_CHUNK=0 variant (_1) | PASS |
| Kernel contains NEED_CHUNK=1 variant (_257) | PASS |
| Package (custom_opp_ubuntu_aarch64.run) generated | PASS |

### NPU Precision Tests (fp16)

| Shape | NEED_CHUNK | y | x | Status |
|-------|------------|---|---|--------|
| [4, 128] | 0 | PASS | PASS | PASS |
| [4, 128] (subnormal gamma) | 0 | PASS | PASS | PASS |
| [2, 4, 64] | 0 | PASS | PASS | PASS |
| [4, 128] (large x2) | 0 | PASS | PASS | PASS |
| [2, 3, 64] (mixed sign) | 0 | PASS | PASS | PASS |
| [4, 128] (neg x2) | 0 | PASS | PASS | PASS |
| [8, 1] | 0 | PASS | PASS | PASS |
| [2, 4, 4] | 0 | PASS | PASS | PASS |
| [1, 1, 128] | 0 | PASS | PASS | PASS |
| [2, 128, 256] | 0 | PASS | PASS | PASS |
| [4, 512, 1024] | 0 | FAIL | PASS | **FAIL** |
| [1, 1, 8192] | 0 | FAIL | PASS | **FAIL** |
| [1, 4, 16384] | 1 | FAIL | FAIL | **FAIL** |
| [2, 32, 32768] | 1 | FAIL | FAIL | **FAIL** |

**Pass rate**: 10/14 (71%)

### Failure Analysis

The 4 failing test cases all involve large `hiddenSize` values (>= 1024). The failures are **precision errors** (non-zero actual values that differ from expected), NOT "all zeros" or kernel dispatch failures. Root cause analysis:

1. **[4,512,1024]** - Full-load mode. y mismatches ~28%, x is correct. The invRms scalar computation may lose precision for large element counts.
2. **[1,1,8192]** - Full-load mode. y has ~25% mismatches, x passes. Pattern consistent with precision loss in the normalization scaling step.
3. **[1,4,16384]** - Chunked mode. y almost entirely wrong, x has minor mismatches (768/65536). The multi-chunk accumulation of sumSquare may introduce precision errors.
4. **[2,32,32768]** - Chunked mode. Both y and x have significant mismatches. Very large hiddenSize stresses the two-pass algorithm.

**Recommended next steps**: Precision debugging with `ascendc-precision-debug` skill, focusing on:
- ReduceSum accuracy for large element counts
- Float32 intermediate precision for invRms computation
- Multi-chunk sumSquare accumulation accuracy

## Key Findings

1. **opc compiler successfully compiles both NEED_CHUNK=0 and NEED_CHUNK=1 variants** when TPipe is allocated outside the row loop for full-load mode.
2. **Install script has a library caching bug** - `libcust_opmaster_rt2.0.so` may not be updated properly. Manual copy to `opp/vendors/` path is needed.
3. **ReduceSum temp buffer of 4096 bytes is too small** for element counts >= 8192. Increased to 8192.
4. **CalcTotalBufferSize must match actual allocation** - the original design doc assumed buffer reuse, but the kernel allocates all buffers simultaneously.
5. **Large hiddenSize precision issues** exist in both full-load and chunked modes, requiring separate precision investigation.
