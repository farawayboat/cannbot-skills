---
name: ascendc-simt-api-reference
description: "AscendC SIMT API 导航与速查。提供 SIMT 专有 API 的分类索引、头文件映射和使用要点，引导开发者查阅 asc-devkit 获取完整 API 文档。触发：查询 SIMT API 分类、确认 SIMT API 头文件、了解 SIMT API 与 SIMD API 的差异时。"
---

# AscendC SIMT API 导航与速查

SIMT API 的完整函数签名、参数说明和返回值文档在 **asc-devkit** 仓库中维护。本 skill 提供分类索引、头文件映射和使用要点，帮助开发者快速定位所需 API，再通过 `ascendc-docs-search` skill 查阅 asc-devkit 获取官方文档。

> **查阅完整 API 文档**：使用 `ascendc-docs-search` skill，输入 API 名称即可获取 `asc-devkit/docs/api/SIMT-API/` 下的官方文档。

## 头文件包含

```cpp
#include "simt_api/asc_simt.h"       // 通用（非half/bfloat16/fp8类型）
#include "simt_api/asc_fp16.h"       // half/half2类型API
#include "simt_api/asc_bf16.h"       // bfloat16/bfloat16x2_t类型API
#include "simt_api/asc_fp8.h"        // hifloat8x2_t/float8_e4m3x2_t/float8_e5m2x2_t类型API
```

## API 分类索引表

| 类别 | asc-devkit 目录 | 功能概述 | 头文件 |
|------|-----------------|----------|--------|
| 总览与核函数 | `SIMT-API/概述.md` | VF启动机制、头文件、混合编程辅助函数 | common_functions.h |
| 同步与内存栅栏 | `SIMT-API/同步与内存栅栏/` | asc_syncthreads/asc_threadfence/asc_threadfence_block | device_sync_functions.h |
| 数学函数 | `SIMT-API/数学函数/` | 三角/指数/对数/幂/误差/特殊/基础算术/整数工具 | math_functions.h |
| 原子操作 | `SIMT-API/原子操作/` | add/sub/exch/max/min/inc/dec/cas/and/or/xor | device_atomic_functions.h |
| Warp函数 | `SIMT-API/Warp函数/` | all/any/ballot/activemask/shfl/shfl_up/down/xor/reduce | device_warp_functions.h |
| 地址空间谓词 | `SIMT-API/地址空间谓词函数/` | __isGlobal/__isShared/__isConstant/__isLocal | asc_simt.h |
| 地址空间转换 | `SIMT-API/地址空间转换函数/` | __cast_to_xxx 地址空间转换 | asc_simt.h |
| 访存函数 | `SIMT-API/访存函数/` | asc_ldcg/asc_ldca/asc_stcg/asc_stwt | device_functions.h |
| 协作组 | `SIMT-API/协作组/` | 协作组编程模型 | asc_simt.h |
| SIMT编程简介 | `SIMT-API/SIMT编程简介/` | SIMT编程概念和入门 | asc_simt.h |
| 混合编程简介 | `SIMT-API/SIMD与SIMT混合编程简介/` | SIMD/SIMT混合编程指导 | asc_simt.h |

## 查询方式

1. **本 skill 快速定位**：根据功能需求查上表，找到对应 asc-devkit 目录和头文件
2. **查阅官方文档**：使用 `ascendc-docs-search` skill 输入具体 API 名称（如 `asc_syncthreads`），获取 asc-devkit 中的完整函数签名和参数说明
3. **本 skill 补充要点**：查看 `references/` 下的速查和使用要点文件，获取实践经验和约束提醒

## SIMD/SIMT API 差异速查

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

## 参考资料

- **[overview.md](references/overview.md)** — SIMT API 总览：VF启动机制、头文件映射、核函数定义、混合编程辅助函数速查
- **[debug-api.md](references/debug-api.md)** — 调测接口速查：printf/assert/__trap 使用要点
- **[macro-api.md](references/macro-api.md)** — 内置宏速查：特殊值(INF/NAN/MAX/MIN)、数学常数(pi/e/ln2等)
- **asc-devkit** — 完整 API 文档：通过 `ascendc-docs-search` skill 查阅 `asc-devkit/docs/api/SIMT-API/`