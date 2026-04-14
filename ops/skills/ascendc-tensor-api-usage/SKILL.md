---
name: ascendc-tensor-api-knowledge
description: Tensor API 知识库。提供分层架构、布局详解、接口用法和完整示例，用于昇腾算子开发。
---

# Tensor API 知识技能

Tensor API 是昇腾 C 算子开发的高级 C++ 模板库，提供基于 Layout、TensorTrait、Pointer 的层次化张量抽象。

## 触发时机

- 使用 Tensor API 开发昇腾算子时
- 查询布局、张量、算法接口用法时
- 理解分形布局机制或遇到用法错误时

> 速查：[INDEX.md](references/INDEX.md) - TPosition/Layout/约束/性能 Checklist 一览

## 工作流程

1. **确定开发阶段**：Tensor 定义 → 分块切分 → GM→L1 → L1→L0 → Cube 计算 → L0C→GM
2. **查阅对应文档**：按阶段查阅下方文档导航
3. **参考 API 手册**：确认接口参数和约束（`references/09_api_reference/`）
4. **性能优化**：查阅高级主题（`references/08_advanced_topics/`）

## 分层架构

| 层级 | 职责 | 核心接口 |
|------|------|---------|
| Algorithm | 算法操作 | Copy, Mad, MakeCopy, MakeMad |
| Tensor | 张量抽象 | LocalTensor, GlobalTensor, 切片操作 |
| Layout | 内存排布 | Shape, Stride, Coord, MakeNZLayout |
| Pointer | 指针迭代 | MakeGMmemPtr, MakeL1memPtr |

## 文档导航

### 核心概念
- [Layout 与层次化表述法](references/01_fundamentals/layout_and_hierarchical_notation.md)
- [分形布局详解](references/01_fundamentals/fractal_layouts.md)
- [NPU 存储层次](references/01_fundamentals/memory_hierarchy.md)

### 按开发阶段查阅

#### 阶段 1：Tensor 定义
- [Shape 和 Stride 定义](references/02_tensor_definition/shape_and_stride.md)
- [Coord 和 Tile 定义](references/02_tensor_definition/coord_and_tile.md)
- [Layout 构造接口](references/02_tensor_definition/layout_construction.md)
- [Tensor 构造接口](references/02_tensor_definition/tensor_construction.md)

#### 阶段 2：分块切分
- [Tile 操作接口](references/03_tiling_partitioning/tile_operations.md)
- [ZippedDivided 切分](references/03_tiling_partitioning/zipped_divided.md)
- [InnerPartition 切分](references/03_tiling_partitioning/inner_partition.md)
- [LocalTile 切分](references/03_tiling_partitioning/local_tile.md)

#### 阶段 3：GM → L1 搬运
- [GM→L1 搬运总览](references/04_data_movement_gm2l1/gm2l1_overview.md)
- [DataCopy 接口详解](references/04_data_movement_gm2l1/data_copy_gm2l1.md)
- [随路格式转换](references/04_data_movement_gm2l1/format_conversion.md)
- [指针构造接口](references/04_data_movement_gm2l1/pointer_construction.md)

#### 阶段 4：L1 → L0 搬运
- [L1→L0 搬运总览](references/05_data_movement_l12l0/l12l0_overview.md)
- [LoadData 接口详解](references/05_data_movement_l12l0/load_data.md)
- [L0A/L0B Buffer](references/05_data_movement_l12l0/l0a_l0b_buffers.md)
- [BiasTable Buffer](references/05_data_movement_l12l0/bias_table.md)

#### 阶段 5：Cube 计算
- [MMAD 计算总览](references/06_cube_compute/mmad_overview.md)
- [Mmad 接口详解](references/06_cube_compute/mmad_interface.md)
- [L0C Buffer](references/06_cube_compute/l0c_buffer.md)
- [累加操作](references/06_cube_compute/accumulator.md)

#### 阶段 6：L0C → GM 写回
- [L0C→GM 写回总览](references/07_data_movement_l0c2gm/l0c2gm_overview.md)
- [FixPipe 接口详解](references/07_data_movement_l0c2gm/fixpipe.md)
- [量化功能](references/07_data_movement_l0c2gm/quantization.md)

### 高级主题
- [自定义 Layout 设计](references/08_advanced_topics/custom_layout.md)
- [Layout 转换技巧](references/08_advanced_topics/layout_transform.md)
- [张量切片高级用法](references/08_advanced_topics/tensor_slicing.md)
- [性能优化建议](references/08_advanced_topics/performance_optimization.md)

### API 参考手册
- [Layout API](references/09_api_reference/layout_apis.md)
- [Tensor API](references/09_api_reference/tensor_apis.md)
- [Pointer API](references/09_api_reference/pointer_apis.md)
- [Copy API](references/09_api_reference/copy_apis.md)
- [Compute API](references/09_api_reference/compute_apis.md)

## 开发环境

- **CANN 版本**：8.5.0 及以上
- **芯片架构**：Atlas A3/A2 训练/推理系列产品（dav-3510）
- **编译器**：Ascend C 编译器（支持 C++17）

## 参考资料

- [Ascend C 官方文档](https://www.hiascend.com/document)
