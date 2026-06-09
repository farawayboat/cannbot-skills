---
title: AscendC C API UB层Mask控制/排序/反量化/格式转换
ID: wiki_static_ascendc_guide_api_c_api_vector_compute_mask_sort_dequant_format
tags: [ascendc, api, c-api, vector-compute, mask, sort, dequantize, transpose, format]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_set_cmp_mask.md lines 1-50", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_set_vector_mask.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_bitsort.md lines 1-80", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_mrgsort4.md lines 1-80", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_deq_int322half.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_transpose.md lines 1-50", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_transto5hd.md lines 1-80", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_log.md lines 1-50", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_rcp.md lines 1-50", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_rsqrt.md lines 1-50", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md lines 100-120"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC C API UB层Mask控制/排序/反量化/格式转换

本文汇总 C API **vector_compute** 模块中 UB 层（`__ubuf__` 地址）的 Mask控制、排序、反量化、格式转换和数学特殊运算接口。

## Mask控制

控制矢量计算的元素选取和掩码模式。

| 接口 | 功能 | 流水 | 关键参数 |
|---|---|---|---|
| `asc_set_cmp_mask` | 为asc_select设置掩码 | PIPE_V | sel_mask: Mask起始地址 |
| `asc_get_cmp_mask` | 获取cmp_mask | — | — |
| `asc_set_vector_mask` | 设置Normal/Counter模式Mask | PIPE_S | mask1:高位(Normal)/0(Counter); mask0:低位(Normal)/元素个数(Counter) |
| `asc_set_mask_count` | 切换Counter模式 | — | — |
| `asc_set_mask_norm` | 切换Normal模式 | — | — |
| `asc_get_rsvd_count` | 获取Counter模式剩余元素个数 | — | — |
| `asc_set_va_reg` | 地址序列与寄存器关联 | — | 配合transto5hd |
| `asc_set_deq_scale` | 设置DEQSCALAR寄存器值 | — | 配合deq_int322half |

## 排序运算

| 接口 | 功能 | 流水 | 关键参数 | 关键约束 |
|---|---|---|---|---|
| `asc_bitsort` | 位图排序(Score,Index)结构 | PIPE_V | src0=Score, src1=Index; repeat∈[0,255] | 每次迭代排序32元素; dst每次跳256B |
| `asc_mrgsort4` | 合并最多4条已排序队列 | PIPE_V | valid_bit: 3=2队列,7=3队列,15=4队列全部; repeat, len_0..3 | repeat>1需四队列长度一致+连续存储+valid_bit=15+if_exhausted=false |
| `asc_get_vms4_sr` | 获取mrgsort4后每队列已处理个数 | — | — | — |

`asc_bitsort` 支持类型：half, float。一次迭代排序 32 个元素，repeat 控制迭代次数。

`asc_mrgsort4` 按 score 降序合并队列，支持 half/float。valid_bit 决定参与合并的队列数。

## 反量化

| 接口 | 功能 | 公式 | 流水 |
|---|---|---|---|
| `asc_deq_int322half` | int32量化转half | `dst = Cast(src * scale)` | PIPE_V |
| `asc_deq_int162b8` | int16→int8/uint8(存上半/下半块) | — | PIPE_V |
| `asc_vdeq_int162b8` | int16→int8/uint8(矢量模式) | — | PIPE_V |
| `asc_set_deq_scale` | 设置反量化缩放因子 | 配合asc_deq_int322half | — |

`asc_deq_int322half` scale 值通过 `asc_set_deq_scale` 预先设置到 DEQSCALAR 寄存器。

## 格式转换/转置

| 接口 | 功能 | 流水 | 关键约束 |
|---|---|---|---|
| `asc_transpose` | 16×16矩阵块转置 | PIPE_V | 仅int16/uint16; 32B对齐; 单一+同步模式 |
| `asc_transto5hd` | NCHW→NC1HWC0格式转换 | PIPE_V | 三个变体: _b32/_b16/_b8; repeat∈[0,255]; _b8需dst_high_half/src_high_half; 配合asc_set_va_reg |

`asc_transto5hd` 单次 Repeat 处理 512B（16 DataBlock），stride 控制源/目标步进。

## 数学特殊运算

| 接口 | 功能 | 公式 | 流水 |
|---|---|---|---|
| `asc_sqrt` | 开方 | `dst = sqrt(src)` | PIPE_V |
| `asc_rsqrt` | 开方取倒数 | `dst = 1/sqrt(src)` | PIPE_V |
| `asc_rcp` | 取倒数 | `dst = 1/src` | PIPE_V |
| `asc_log` | 自然对数 | `dst = ln(src)` | PIPE_V |
| `asc_exp` | 自然指数 | `dst = e^src` | PIPE_V |
| `asc_relu` | 线性整流 | `dst = max(src, 0)` | PIPE_V |
| `asc_leakyrelu` | Leaky Relu | `dst = src>0 ? src : src*slope` | PIPE_V |

## 与其他API的关系

- 概览与数据类型：[[wiki/static/ascendc/guide/api/c_api_overview.md]]
- UB层算术/融合/比较/逻辑：[[wiki/static/ascendc/guide/api/c_api_vector_compute_arith_fused_cmp_logic.md]]
- UB层类型转换/规约/数据操作：[[wiki/static/ascendc/guide/api/c_api_vector_compute_cast_reduce_manip.md]]
- reg_vector层同名API（寄存器层）：[[wiki/static/ascendc/guide/api/c_api_reg_vector_cast_reduce_special.md]]
- 基础设施（sync/sys_var/atomic/struct）：[[wiki/static/ascendc/guide/api/c_api_infra.md]]
- C API Reg加载/存储：[[wiki/static/ascendc/guide/api/c_api_reg_load_store.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_bitsort.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_mrgsort4.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_deq_int322half.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_transpose.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/vector_compute/asc_transto5hd.md]]