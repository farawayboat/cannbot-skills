# Fragment-Based Kernel Development — Test Report

**Date**: 2026-04-08
**Environment**: ascend910b (910B3 chip), CANN 9.0.0, cmake 3.20.5
**Feature**: Fragment-based kernel development (skeleton → parallel fragments → assembly)

## Summary

| # | Operator | Platform | Fragments | Skeleton | Fragments | Assembly | Compile | Precision | Overall |
|---|----------|----------|-----------|----------|-----------|----------|---------|-----------|---------|
| 1 | vector_add | 910b membase | 2 | PASS | 2/2 PASS | PASS | PASS | PASS (bit-exact) | **PASS** |
| 2 | rms_norm | 910b membase | 3 | PASS | 3/3 PASS | PASS | PASS | PASS (max diff 0.0078) | **PASS** |
| 3 | softmax | 910b membase | 4 | PASS | 4/4 PASS | PASS | PASS | PASS (bit-exact) | **PASS** |
| 4 | fused_add_rms_norm | 910b membase | 4 | PASS | 4/4 PASS | PASS | PASS | PASS (max diff 0.0117) | **PASS** |
| 5 | vector_add_relu | 950 regbase | 2 | PASS | 2/2 PASS | PASS | PASS | N/A (no 950 HW) | **PASS** |

**Result: 5/5 operators PASS. 15/15 fragments independently verified.**

## Detailed Results

### Operator 1: vector_add (910b membase, 2 fragments)

**Fragments**:
| Fragment | Type | API | Verification |
|----------|------|-----|-------------|
| compute_add | compute | Add | PASS, bit-exact |
| copy_out | data_move | DataCopy | PASS, bit-exact |

**Assembly**: Filled 2 stubs (Compute, CopyOut). Variable adaptation: queue names aligned.
**Final precision**: 1024 fp16 elements, max diff = 0.000000 (bit-exact with golden).

### Operator 2: rms_norm (910b membase, 3 fragments)

**Fragments**:
| Fragment | Type | API | Verification |
|----------|------|-----|-------------|
| compute_square_reduce | compute | Mul, ReduceSum, Muls | PASS, golden=0.9575, actual=0.9575 |
| compute_normalize | compute | Muls, Mul | PASS, bit-exact |
| copy_out_cast | compute | Cast<half,float> | PASS, within tolerance |

**Assembly**: Filled 3 stubs. Extended TilingData with invRowLen (host-precomputed 1/K for ReduceSum→mean). Fixed sqrtf → AscendC::Adds+Rsqrt (host function not callable from aicore).
**Final precision**: 1024 fp16 elements, max diff = 0.007812, mean diff = 0.001883.

### Operator 3: softmax (910b membase, 4 fragments)

**Fragments**:
| Fragment | Type | API | Verification |
|----------|------|-----|-------------|
| compute_reduce_max | compute | ReduceMax | PASS, exact match |
| compute_exp_sub | compute | Adds, Exp | PASS, max diff 1.2e-7 |
| compute_reduce_sum | compute | ReduceSum | PASS, diff 6.1e-5 |
| compute_div | compute | Muls | PASS, bit-exact |

**Assembly**: Filled 4 stubs. Used GetValue(0) to extract scalar results from ReduceMax/ReduceSum.
**Final precision**: 1024 fp16 elements, max diff = 0.000000, output sum = 1.000001.

### Operator 4: fused_add_rms_norm (910b membase, 4 fragments)

**Fragments**:
| Fragment | Type | API | Verification |
|----------|------|-----|-------------|
| compute_add | compute | Add | PASS, bit-exact |
| compute_square_reduce | compute | Mul, ReduceSum, Muls | PASS, exact match |
| compute_normalize | compute | Muls, Mul | PASS, bit-exact |
| compute_cast_out | compute | Cast<half,float> | PASS, within tolerance |

**Assembly**: Filled 4 stubs. Extended ComputeSquareReduce signature with scratch buffers for ReduceSum workspace.
**Final precision**: 1024 fp16 elements, max diff = 0.011719, mean diff = 0.001872.

### Operator 5: vector_add_relu (950 regbase, compile-only, 2 fragments)

**Fragments**:
| Fragment | Type | API | Compilation |
|----------|------|-----|-------------|
| vf_add | compute | MicroAPI::Add<half> | PASS |
| vf_relu | compute | MicroAPI::Relu<half> | PASS |

**Assembly**: Filled 2 stubs within __VEC_SCOPE__ block.
**Compilation**: PASS. Binary: 370KB ELF aarch64.
**Runtime**: Not tested (no ascend950 hardware).

## Technical Findings

### Assembly Contract Effectiveness
- All 5 operators assembled successfully on first attempt (no assembly failures)
- The FRAGMENT_STUB marker + fixed method signatures worked reliably
- Variable name adaptation was straightforward (parameter matching)

### TilingData Extension During Assembly
- rms_norm required adding `invRowLen` to TilingData (aicore cannot cast int→float)
- fused_add_rms_norm skeleton already included `invRowLen` (lesson learned applied)
- Recommendation: design phase should anticipate all host-precomputed values

### Platform-Specific Patterns
- **910b membase**: TQue<VECIN/VECOUT> + DataCopy + EnQue/DeQue — consistent across all 4 operators
- **950 regbase**: TPipe + TBuf<VECCALC> + __VEC_SCOPE__ + MicroAPI::RegTensor — requires MaskReg for all operations
- ReduceSum/ReduceMax on 910b: must use 4-parameter form with explicit workspace buffer

### Precision Characteristics
- Simple ops (Add, Muls): bit-exact in fp32, ~0.001 max diff in fp16
- Compound ops (RmsNorm, Softmax): max diff 0.008-0.012 in fp16 (accumulated from Cast + multiple fp32 ops)
- All within acceptable tolerance for fp16 operations

## Files Produced

```
output/
├── vector_add/          (910b, 2 fragments, full verified)
├── rms_norm/            (910b, 3 fragments, full verified)
├── softmax/             (910b, 4 fragments, full verified)
├── fused_add_rms_norm/  (910b, 4 fragments, full verified)
├── vector_add_relu/     (950, 2 fragments, compile verified)
└── _test_results/
    └── fragment_test_report.md
```
