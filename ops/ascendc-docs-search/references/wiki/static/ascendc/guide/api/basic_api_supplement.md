---
title: AscendC 基础API补充：同步流水控制/CPU调试/UB查询
ID: wiki_static_ascendc_guide_api_basic_api_supplement
tags: [ascendc, api, sync, pipeline, cpu-debug, gm-alloc, ub-size, trace, profiling, super-kernel]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/InitDetermineComputeWorkspace.md lines 1-100", "raw/static/ascendc/asc-devkit/docs/api/context/WaitPreBlock.md lines 1-80", "raw/static/ascendc/asc-devkit/docs/api/context/NotifyNextBlock.md lines 1-80", "raw/static/ascendc/asc-devkit/docs/api/context/GetRuntimeUBSize.md lines 1-50", "raw/static/ascendc/asc-devkit/docs/api/context/GmAlloc.md lines 1-80", "raw/static/ascendc/asc-devkit/docs/api/context/GmFree.md lines 1-50", "raw/static/ascendc/asc-devkit/docs/api/context/SetKernelMode.md lines 1-50"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 基础API补充：同步流水控制/CPU调试/UB查询

本文汇总 AscendC 基础API中 16 个未被前述 wiki 页面覆盖的补充接口，涵盖 SuperKernel同步流水控制、CPU调试工具、GM内存管理和系统查询。

## SuperKernel 同步流水控制（5 API）

用于多核多阶段流水线编排（SuperKernel模式），实现核间计算阶段的同步。

| 接口 | 功能 | 流水 |
|---|---|---|
| `InitDetermineComputeWorkspace` | 初始化流水工作空间，确定计算阶段 | PIPE_S |
| `WaitPreBlock` | 等待前序Block完成计算 | PIPE_S |
| `NotifyNextBlock` | 通知后序Block开始计算 | PIPE_S |
| `SetNextTaskStart` | 设置下一个任务起始位置 | PIPE_S |
| `WaitPreTaskEnd` | 等待前序任务结束 | PIPE_S |

**典型流水编排**：
```c++
InitDetermineComputeWorkspace(workspaceSize);  // 初始化
WaitPreBlock();                                // 等待前核完成
// ... 本核计算
NotifyNextBlock();                             // 通知后核开始
```

## CPU侧调试与GM内存管理（10 API）

仅在 CPU 模式（`RUN_MODE=cpu`）下使用的调试接口，NPU 模式下无效。

| 接口 | 功能 | 说明 |
|---|---|---|
| `ascendc_assert` | CPU断言 | NPU模式无效，仅CPU调试 |
| `GmAlloc` | CPU模式GM内存分配 | 返回__gm__地址指针；仅CPU模式 |
| `GmFree` | CPU模式GM内存释放 | 配合GmAlloc；仅CPU模式 |
| `ICPU_RUN_KF` | CPU执行kernel函数 | 仅CPU调试模式 |
| `ICPU_SET_TILING_KEY` | CPU设置TilingKey | 仅CPU调试模式 |
| `SetKernelMode` | 设置kernel运行模式 | cpu/npu/simulator |
| `TRACE_START` | 性能追踪开始 | 仅CPU模式 |
| `TRACE_STOP` | 性能追踪结束 | 仅CPU模式 |
| `MetricsProfStart` | 性能指标采集开始 | 仅CPU模式 |
| `MetricsProfStop` | 性能指标采集结束 | 仅CPU模式 |

## 系统查询（1 API）

| 接口 | 功能 | 说明 |
|---|---|---|
| `GetRuntimeUBSize` | 运行时UB大小查询（Byte） | 与GetUBSizeInBytes类似但动态适配芯片 |

**区别**：`GetUBSizeInBytes` 返回编译期确定的 UB 大小，`GetRuntimeUBSize` 返回运行时实际可用 UB 大小，在不同芯片型号上可能不同。

## 与其他API的关系

- 同步控制：[[wiki/static/ascendc/guide/api/sync_control.md]]
- 调测工具实操：[[wiki/static/ascendc/guide/toolchain/debug_tools_practice.md]]
- 原子操作与调试接口：[[wiki/static/ascendc/guide/api/atomic_debug.md]]
- 工具函数与Tiling：[[wiki/static/ascendc/guide/api/util_tiling.md]]
- Tiling策略：[[wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md]]
- C API基础设施：[[wiki/static/ascendc/guide/api/c_api_infra.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/InitDetermineComputeWorkspace.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/WaitPreBlock.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/NotifyNextBlock.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GetRuntimeUBSize.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GmAlloc.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GmFree.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/SetKernelMode.md]]