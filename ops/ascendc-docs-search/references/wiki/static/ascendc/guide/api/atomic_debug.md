---
title: AscendC 原子操作与调试接口
ID: wiki_static_ascendc_guide_api_atomic_debug
tags: [ascendc, api, atomic, debug, assert, printf, dumptensor]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/SetAtomicAdd.md", "raw/static/ascendc/asc-devkit/docs/api/context/AtomicAdd.md", "raw/static/ascendc/asc-devkit/docs/api/context/DumpTensor.md", "raw/static/ascendc/asc-devkit/docs/api/README.md lines 660-720"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 原子操作与调试接口

原子操作API提供 DMA通道级原子累加和标量级 GM地址原子操作；调试接口提供 Tensor Dump、格式化输出、断言、性能打点等调测能力。

## 原子操作（表9）

### DMA通道级原子累加

| 接口 | 功能 |
|------|------|
| SetAtomicAdd<T> | 设置 VECOUT/L0C/L1→GM 传输的原子累加 |
| SetAtomicType | 通过模板参数设定原子操作类型 |
| DisableDmaAtomic | 关闭原子累加状态 |

- T类型：int8_t/int16_t/half/bfloat16_t/int32_t/float
- **用完必须调用 DisableDmaAtomic 关闭**
- 影响 DataCopy 行为（DataCopy写入GM时自动累加）

### 标量级GM原子操作

| 接口 | 功能 | 支持类型 |
|------|------|----------|
| AtomicAdd | GM地址原子加，返回旧值 | int32_t/uint32_t/float/int64_t/uint64_t |
| AtomicMin | GM地址原子比较取小 | 同AtomicAdd |
| AtomicMax | GM地址原子比较取大 | 同AtomicAdd |
| AtomicCas | GM地址原子比较交换 | 同AtomicAdd |
| AtomicExch | GM地址原子交换，返回旧值 | 同AtomicAdd |

- **仅 950PR/DT 支持**，A3/A2 不支持标量级原子操作
- AtomicAdd 原型：`template <typename T> T AtomicAdd(__gm__ T* address, T value)`
- AtomicCas：与 value1 相等则写入 value2

## 调试接口（表10）

### 调试输出类

| 接口 | 功能 |
|------|------|
| DumpTensor | Dump 指定 Tensor 内容 |
| DumpAccChkPoint | Dump 指定偏移位置的 Tensor |
| printf | CPU/NPU侧格式化输出 |
| ascendc_assert | CPU/NPU域断言 |
| assert | CPU/NPU域标准断言 |
| PrintTimeStamp | 时间戳打点标记关键执行点 |
| Trap | 软件异常后使 Kernel 中止运行 |

### CPU调测类

| 接口 | 功能 |
|------|------|
| GmAlloc/GmFree | CPU侧运行验证时创建/释放共享内存 |
| ICPU_RUN_KF | CPU调测总入口，完成CPU侧算子调用 |
| ICPU_SET_TILING_KEY | 指定CPU调测使用的tilingKey |
| SetKernelMode | CPU调测时设置单AIV/单AIC/MIX模式 |

### 性能调优类

| 接口 | 功能 |
|------|------|
| TRACE_START/TRACE_STOP | CAModel性能仿真起始/终止打点 |
| MetricsProfStart/MetricsProfStop | 性能数据采集启动/停止 |

## 约束说明

- SetAtomicAdd 用完必须 DisableDmaAtomic
- AtomicAdd/Min/Max/Cas/Exch 仅 950PR/DT
- printf/assert 在NPU模式可能有性能影响
- DumpTensor 仅用于调测，生产环境不应使用

## 与其他API的关系

- 缓存/系统变量见 [[wiki/static/ascendc/guide/api/cache_sysvar.md]]
- 同步控制见 [[wiki/static/ascendc/guide/api/sync_control.md]]
- 数据搬运 DataCopy 可受 SetAtomicAdd 影响

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/SetAtomicAdd.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/AtomicAdd.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/README.md]]