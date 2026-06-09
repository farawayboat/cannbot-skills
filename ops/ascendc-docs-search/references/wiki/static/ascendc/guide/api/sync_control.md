---
title: AscendC 同步控制API
ID: wiki_static_ascendc_guide_api_sync_control
tags: [ascendc, api, sync, ibset, ibwait, syncall, barrier]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/TQueSync.md", "raw/static/ascendc/asc-devkit/docs/api/context/IBSet.md", "raw/static/ascendc/asc-devkit/docs/api/context/IBWait.md", "raw/static/ascendc/asc-devkit/docs/api/context/SyncAll.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 同步控制API

同步控制API解决核间和核内数据依赖问题：TQueSync（核内流水线间）、IBSet/IBWait（核间双核同步）、SyncAll（全核同步）、PipeBarrier/DataSyncBarrier（核内同流水线同步）。

## API 总览

| 接口 | 同步范围 | 关键参数 |
|------|----------|----------|
| TQueSync | 核内流水线间 | src_pipe/dst_pipe + eventID |
| IBSet | 核间（双核） | gmWorkspace + blockIdx + eventID |
| IBWait | 核间（双核） | gmWorkspace + blockIdx + eventID |
| SyncAll(硬同步) | 全核 | SyncAllConfig(triggerPipe/waitPipe) |
| SyncAll(软同步) | 全核 | gmWorkspace + ubWorkspace + usedCores |
| PipeBarrier | 核内同流水线 | 无参数 |
| DataSyncBarrier | 核内内存访问 | 无参数 |
| CrossCoreSetFlag | 分离模式AIC↔AIV | eventID |
| CrossCoreWaitFlag | 分离模式AIC↔AIV | eventID |

## 核间同步详解

### IBSet / IBWait

```cpp
template <bool isAIVOnly = true>
void IBSet(const GlobalTensor<int32_t>& gmWorkspace, const LocalTensor<int32_t>& ubWorkspace, int32_t blockIdx, int32_t eventID);

template <bool isAIVOnly = true>
void IBWait(const GlobalTensor<int32_t>& gmWorkspace, const LocalTensor<int32_t>& ubWorkspace, int32_t blockIdx, int32_t eventID);
```

- IBSet：设置指定核的标志位（完成信号）
- IBWait：等待指定核标志位（阻塞直到目标核完成）
- **必须成对出现**
- gmWorkspace 需初始化为0，大小 ≥ 核数 × 32Bytes

### SyncAll

**硬同步**（推荐，硬件自动保证）：
```cpp
template <bool isAIVOnly = true, const SyncAllConfig& config = DEFAULT_SYNC_ALL_CONFIG>
void SyncAll();
```

**软同步**（软件算法模拟）：
```cpp
template <bool isAIVOnly = true>
void SyncAll(const GlobalTensor<int32_t>& gmWorkspace, const LocalTensor<int32_t>& ubWorkspace, int32_t usedCores = 0);
```

- 分离模式建议用硬同步
- 硬同步支持 Kirin；软同步仅 950PR/DT、A3、A2
- SyncAllConfig：triggerPipe/waitPipe 指定同步触发和等待流水线

## 核内流水线同步

### TQueSync

```cpp
TQueSync<PIPE_S, PIPE_MTE3> sync;
sync.SetFlag(eventID);  // 源流水线完成信号
sync.WaitFlag(eventID); // 目的流水线等待
```

### PipeBarrier / DataSyncBarrier

- PipeBarrier：阻塞相同流水线，数据依赖的相同流水间同步
- DataSyncBarrier：阻塞后续指令直到之前内存访问指令完成

## 约束说明

- IBSet/IBWait 必须成对
- gmWorkspace 初始化为0
- SetFlag/WaitFlag 必须成对
- eventID 范围 0-7（A2/A3）

## 与其他API的关系

- 队列同步见 [[wiki/static/ascendc/guide/api/resource_queue.md]]
- 缓存处理与系统变量见 [[wiki/static/ascendc/guide/api/cache_sysvar.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/TQueSync.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/IBSet.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/IBWait.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/SyncAll.md]]