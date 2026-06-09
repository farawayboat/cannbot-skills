---
title: AscendC 资源管理API（队列与管道）
ID: wiki_static_ascendc_guide_api_resource_queue
tags: [ascendc, api, resource, queue, tque, tquebind, tquesync]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/TQue.md", "raw/static/ascendc/asc-devkit/docs/api/context/TQueBind.md", "raw/static/ascendc/asc-devkit/docs/api/context/TQueSync.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 资源管理API（队列与管道）

队列管理API通过 TQue/TQueBind 容器类实现流水线任务间的内存分配、数据传递和同步控制。TQue 是简化版（单逻辑位置），TQueBind 是完整版（绑定源/目的逻辑位置）。TQueSync 提供核内流水线间同步。

## API 总览

| 类 | 模板参数 | 功能 |
|-----|---------|------|
| TQue | `<pos, depth, mask>` | 单逻辑位置队列（简化版） |
| TQueBind | `<src, dst, depth, mask>` | 绑定源/目的位置队列（完整版） |
| TQueSync | `<src_pipe, dst_pipe>` | 核内流水线同步 |

> TQue 继承自 TQueBind，是其简化模式。TQueBind 提供特殊数据通路（如 VECIN→VECOUT 内存复用）。

## TQue 模板参数

| 参数 | 含义 | 推荐值 |
|------|------|--------|
| pos | 逻辑位置：VECIN/VECOUT/A1/A2/B1/B2/CO1/CO2 | 按用途选择 |
| depth | 队列深度（最大连续EnQue次数） | 非原地=1（编译优化）；原地=0 |
| mask | TQueConfig指针（0=默认，InitBuffer时分配） | 0 |

## 核心方法（TQue/TQueBind共享）

| 方法 | 功能 | depth=0限制 |
|------|------|------------|
| AllocTensor<T>() | 从队列分配Tensor | 原地/非原地两种模式 |
| FreeTensor<T>() | 释放Tensor回队列 | — |
| EnQue<T>() | 入队（推入Tensor） | 返回true/false |
| DeQue<T>() | 出队（弹出Tensor） | 空队列出队=错误 |
| VacantInQue() | 队列未满？ | ❌ depth=0不可用 |
| HasTensorInQue() | 有排队Tensor？ | ❌ depth=0不可用 |
| GetTensorCountInQue() | 排队Tensor数 | ❌ depth=0不可用 |
| HasIdleBuffer() | 有空闲Buffer？ | ❌ depth=0不可用 |
| FreeAllEvent() | 释放所有同步事件 | ❌ depth=0不可用 |

### AllocTensor 限制

同一 TPosition 连续 AllocTensor ≤ 8（A2/A3/Kirin）。超出需用 FreeAllEvent 释放事件或合并 Buffer 偏移。

### EnQue 内存复用

```cpp
// VECIN→VECOUT 内存复用变体（仅TQueBind）
bool EnQue<srcPos, dstPos, T>(const LocalTensor<T>& tensor);
LocalTensor<T> DeQue<srcPos, dstPos, T>();
```

## TQueBind 数据通路

| 通路 | TQueBind | TQue |
|------|----------|------|
| GM→VECIN | `TQueBind<GM,VECIN,1>` | `TQue<VECIN,1>` |
| VECOUT→GM | `TQueBind<VECOUT,GM,1>` | `TQue<VECOUT,1>` |
| VECIN→VECOUT | `TQueBind<VECIN,VECOUT,1>` | ❌ 不支持 |
| GM→A1/B1/C1 | `TQueBind<GM,A1,1>` | `TQue<A1,1>` |
| A1→A2等 | `TQueBind<A1,A2,1>` | `TQue<A2,1>` |
| CO2→VECIN | `TQueBind<CO2,VECIN,1>` | ❌ 不支持 |

> Cube相关通路建议使用高阶API（如 Matmul）而非直接 TQueBind 控制。

## TQueSync 核内流水线同步

```cpp
AscendC::TQueSync<PIPE_S, PIPE_MTE3> sync;
sync.SetFlag(eventID);   // 源流水线信号完成
sync.WaitFlag(eventID);  // 目的流水线等待信号
```

- SetFlag/WaitFlag 必须成对出现
- eventID 范围 0-7（A2/A3系列）
- 建议用 AllocEventID/FetchEventID 获取事件ID

## 约束说明

- depth=0（原地模式）：禁用 VacantInQue/HasTensorInQue/FreeAllEvent 等
- depth=1（推荐非原地）：编译器优化流水线
- depth≥2：仅用于预加载场景，不推荐
- AllocTensor/FreeTensor 必须配对
- A2/A3/Kirin 同一位置连续分配 ≤ 8

## 与其他API的关系

- 内存/缓冲区管理见 [[wiki/static/ascendc/guide/api/resource_memory.md]]
- 同步控制见 [[wiki/static/ascendc/guide/api/sync_control.md]]
- LocalTensor 见 [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/TQue.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/TQueBind.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/TQueSync.md]]