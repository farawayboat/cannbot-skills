---
title: AscendC C API UB层类型转换/规约/数据操作
ID: wiki_static_ascendc_guide_api_c_api_vector_compute_cast_reduce_manip
tags: [ascendc, api, c-api, vector-compute, cast, reduce, data-manipulation]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_datablock_reduce_sum.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_repeat_reduce_sum.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_pair_reduce_sum.md lines 1-50", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_reduce.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_brcb.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_bfloat162float.md lines 1-50", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_float2half.md lines 1-50", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_half2float.md lines 1-50", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_gather.md lines 1-50", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md lines 50-100"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC C API UB层类型转换/规约/数据操作

本文汇总 C API **vector_compute** 模块中 UB 层（`__ubuf__` 地址）的类型转换、规约运算和数据操作接口。这些 API 操作 Unified Buffer 指针，与同名 reg_vector 寄存器层 API 是不同执行层级。

## 类型转换

### bfloat16 ↔ float/int32

| 接口 | 功能 |
|---|---|
| `asc_bfloat162float` | bfloat16_t → float |
| `asc_bfloat162int32` | bfloat16_t → int32_t |
| `asc_float2bf16` | float → bfloat16_t |

### float ↔ half/int

| 接口 | 功能 |
|---|---|
| `asc_float2float` | float → float（精度调整） |
| `asc_float2half` | float → half |
| `asc_float2int16` | float → int16_t |
| `asc_float2int32` | float → int32_t |
| `asc_float2int64` | float → int64_t |
| `asc_half2float` | half → float |
| `asc_half2int4` | half → int4b_t |
| `asc_half2int8` | half → int8_t |
| `asc_half2int16` | half → int16_t |
| `asc_half2int32` | half → int32_t |
| `asc_half2uint8` | half → uint8_t |

### int ↔ half/float

| 接口 | 功能 |
|---|---|
| `asc_int42half` | int4b_t → half |
| `asc_int82half` | int8_t → half |
| `asc_uint82half` | uint8_t → half |
| `asc_int162float` | int16_t → float |
| `asc_int162half` | int16_t → half |
| `asc_int322float` | int32_t → float |
| `asc_int322int16` | int32_t → int16_t |
| `asc_int322int64` | int32_t → int64_t |
| `asc_int642float` | int64_t → float |
| `asc_int642int32` | int64_t → int32_t |

## 规约运算

UB 层规约在 Unified Buffer 上执行，分为 DataBlock级、Repeat级和Pair级三种粒度。全部 `PIPE_V`。

| 接口 | 功能 | 粒度 | 关键约束 |
|---|---|---|---|
| `asc_datablock_reduce_sum` | 每DataBlock内求和 | DataBlock(32B) | half溢出>65504饱和 |
| `asc_datablock_reduce_max` | 每DataBlock内取最大值 | DataBlock(32B) | 32B对齐 |
| `asc_datablock_reduce_min` | 每DataBlock内取最小值 | DataBlock(32B) | 32B对齐 |
| `asc_repeat_reduce_sum` | 每Repeat内求和 | Repeat | dst half时2B对齐，float时4B对齐 |
| `asc_repeat_reduce_max` | 每Repeat内取最大值 | Repeat | 同上 |
| `asc_repeat_reduce_min` | 每Repeat内取最小值 | Repeat | 同上 |
| `asc_pair_reduce_sum` | 相邻奇偶元素求和 | Pair | a1+a2, a3+a4,... |
| `asc_get_reduce_max_cnt` | 获取reduce_max结果计数 | 辅助 | — |
| `asc_get_reduce_min_cnt` | 获取reduce_min结果计数 | 辅助 | — |

`asc_reduce`：通用 gather mask 选取元素接口，支持 pattern_mode(1-7内置/0自定义)。不支持 `asc_set_vector_mask`。

## 数据操作

| 接口 | 功能 | 关键参数 |
|---|---|---|
| `asc_brcb` | 取8个数每个填充到DataBlock(32B) | dst_block_stride, dst_repeat_stride, repeat；不支持src==dst |
| `asc_duplicate` | 变量/立即数填充到矢量 | — |
| `asc_select` | 根据掩码从两源选取元素 | 配合asc_set_cmp_mask |
| `asc_gather` | 按偏移元素收集 | — |
| `asc_gather_datablock` | 按偏移DataBlock收集 | — |
| `asc_copy` | UB→UB数据搬运 | — |

## 与其他API的关系

- 概览与数据类型：[[wiki/static/ascendc/guide/api/c_api_overview.md]]
- reg_vector层Cast/Reduce/Special：[[wiki/static/ascendc/guide/api/c_api_reg_vector_cast_reduce_special.md]]
- UB层算术/融合/比较/逻辑：[[wiki/static/ascendc/guide/api/c_api_vector_compute_arith_fused_cmp_logic.md]]
- UB层Mask/排序/反量化/格式：[[wiki/static/ascendc/guide/api/c_api_vector_compute_mask_sort_dequant_format.md]]
- 标量/Cube/数据搬运：[[wiki/static/ascendc/guide/api/c_api_scalar_cube_datamove.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_datablock_reduce_sum.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_repeat_reduce_sum.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_pair_reduce_sum.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_reduce.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_brcb.md]]