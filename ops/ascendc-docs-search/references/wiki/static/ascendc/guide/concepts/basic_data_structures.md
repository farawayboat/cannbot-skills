---
title: AscendC 基础数据结构
ID: wiki_static_ascendc_guide_concepts_basic_data_structures
tags: [ascendc, data-structure, localtensor, globaltensor, tposition]
sources: ["raw/static/ascendc/asc-devkit/docs/api/README.md lines 14-51", "raw/static/ascendc/asc-devkit/docs/api/context/TPosition.md lines 1-134", "raw/static/ascendc/asc-devkit/docs/api/context/LocalTensor简介.md lines 1-85", "raw/static/ascendc/asc-devkit/docs/api/context/GlobalTensor简介.md lines 1-43", "raw/static/ascendc/asc-devkit/docs/api/context/Layout.md lines 1-22", "raw/static/ascendc/asc-devkit/docs/api/context/Coordinate.md lines 1-8", "raw/static/ascendc/asc-devkit/docs/api/context/TensorTrait.md lines 1-16"]
created: 2026-06-02
updated: 2026-06-02
---

# AscendC 基础数据结构

AscendC 编程的核心数据结构用于表达 AI Core 内不同层级存储中的数据，通过逻辑位置（TPosition）抽象物理存储，隐藏硬件架构细节。

## TPosition — 逻辑位置枚举

TPosition 是 AscendC 对不同层级物理内存的抽象逻辑位置表达，替代片上物理存储概念：

| 枚举值 | 含义 | 用途 |
|--------|------|------|
| **GM** | Global Memory | AI Core 外部存储 |
| **VECIN** | Vector 输入位置 | 矢量计算，数据搬入 Vector 单元时使用 |
| **VECOUT** | Vector 输出位置 | 矢量计算，Vector 单元结果搬出时使用 |
| **VECCALC** | Vector 计算位置 | 矢量/矩阵计算中临时变量存放位置 |
| **A1/A2** | 矩阵 A 输入位置 | A1 存整块 A 矩阵，A2 存切分后小块 A 矩阵 |
| **B1/B2** | 矩阵 B 输入位置 | B1 存整块 B 矩阵，B2 存切分后小块 B 矩阵 |
| **C1/C2** | 矩阵 Bias/C 结果位置 | C1 存 Bias 矩阵，C2 存矩阵计算结果 |
| **CO1/CO2** | Cube 输出位置 | CO1 存 L0C 结果，CO2 存搬出结果 |
| **SPM/SHM** | SPM Buffer | 共享内存 |
| **TSCM** | TSCM Buffer | TSCM 存储 |

## LocalTensor — 本地存储数据结构

LocalTensor 用于存放 AI Core 中 **Local Memory**（内部存储）的数据，支持 TPosition 为 VECIN、VECOUT、VECCALC、A1、A2、B1、B2、CO1、CO2。

```cpp
template <typename T> class LocalTensor : public BaseLocalTensor<T> {
    using PrimType = PrimT<T>;  // 萃取 TensorTrait 中的基础数据类型
    // ...
};
```

**模板参数**：`T` 支持基础数据类型（half、float、int32_t 等）及 TensorTrait 类型。

**核心接口**：

| 接口 | 功能 |
|------|------|
| `SetValue(index, value)` | 设置指定偏移位置的值 |
| `GetValue(offset)` | 获取指定偏移位置的值 |
| `operator[](offset)` | 返回指定偏移量的 LocalTensor |
| `operator()(offset)` | 获取偏移位置元素的引用 |
| `SetSize(size)` / `GetSize()` | 设置/获取元素个数 |
| `SetUserTag(tag)` / `GetUserTag()` | 设置/获取用户标签 |
| `ReinterpretCast<CAST_T>()` | 将当前 Tensor 重解释为新类型 |
| `GetPhyAddr()` / `GetPhyAddr(offset)` | 获取物理地址 |
| `GetPosition()` | 获取逻辑位置 |
| `SetShapeInfo(shapeInfo)` / `GetShapeInfo()` | 设置/获取 Shape 信息 |

## GlobalTensor — 全局存储数据结构

GlobalTensor 用于存放 **Global Memory**（外部存储）的全局数据。

```cpp
template <typename T> class GlobalTensor : public BaseGlobalTensor<T> {
    using PrimType = PrimT<T>;
    // ...
};
```

**核心接口**：

| 接口 | 功能 |
|------|------|
| `SetGlobalBuffer(buffer, bufferSize)` | 初始化 GlobalTensor，绑定全局缓冲区 |
| `GetPhyAddr()` / `GetPhyAddr(offset)` | 获取全局数据物理地址 |
| `GetValue(offset)` / `SetValue(offset, value)` | 获取/设置偏移位置的值 |
| `GetSize()` | 获取元素个数 |
| `operator[](offset)` / `operator()(offset)` | 索引访问 |
| `SetShapeInfo(shapeInfo)` / `GetShapeInfo()` | 设置/获取 Shape 信息 |
| `SetL2CacheHint<rwMode>(mode)` | 设置 L2 Cache 写入模式 |
| `ReinterpretCast<CAST_T>()` | 重解释为新类型 |

## Coordinate — 坐标数据结构

Coordinate 本质上是一个元组（tuple），用于表示张量在不同维度的位置信息（坐标值）。

**关联接口**：
- `MakeCoord` — 构造 Coordinate
- `Crd2Idx` — 将坐标转换为索引

## Layout — 内存布局数据结构

`Layout<Shape, Stride>` 是描述多维张量内存布局的基础模板类，通过编译时的形状和步长信息，实现逻辑坐标空间到一维内存地址空间的映射。

**关联接口**：
- `Layout构造函数` — 构造 Layout 对象
- `GetShape` / `GetStride` — 获取形状/步长
- `MakeShape` / `MakeStride` / `MakeLayout` — 构造工具函数
- `is_layout` — 类型判断

## TensorTrait — Tensor 属性描述

TensorTrait 是描述 Tensor 相关信息的基础模板类，包含 Tensor 的**数据类型、逻辑位置和 Layout 内存布局**。

**关联接口**：
- `TensorTrait构造函数` — 构造 TensorTrait
- `GetLayout` / `SetLayout` — 获取/设置 Layout
- `MakeTensorTrait` — 构造工具函数
- `is_tensorTrait` — 类型判断

## 数据结构关系图

```
TensorTrait (数据类型 + TPosition + Layout)
  ├─> LocalTensor<T>   (Local Memory 数据, T=基础类型或TensorTrait)
  ├─> GlobalTensor<T>  (Global Memory 数据, T=基础类型或TensorTrait)
  └─> Coordinate       (多维坐标元组)

TPosition (逻辑位置枚举)
  ├─ GM     → GlobalTensor 使用的全局存储
  ├─ VECIN/VECOUT/VECCALC → LocalTensor 矢量计算
  └─ A1/A2/B1/B2/C1/C2/CO1/CO2 → LocalTensor 矩阵计算
```

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/README.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/TPosition.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/LocalTensor简介.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GlobalTensor简介.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Layout.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Coordinate.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/TensorTrait.md]]