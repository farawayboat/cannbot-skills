---
title: AscendC Tensor API
ID: wiki_static_ascendc_guide_api_tensor_api
tags: [ascendc, api, tensor, struct, arch, algorithm, utils]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/tensor_api/README.md", "raw/static/ascendc/asc-devkit/docs/api/context/tensor_api/tensor_api_list.md", "raw/static/ascendc/asc-devkit/docs/api/context/tensor_api/general_instruction.md", "raw/static/ascendc/asc-devkit/docs/api/context/tensor_api/struct/", "raw/static/ascendc/asc-devkit/docs/api/context/tensor_api/arch/", "raw/static/ascendc/asc-devkit/docs/api/context/tensor_api/algorithm/", "raw/static/ascendc/asc-devkit/docs/api/context/tensor_api/utils/"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC Tensor API

Tensor API提供基于AscendC的C++模板抽象库，专为定义和操作层次化多维数据布局而设计。用户可专注于算法逻辑表达而无需关心底层内存布局，适用于昇腾AI处理器上的高性能计算场景。通过引入 `tensor_api/tensor_api_impl.h` 即可满足大部分调用需求。

## API分类与规模

Tensor API共21个文件，按功能分为4个子模块：

| 子模块 | 文件数 | 说明 |
|--------|--------|------|
| struct | 14 | 数据结构定义与构造（Shape/Stride/Layout/Tensor/Pointer） |
| arch | 5 | 架构接口（DataCopy/LoadData/Fixpipe/搬运简介） |
| algorithm | 1 | 算法接口（Crd2Idx） |
| utils | 1 | 工具接口（容器函数） |

## 数据结构（struct, 14个）

### 基础定义

| 结构 | 功能 |
|------|------|
| Shape | 定义多维数据的形状 |
| Stride | 定义多维数据的步长 |
| Coord | 定义坐标索引 |
| Layout | 定义层次化数据布局 |
| Tensor | 定义张量对象 |
| Pointer | 定义迭代器指针 |

### 构造接口

| 接口 | 功能 |
|------|------|
| MakeShape | 构造Shape |
| MakeStride | 构造Stride |
| MakeCoord | 构造Coord |
| MakeTile | 构造Tile |
| MakeLayout | 构造Layout |
| MakeNZLayout | 构造NZ格式Layout |
| MakeZNLayout | 构造ZN格式Layout |
| is_Layout | 判断是否为Layout类型 |

### 查询/操作接口

| 接口 | 功能 |
|------|------|
| Get/Select | 构造子Layout |
| GetShape | 返回Shape |
| GetStride | 返回Stride |
| GetLayout | 返回Layout对象 |
| Size | 返回Shape总大小 |
| Rank | 返回Layout秩 |
| Coshape | 返回实际Shape空间 |
| Cosize | 返回实际占用内存 |
| Crd2idx | Coordinate转Index |
| MakeTensor | 构造Tensor |
| ZippedDivided | 通过Tile切分Tensor |
| InnerPartition | 通过Tile切分Tensor |
| LocalTile | 通过Tile切分Tensor |
| MakeGlobalPtr | 构造GlobalPointer迭代器 |
| RecastlPtr | Ptr强制转换 |
| MakeL1Ptr | 构造L1 Pointer迭代器 |
| MakeL0APtr | 构造L0A Pointer迭代器 |
| MakeL0BPtr | 构造L0B Pointer迭代器 |
| MakeL0CPtr | 构造L0C Pointer迭代器 |

## 架构接口（arch, 5个）

| 接口 | 功能 |
|------|------|
| 数据搬运简介 | Tensor架构搬运概念说明 |
| 数据搬运 | 总体搬运流程 |
| DataCopy | CUBE计算GM2L1搬运 |
| LoadData | L1→L0加载接口 |
| Fixpipe | FixPIPE搬出接口 |

## 算法接口（algorithm, 1个）

| 接口 | 功能 |
|------|------|
| Crd2Idx | Coordinate转Index（高效坐标→偏移计算） |

## 工具接口（utils, 1个）

| 接口 | 功能 |
|------|------|
| 容器函数 | Tensor容器相关辅助操作 |

## API类型介绍

- **TensorTile基础结构**：定义Layout、Tensor基础结构及创建与操作
- **TensorTile计算接口**：搬运接口和矩阵计算接口，支持数据搬入搬出及矩阵计算

## 关键字

| 名称 | 描述 |
|------|------|
| `__gm__` | Global Memory地址空间修饰符 |
| `__ubuf__` | Unified Buffer地址空间修饰符 |
| `__aicore__` | AI Core执行空间限定符 |

## 与其他API的关系

- Tensor API是LocalTensor/GlobalTensor的更高层抽象，底层依赖 [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]] 的数据结构
- arch接口中的DataCopy/LoadData/Fixpipe与 [[wiki/static/ascendc/guide/api/data_copy.md]] 和 [[wiki/static/ascendc/guide/api/isasi_cube.md]] 对应
- Layout/Shape/Stride与 [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]] 中的Coordinate/Layout/TensorTrait对应

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/tensor_api/README.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/tensor_api/tensor_api_list.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/tensor_api/general_instruction.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/tensor_api/struct/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/tensor_api/arch/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/tensor_api/algorithm/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/tensor_api/utils/]]