# Kernel Patterns

The `kernels/` directory is not just a sample folder. It is the repository's pattern library for legal DSL usage and stable implementation shapes.

## 1. How to use the kernel catalog

Use existing kernels to answer questions like:

- what is the shortest legal matmul baseline
- how should a cube -> vec handoff look
- how should tail writeback be handled
- how are fp8 casts currently modeled
- what does a multi-stage pipeline look like in this DSL

Do not copy a kernel body mechanically into a new kernel. Start from the target formula and borrow only the patterns that are justified by that formula.

## 2. Shortest correctness baselines

Study these first:

- `kernels/a5/matmul_float_mmad.py`
  - shortest pure cube matmul path
- `kernels/a5/matmul_e5m2_shortcut.py`
  - float8 input matmul with float output
- `kernels/a5/matmul_kmkn_fp32_out.py`
  - native `KM @ KN -> MN` layout

## 3. Cube -> vec postprocess patterns

These are useful when the matmul result needs vector work before final writeback.

- `kernels/a5/basic_cube_vec_mix.py`
  - `abs(matmul) + 1`
- `kernels/a5/matmul_rowwise_norm.py`
  - rowwise reduction plus broadcast divide
- `kernels/a5/matmul_rowwise_norm_large_nk.py`
  - two-pass normalization for larger shapes

Use these when the output transform is naturally vec-side and does not need to be fused back into cube immediately.

## 4. Vec -> cube preprocess patterns

These fit formulas where an operand must be transformed before matmul:

- `kernels/a5/vec_cube_abs_sqrt_matmul.py`
- `kernels/a5/vec_cube_abs_sqrt_matmul_nz.py`
- `kernels/a5/recompute_wu_cube_vec.py`

Common ideas:

- compute in UB
- cast or repack if needed
- publish to L1 with `ub_to_l1_nd2nz` or `ub_to_l1_nz`
- consume from cube-side matmul

## 5. Multi-stage mixed pipeline patterns

These show how to combine more than one handoff:

- `kernels/a5/vec_cube_vec_scale2_abs_add1_matmul.py`
  - vec preprocess -> cube -> vec postprocess
- `kernels/a5/cube_vec_atomic_add_two_outputs.py`
  - mixed pipeline with dual outputs and atomics

These are the right files to study when a new formula cannot be expressed as one pure stage.

## 6. Streaming and lookahead pattern

The most advanced retained example is:

- `kernels/a5/test_mla_entire.py`

What it demonstrates:

- one-tile lookahead scheduling
- delayed consumer lifetime
- streamed `row_max` and `row_sum`
- vec and cube cooperation without round-tripping intermediate state to GM

Read this file only after you are comfortable with the smaller mixed kernels.

## 7. Pure vec and micro patterns

Useful files:

- `kernels/a5/vec_unaligned_gm_to_ub_pad.py`
- `kernels/a5/micro_cast_fp8_pack4_dual.py`

These kernels answer questions such as:

- how to write a pure vec kernel
- how to work with scalar extraction via `single()`
- how to handle unaligned widths
- how fp8 pack4 writeback works in micro code

## 8. Pattern selection guide

If your target kernel is:

- shortest pure matmul: start from `matmul_float_mmad.py`
- cube matmul plus vec epilogue: start from `basic_cube_vec_mix.py`
- vec preprocessing before matmul: start from `vec_cube_abs_sqrt_matmul.py`
- two mixed stages: start from `vec_cube_vec_scale2_abs_add1_matmul.py`
- advanced streamed attention-like path: study `test_mla_entire.py`

## 9. Supporting notes

Two repository files are specifically meant to complement the kernel catalog:

- `agent/references/examples/kernel-catalog.md`

Use it alongside the source files when deriving new kernels.
