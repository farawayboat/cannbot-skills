---
title: AscendC SIMT 原子操作与Warp函数API
ID: wiki_static_ascendc_guide_api_simt_atomic_warp
tags: [ascendc, api, simt, atomic, warp, shfl]
sources: ["raw/static/ascendc/asc-devkit/docs/api/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC SIMT 原子操作与Warp函数API

原子操作保证多线程对同一地址的操作互斥，Warp函数实现Warp内线程间的数据交换与协同判断。

## 原子操作

对 Unified Buffer 或 Global Memory 执行不可分割的读写操作：

| 接口 | 功能 |
|------|------|
| asc_atomic_add | 原子加 |
| asc_atomic_sub | 原子减 |
| asc_atomic_exch | 原子赋值（交换） |
| asc_atomic_max | 原子求最大值 |
| asc_atomic_min | 原子求最小值 |
| asc_atomic_inc | 原子加1（超限归零） |
| asc_atomic_dec | 原子减1（超限归val） |
| asc_atomic_cas | 原子比较并赋值 |
| asc_atomic_and | 原子与（&） |
| asc_atomic_or | 原子或（|） |
| asc_atomic_xor | 原子异或（^） |

## Warp函数

Warp由32个线程组成，每个线程编号为LaneId（0-31）：

| 接口 | 功能 |
|------|------|
| asc_all | 判断所有活跃线程输入均不为0 |
| asc_any | 判断是否有活跃线程输入不为0 |
| asc_ballot | 判断每个活跃线程输入是否不为0 |
| asc_activemask | 查看Warp内线程活跃状态 |
| asc_shfl | 获取指定线程srcLane的var值 |
| asc_shfl_up | 获取向前偏移delta的线程值 |
| asc_shfl_down | 获取向后偏移delta的线程值 |
| asc_shfl_xor | 获取LaneId异或laneMask后的线程值 |
| asc_reduce_add | Warp内活跃线程求和 |
| asc_reduce_max | Warp内活跃线程求最大值 |
| asc_reduce_min | Warp内活跃线程求最小值 |

参考文档