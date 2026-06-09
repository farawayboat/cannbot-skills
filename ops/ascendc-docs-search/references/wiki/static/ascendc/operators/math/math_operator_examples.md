---
title: 数学运算算子示例集
ID: wiki_static_ascendc_operators_math_math_operator_examples
tags: [operators, math, abs, ceil, cast, compare, exp, floor, log, pow, sqrt, truncate, vector-reduce]
sources: ["raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/README.md lines 1-8", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/12_math/README.md lines 1-25", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/12_math/00_abs/README.md lines 1-30", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/12_math/01_ceil/README.md lines 1-30", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/12_math/02_cast/README.md lines 1-30", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/12_math/03_compare/README.md lines 1-30", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/12_math/04_exp/README.md lines 1-30", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/12_math/05_floor/README.md lines 1-30", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/12_math/06_log/README.md lines 1-30", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/12_math/07_pow/README.md lines 1-30", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/12_math/08_sqrt/README.md lines 1-30", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/12_math/09_truncate/README.md lines 1-30", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/12_math/10_vector_reduce_max/README.md lines 1-30", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/12_math/11_vector_reduce_min/README.md lines 1-30", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/12_math/12_vector_reduce_sum/README.md lines 1-30"]
created: 2026-06-03
updated: 2026-06-03
---

# 数学运算算子示例集

本页面汇总 AscendC 数学运算算子示例（50+子目录），涵盖绝对值、取整、类型转换、比较、指数、对数、幂运算、开方、截断、向量规约等类别。

## 算子列表与核心规格

| 算子 | 输入类型 | 输出类型 | Shape | 核心API |
|---|---|---|---|---|
| Abs | float16/float/int32 | 同输入 | [8,2048] | `Abs(xLocal, yLocal)` |
| Ceil | float16/float | 同输入 | [8,2048] | `Ceil(xLocal, yLocal)` |
| Cast | float16→float/int32→float/int8→int16等 | 目标类型 | [8,2048] | `Cast(xLocal, yLocal, RoundMode)` |
| Compare | float16/float | float16/float/int8 | [8,2048] | `Compare(xLocal, yLocal, zLocal, CMPMODE)` |
| Exp | float16/float | float16/float | [8,2048] | `Exp(xLocal, yLocal)` |
| Floor | float16/float | 同输入 | [8,2048] | `Floor(xLocal, yLocal)` |
| Log | float16/float | 同输入 | [8,2048] | `Log(xLocal, yLocal)` |
| Pow | float16/float | 同输入 | [8,2048] | `Pow(xLocal, yLocal)` |
| Sqrt | float16/float | 同输入 | [8,2048] | `Sqrt(xLocal, yLocal)` |
| Truncate | float16 | float16 | [8,2048] | `Truncate(xLocal, yLocal)` |

### Cast — 类型转换

支持 float16↔float、int32↔float、int8↔int16 等转换。RoundMode 可选：`ROUND_NONE`、`ROUND_CEIL`、`ROUND_FLOOR`、`ROUND_ROUND`、`ROUND_TRUNCATE`。高精度→低精度时建议指定舍入模式。

### Compare — 比较运算

CMPMODE 可选：`CMP_GT`/`CMP_GE`/`CMP_LT`/`CMP_LE`/`CMP_NE`/`CMP_EQ`。输出类型可选 float16/float/int8。输入 shape `[8, 2048]`。

## Vector Reduce 规约算子

| 算子 | 输入 | 输出 | Shape | 核心API |
|---|---|---|---|---|
| ReduceMax | float16/float | float16/float | [1,2048] | `ReduceMax(xLocal, yLocal)` |
| ReduceMin | float16/float | float16/float | [1,2048] | `ReduceMin(xLocal, yLocal)` |
| ReduceSum | float16/float | float16/float | [1,2048] | `ReduceSum(xLocal, yLocal)` |

规约算子输入 shape `[1, 2048]`，输出 shape `[1, 1]`，实现沿指定维度的最大值/最小值/求和规约。

## 实现模式

所有算子遵循统一流水模式：
1. Init：获取 Tiling 参数（totalLength、tileNum）
2. CopyIn：从 GM 搬入数据到 UB
3. Compute：调用对应 AscendC API
4. CopyOut：从 UB 搬出结果到 GM
5. <<<>>> 调用执行

详细流水说明见 [[wiki/static/ascendc/guide/practice/vector_add_end_to_end.md]] 方式1。

## 交叉引用

- Add算子实战：[[wiki/static/ascendc/guide/practice/vector_add_end_to_end.md]]
- Tensor API参考：[[wiki/static/ascendc/guide/api/tensor_api.md]]
- 类型工具：[[wiki/static/ascendc/guide/api/utils_traits.md]]
- 融合算子实战：[[wiki/static/ascendc/guide/practice/fusion_operator_practice.md]]
- Transformer核心算子：[[wiki/static/ascendc/operators/transformer/attention_and_grouped_matmul.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/12_math/README.md]]