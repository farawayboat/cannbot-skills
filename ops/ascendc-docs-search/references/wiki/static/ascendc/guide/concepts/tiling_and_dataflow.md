---
title: AscendC Tiling策略与数据流模式
ID: wiki_static_ascendc_guide_concepts_tiling_and_dataflow
tags: [ascendc, concepts, tiling, dataflow, mask, stride, tmpspace]
sources: ["raw/static/ascendc/asc-devkit/docs/asc_basic_api_contributing.md lines 53-89", "raw/static/ascendc/asc-devkit/docs/asc_c_api_contributing.md lines 66-135", "raw/static/ascendc/asc-devkit/docs/asc_adv_api_contributing.md lines 128-270"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC Tiling策略与数据流模式

AscendC 的计算核心围绕"数据分片（Tiling）"展开：将大块数据拆分为硬件计算单元可处理的小块，循环迭代完成全部计算。本文梳理双层接口、数据流模式、mask/stride参数规则以及高阶API的临时空间推导。

## 双层接口设计

AscendC 基础API提供两种调用方式，适配不同开发需求：

### 高维切分计算（精细控制）

需手动设置 mask 和 repeat 参数，通过 `BinaryRepeatParams/UnaryRepeatParams` 控制 stride：

```cpp
template <typename T, bool isSetMask = true>
__aicore__ inline void Add(const LocalTensor<T>& dst,
                           const LocalTensor<T>& src0,
                           const LocalTensor<T>& src1,
                           uint64_t mask[], const uint8_t repeatTime,
                           const BinaryRepeatParams& repeatParams);
```

适用场景：非连续内存访问、精细控制计算过程、性能优化。

### 前n个数据计算（简化调用）

仅需元素个数，自动处理 mask 和 repeat：

```cpp
template <typename T>
__aicore__ inline void Add(const LocalTensor<T>& dst,
                           const LocalTensor<T>& src0,
                           const LocalTensor<T>& src1,
                           const int32_t& count);
```

适用场景：连续内存块计算、简化代码、快速开发。

## C API 三种数据流模式

C API 提供三种数据流模式，覆盖不同控制需求：

| 模式 | 调用形式 | 特点 | 适用场景 |
|------|---------|------|---------|
| **前n个数据计算** | `asc_add(dst, src0, src1, count)` | 自动处理mask，连续内存 | 简单场景 |
| **高维切分计算** | `asc_add(dst, src0, src1, repeat, ...stride)` | 手动设置stride，非连续 | 性能优化 |
| **同步计算** | `asc_add_sync(dst, src0, src1, count)` | 自动同步流水线 | 关键路径 |

## Mask计算规则

Mask 控制每次 repeat 中哪些元素参与计算：

### 半精度（half）

每 repeat 处理 256 字节（128个 half 元素）：
- `mask0` 对应低 64 个元素，`mask1` 对应高 64 个元素
- 示例：count=64 时，`mask0=0xFFFFFFFFFFFFFFFF`, `mask1=0`

### 单精度（float）

每 repeat 处理 256 字节（64个 float 元素）：
- `mask0` 对应全部 64 个元素
- 示例：count=32 时，`mask0=0x00000000FFFFFFFF`

## Stride计算规则

| 参数 | 定义 | 典型值 |
|------|------|--------|
| **Block Stride** | 单次迭代内不同 DataBlock 的地址偏移 | 通常为1（连续访问） |
| **Repeat Stride** | 相邻迭代间相同 DataBlock 的地址偏移 | half:8, float:4（256字节对齐） |

Block Stride 可用于转置和分块访问；Repeat Stride 按数据类型对齐到 256 字节。

## 高阶API临时空间推导

高阶API实现通常需要临时空间（`sharedTmpBuffer`）存储中间变量。Tiling 侧需计算 maxValue 和 minValue。

### 推导思路（以 Axpy 为例）

1. 分析算法伪代码中同时存活的最大临时变量数
2. float 类型：1倍 inputSize（仅源操作数 Cast）
3. half 类型：4倍 inputSize（源+目的都需 Cast，中间变量全为 float）

### MaxValue 公式

$$MaxValue = \max(inputSize \times typeSize, 256) \times calcProc$$

- `calcProc = 1`（float）/ `4`（half）

### MinValue 公式

$$MinValue = 256 \times calcProc$$

最小空间保证单次 repeat 计算正确。

### 分块计算策略

```cpp
stackSize = Align32(tmpBufferSize / 2)  // half时临时空间减半
round = calCount / stackSize
tail = calCount % stackSize
```

循环处理整块，尾块通过 `SetMaskCount` 模式处理。

## 与其他页面的关系

- 硬件架构与编程模型详见 [[wiki/static/ascendc/guide/concepts/hardware_and_programming_model.md]]
- 数据结构详见 [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]]
- Tiling工具函数详见 [[wiki/static/ascendc/guide/api/util_tiling.md]]
- C API概览详见 [[wiki/static/ascendc/guide/api/c_api_overview.md]]
- 工程结构详见 [[wiki/static/ascendc/guide/engineering/project_structure.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/asc_basic_api_contributing.md]]
- [[raw/static/ascendc/asc-devkit/docs/asc_c_api_contributing.md]]
- [[raw/static/ascendc/asc-devkit/docs/asc_adv_api_contributing.md]]