---
title: AscendC SIMT 类型转换、向量构造与Cache Hint API
ID: wiki_static_ascendc_guide_api_simt_type_cache
tags: [ascendc, api, simt, type-conversion, vector-construct, cache-hints]
sources: ["raw/static/ascendc/asc-devkit/docs/api/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC SIMT 类型转换、向量构造与Cache Hint API

类型转换支持float/half/bfloat16与整型之间的互转（带多种舍入模式），向量构造创建int2/3/4、float2/3/4等复合类型，Cache Hint控制Load/Store的缓存策略。

## 类型转换

舍入模式后缀：`_rn`（最近偶数）、`_rz`（向零）、`_rd`（向下）、`_ru`（向上）、`_rna`（远离零）、`_ro`（最近奇数）。

### float → half/bfloat16/整型

| 接口 | 功能 |
|------|------|
| __float2half(_rn/_rz/_rd/_ru/_rna/_ro) | float→half |
| __float2bfloat16(_rn/_rz/_rd/_ru/_rna) | float→bfloat16 |
| __float2uint/_int/_ull/_ll(_rn/_rz/_rd/_ru/_rna) | float→各整型 |

### half → float/bfloat16/整型

| 接口 | 功能 |
|------|------|
| __half2float | half→float |
| __half2bfloat16(_rn/_rz/_rd/_ru/_rna) | half→bfloat16 |
| __half2uint/_int/_ull/_ll(_rn/_rz/_rd/_ru/_rna) | half→各整型 |

### bfloat16 → float/half/整型

| 接口 | 功能 |
|------|------|
| __bfloat162float | bfloat16→float |
| __bfloat162half(_rn/_rz/_rd/_ru/_rna) | bfloat16→half |
| __bfloat162uint/_int/_ull/_ll(_rn/_rz/_rd/_ru/_rna) | bfloat16→各整型 |

### 整型 → float/half/bfloat16

| 接口 | 功能 |
|------|------|
| __uint/_int/_ull/_ll → 2float/_half/_bfloat16(_rn/_rz/_rd/_ru/_rna) | 各整型→浮点 |

### 位重解释

| 接口 | 功能 |
|------|------|
| __int_as_float / __uint_as_float | 整数位→浮点 |
| __float_as_int / __float_as_uint | 浮点位→整数 |

## 向量类型构造

| 接口 | 功能 |
|------|------|
| make_float2/3/4 | 从float创建float2/3/4向量 |
| make_int2/3/4 / make_uint2/3/4 | int/uint向量 |
| make_short2/3/4 / make_ushort2/3/4 | short/ushort向量 |
| make_char2/3/4 / make_uchar2/3/4 | char/uchar向量 |
| make_long2/3/4 / make_ulong2/3/4 | long/ulong向量 |
| make_longlong2/3/4 / make_ulonglong2/3/4 | longlong向量 |
| make_half2 | half2向量 |
| make_bfloat162 | bfloat16x2向量 |

## Cache Hint（Load/Store）

| 接口 | 功能 |
|------|------|
| asc_ldcg | 从L2 Cache加载，未命中则从Global Memory预加载至L2 |
| asc_ldca | 从Data Cache→L2 Cache→Global Memory逐级查找 |
| asc_stcg | 存储至Global Memory并缓存至L2（不缓存Data Cache） |
| asc_stwt | 存储至Global Memory并缓存至Data Cache和L2 |

参考文档