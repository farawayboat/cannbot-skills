---
title: AscendC C API Reg矢量类型转换、归约与特殊运算
ID: wiki_static_ascendc_guide_api_c_api_reg_vector_cast_reduce_special
tags: [ascendc, api, c-api, cast, reduce, relu]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/c_api/reg/reg_vector/", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md#Reg矢量计算"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC C API Reg矢量类型转换、归约与特殊运算

本文覆盖reg_vector的三类专用接口：类型转换（Cast/Pack/Unpack）、归约运算（Reduce/PairReduce）和特殊运算（ReLU/Squeeze/MemBar等）。

## 类型转换

### 整数→浮点

| 接口 | 功能 |
|------|------|
| asc_int82half | int8_t → half |
| asc_int82int16 | int8_t → int16_t |
| asc_int82int32 | int8_t → int32_t |
| asc_int162float | int16_t → float |
| asc_int162half | int16_t → half |
| asc_int162int32 | int16_t → int32_t |
| asc_int162uint32 | int16_t → uint32_t |
| asc_int162uint8 | int16_t → uint8_t |
| asc_int322float | int32_t → float |
| asc_int322int16 | int32_t → int16_t |
| asc_int322int64 | int32_t → int64_t |
| asc_int322uint16 | int32_t → uint16_t |
| asc_int322uint8 | int32_t → uint8_t |
| asc_int642float | int64_t → float |
| asc_int642int32 | int64_t → int32_t |

### 浮点→整数/低精度

| 接口 | 功能 |
|------|------|
| asc_float2bfloat16 | float → bfloat16_t |
| asc_float2half | float → half |
| asc_float2int16 | float → int16_t |
| asc_float2int32 | float → int32_t |
| asc_float2int64 | float → int64_t |
| asc_float2e4m3 | float → fp8_e4m3fn_t |
| asc_float2e5m2 | float → fp8_e5m2 |
| asc_float2hif8 | float → hifloat8_t |

### 低精度→浮点/整数

| 接口 | 功能 |
|------|------|
| asc_uint82half | uint8_t → half |
| asc_uint82uint16 | uint8_t → uint16_t |
| asc_uint82uint32 | uint8_t → uint32_t |
| asc_uint162uint32 | uint16_t → uint32_t |
| asc_uint162uint8 | uint16_t → uint8_t |
| asc_uint322int16 | uint32_t → int16_t |
| asc_uint322uint16 | uint32_t → uint16_t |
| asc_uint322uint8 | uint32_t → uint8_t |

### half/bfloat16互转与FP4

| 接口 | 功能 |
|------|------|
| asc_half2float | half → float |
| asc_half2bf16 | half → bfloat16_t |
| asc_half2int16 | half → int16_t |
| asc_half2int32 | half → int32_t |
| asc_half2int8 | half → int8_t |
| asc_half2uint8 | half → uint8_t |
| asc_half2int4x2 | half → int4x2_t |
| asc_half2hif8 | half → hifloat8_t |
| asc_hif82half | hifloat8_t → half |
| asc_bfloat162float | bfloat16_t → float |
| asc_bfloat162half | bfloat16_t → half |
| asc_bfloat162int32 | bfloat16_t → int32_t |
| asc_bfloat162e1m2x2 | bfloat16_t → fp4x2_e1m2_t |
| asc_bfloat162e2m1x2 | bfloat16_t → fp4x2_e2m1_t |
| asc_e1m2x22bfloat16 | fp4x2_e1m2_t → bfloat16_t |
| asc_e2m1x22bfloat16 | fp4x2_e2m1_t → bfloat16_t |
| asc_e4m32float | fp8_e4m3fn_t → float |
| asc_e5m22float | fp8_e5m2 → float |
| asc_int4x22half | int4x2_t → half |
| asc_int4x22bfloat16 | int4x2_t → bfloat16_t |
| asc_int4x22int16 | int4x2_t → int16_t |

### Pack/Unpack

| 接口 | 功能 |
|------|------|
| asc_pack | 选取元素低N位写入dst低半/高半部分 |
| asc_unpack | 矢量解包操作 |

## 归约运算

| 接口 | 功能 |
|------|------|
| asc_reduce_sum | 所有参与元素求和，结果存dst最低位 |
| asc_reduce_max | 所有参与元素求最大值 |
| asc_reduce_min | 所有参与元素求最小值 |
| asc_reduce_sum_datablock | 每个DataBlock求和 |
| asc_reduce_max_datablock | 每个DataBlock求最大值 |
| asc_reduce_min_datablock | 每个DataBlock求最小值 |
| asc_pair_reduce_sum | 相邻奇偶元素求和 |

## 特殊运算

| 接口 | 功能 |
|------|------|
| asc_relu | 逐元素ReLU：max(src, 0) |
| asc_leakyrelu | 逐元素LeakyReLU |
| asc_prelu | src0>0直接输出，否则src0*src1 |
| asc_sqrt | 逐元素平方根 |
| asc_ln | 逐元素自然对数 |
| asc_squeeze | mask有效元素连续复制到dst |
| asc_unsqueeze | mask解压缩输出到dst |
| asc_update_mask | 根据value生成掩码寄存器值 |
| asc_truncate | 浮点截断到整数位 |
| asc_mem_bar | Reg计算内不同流水线间同步 |
| asc_clear_ar_spr | 清理AR寄存器（asc_squeeze使用） |
| asc_create_mask | 根据入参生成掩码寄存器 |
| asc_create_iter_reg | 初始化地址寄存器 |
| asc_cumulative_histogram | 直方图累计统计 |
| asc_frequency_histogram | 直方图频率统计 |

## 与其他API的关系

- 类型转换与 [[wiki/static/ascendc/guide/api/vector_cast.md]] 功能对应但操作reg而非LocalTensor
- 归约运算与 [[wiki/static/ascendc/guide/api/supplements.md]] 中的ReduceMax/Min/Sum上层接口对应
- asc_mem_bar 与 [[wiki/static/ascendc/guide/api/c_api_infra.md]] 中的sync接口互补

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/reg/reg_vector/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md]]