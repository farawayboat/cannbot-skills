---
title: AscendC C API UB层矢量算术/融合/比较/逻辑运算
ID: wiki_static_ascendc_guide_api_c_api_vector_compute_arith_fused_cmp_logic
tags: [ascendc, api, c-api, vector-compute, arith, fused, compare, logic]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_add_relu.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_sub_relu.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_mul_add.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_mul_add_relu.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_fma.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_axpy.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_mul_cast_half2int8.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_add.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_eq.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_and.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md lines 16-50"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC C API UB层矢量算术/融合/比较/逻辑运算

本文汇总 C API **vector_compute** 模块中 UB 层（`__ubuf__` 地址）的算术、融合、比较和逻辑运算接口。这些 API 操作 Unified Buffer 指针，与同名 reg_vector 寄存器层 API 是**不同执行层级**。

所有接口支持三种调用模式：前n个数据计算（count）、高维切分计算（repeat/stride）、同步计算（sync）。通用约束：32字节对齐、地址重叠参考 [[wiki/static/ascendc/guide/api/c_api_overview.md]]。

## 融合运算

将多个运算合并为单条指令，减少中间结果往返。

| 接口 | 功能 | 公式 | 类型组合 |
|---|---|---|---|
| `asc_add_relu` | 求和+Relu | `dst = Relu(src0 + src1)` | half×3, float×3, int16×3, int8/int16/int16, half/float/float, int8/half/half |
| `asc_sub_relu` | 求差+Relu | `dst = Relu(src0 - src1)` | 同add_relu 6种组合 |
| `asc_mul_add` | 乘加（dst参与乘） | `dst = (src0 * dst) + src1` | half×3, float×3 |
| `asc_mul_add_relu` | 乘加+Relu | `dst = Relu((src0 * dst) + src1)` | half×3, float×3 |
| `asc_fma` | 融合乘加 | `dst = (src0 * src1) + dst` | half×3, float/half/half, float×3 |
| `asc_axpy` | 标量乘加 | `dst = src * value + dst` | half/half/half, float/half/half, float×3 |
| `asc_mul_cast_half2int8` | 乘法+类型转换 | `dst = Cast(src0 * src1)` (RINT+饱和) | half×2→int8 |
| `asc_mul_cast_half2uint8` | 乘法+转换 | 同上uint8版 | half×2→uint8 |

流水类型：全部 `PIPE_V`。产品支持：A3/A2 全支持。

## 基础算术

| 接口 | 功能 | 公式 |
|---|---|---|
| `asc_add` / `asc_add_scalar` | 求和 / 矢量+标量 | `dst = src0 + src1` / `dst = src + value` |
| `asc_sub` / `asc_sub_scalar` | 求差 / 矢量-标量 | `dst = src0 - src1` / `dst = src - value` |
| `asc_mul` / `asc_mul_scalar` | 求积 / 矢量*标量 | `dst = src0 * src1` / `dst = src * value` |
| `asc_div` | 按元素求商 | `dst = src0 / src1` |
| `asc_abs` | 取绝对值 | `dst = |src|` |
| `asc_max` / `asc_max_scalar` | 取最大值 | `dst = max(src0, src1)` / `dst = max(src, value)` |
| `asc_min` / `asc_min_scalar` | 取最小值 | `dst = min(src0, src1)` / `dst = min(src, value)` |
| `asc_exp` | 自然指数 | `dst = e^src` |

## 比较运算

输出 bit 位 1=真、0=假。全部 `PIPE_V`。

| 接口 | 功能 | 标量变体 |
|---|---|---|
| `asc_eq` | src0 == src1 | `asc_eq_scalar` |
| `asc_ne` | src0 != src1 | `asc_ne_scalar` |
| `asc_lt` | src0 < src1 | `asc_lt_scalar` |
| `asc_le` | src0 <= src1 | `asc_le_scalar` |
| `asc_gt` | src0 > src1 | `asc_gt_scalar` |
| `asc_ge` | src0 >= src1 | `asc_ge_scalar` |

## 逻辑/位运算

| 接口 | 功能 |
|---|---|
| `asc_and` | 按位与 |
| `asc_or` | 按位或 |
| `asc_not` | 按位取反 |
| `asc_shiftleft` | 每元素左移 |
| `asc_shiftright` | 每元素右移 |

## 与其他API的关系

- 概览与数据类型：[[wiki/static/ascendc/guide/api/c_api_overview.md]]
- reg_vector层同名API（寄存器层版本）：[[wiki/static/ascendc/guide/api/c_api_reg_vector_arith_cmp_logic.md]]
- reg_vector层Cast/Reduce/Special：[[wiki/static/ascendc/guide/api/c_api_reg_vector_cast_reduce_special.md]]
- UB层类型转换/规约/数据操作：[[wiki/static/ascendc/guide/api/c_api_vector_compute_cast_reduce_manip.md]]
- UB层Mask/排序/反量化/格式：[[wiki/static/ascendc/guide/api/c_api_vector_compute_mask_sort_dequant_format.md]]
- 标量/Cube/数据搬运：[[wiki/static/ascendc/guide/api/c_api_scalar_cube_datamove.md]]
- 基础设施：[[wiki/static/ascendc/guide/api/c_api_infra.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_add_relu.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_fma.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_mul_add_relu.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_axpy.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_mul_cast_half2int8.md]]