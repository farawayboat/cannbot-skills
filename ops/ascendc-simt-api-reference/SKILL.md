---
name: ascendc-simt-api-reference
description: "AscendC SIMT API 参考知识库。提供 SIMT 专有 API 的分类索引和详细参考，涵盖同步、数学、精度转换、比较、原子操作、Warp、类型转换、向量构造、Cache、调测接口和内置宏等 11 大类。触发：查询 SIMT API 用法、确认 SIMT API 函数签名、查阅 SIMT API 参数和返回值时。"
---

# AscendC SIMT API 参考知识库

本 skill 提供 AscendC SIMT 编程范式中所有专有 API 的分类索引和详细参考文档。SIMT API 基于 AI Core 硬件能力，通过 `AscendC::Simt::VF_CALL` 启动 SIMT VF 子任务，每 32 个线程组成一个 Warp，Warp 内每个线程称为 Lane（编号 0~31）。

## 头文件包含

```cpp
#include "simt_api/asc_simt.h"       // 通用（非half/bfloat16/fp8类型）
#include "simt_api/asc_fp16.h"       // half/half2类型API
#include "simt_api/asc_bf16.h"       // bfloat16/bfloat16x2_t类型API
#include "simt_api/asc_fp8.h"        // hifloat8x2_t/float8_e4m3x2_t/float8_e5m2x2_t类型API
```

## API 分类索引表

| 类别 | 参考文件 | 功能概述 | 头文件 |
|------|----------|----------|--------|
| 总览与核函数 | `overview.md` | VF启动机制、头文件、混合编程辅助函数 | common_functions.h |
| 同步函数 | `sync-api.md` | asc_syncthreads/asc_threadfence/asc_threadfence_block | device_sync_functions.h |
| 数学函数 | `math-api.md` | 三角/指数/对数/幂/误差/特殊/基础算术/整数工具 | math_functions.h |
| 精度转换 | `precision-api.md` | rintf/roundf/floorf/ceilf/truncf 及half版本 | math_functions.h |
| 比较函数 | `compare-api.md` | isfinite/isnan/isinf 及half版本 | math_functions.h |
| 原子操作 | `atomic-api.md` | add/sub/exch/max/min/inc/dec/cas/and/or/xor | device_atomic_functions.h |
| Warp函数 | `warp-api.md` | all/any/ballot/activemask/shfl/shfl_up/down/xor/reduce | device_warp_functions.h |
| 类型转换 | `type-convert-api.md` | float/half/bf16/int间转换（含舍入模式） | device_functions.h |
| 向量构造 | `vector-api.md` | make_int2/float2/half2/bfloat162等 | vector_functions.h |
| Cache Hints | `cache-api.md` | asc_ldcg/asc_ldca/asc_stcg/asc_stwt | device_functions.h |
| 调测接口 | `debug-api.md` | printf/assert/__trap | asc_simt.h |
| 内置宏 | `macro-api.md` | 特殊值(INF/NAN/MAX/MIN)、数学常数(pi/e/ln2等) | asc_simt.h/asc_fp16.h/asc_bf16.h |

## 查询方式

按类别查询 -> 打开对应的 reference 文件 -> 先看索引快速参考表，再定位到具体函数详情章节。

1. **需要了解 SIMT VF 启动机制或混合编程辅助** -> `overview.md`
2. **线程同步、内存可见性** -> `sync-api.md`
3. **数学运算（三角、指数、对数等）** -> `math-api.md`
4. **取整/精度转换（rint, round, floor, ceil, trunc）** -> `precision-api.md`
5. **判断 NaN/Inf/有限数** -> `compare-api.md`
6. **原子操作（加/减/交换/比较/CAS等）** -> `atomic-api.md`
7. **Warp 内数据交换和归约** -> `warp-api.md`
8. **浮点类型间转换（含舍入模式 _rn/_rz/_rd/_ru/_rna/_sat）** -> `type-convert-api.md`
9. **向量类型构造（make_int2/float2等）** -> `vector-api.md`
10. **带缓存策略的 GM 数据访问** -> `cache-api.md`
11. **调试输出（printf/assert/trap）** -> `debug-api.md`
12. **特殊值常量和数学常数宏** -> `macro-api.md`

## SIMD/SIMT API 差异速查

SIMT API 是 SIMT VF 子任务中使用的线程级 API，与 SIMD 层面的矢量 API 有本质区别：

| 维度 | SIMD API (AscendC矢量接口) | SIMT API |
|------|---------------------------|----------|
| 编程模型 | 单线程指令级并行 | 多线程数据并行（Warp=32线程） |
| 数据组织 | LocalTensor/GlobalTensor | __gm__/__ubuf__ 裸指针 |
| 内存空间 | UB/GM Tensor | __ubuf__/__gm__ 指针直接访问 |
| 同步机制 | 无（单线程顺序执行） | asc_syncthreads/asc_threadfence |
| 归约方式 | BlockReduceMax等（datablock归约） | asc_reduce_add/max/min（Warp级归约） |
| 数据交换 | 无（单线程） | asc_shfl/shfl_up/down/xor（Warp shuffle） |
| 类型转换 | DataCopy等（矢量级） | __float2half/__half2float等（线程级） |
| 函数修饰 | __aicore__ | __simt_vf__ |
| 启动方式 | 算子Process()直接调用 | asc_vf_call启动VF子任务 |
| 线程索引 | 无 | threadIdx.x/y/z + blockIdx.x/y/z |
| 原子操作 | 无 | asc_atomic_xxx（UB/GM原子操作） |