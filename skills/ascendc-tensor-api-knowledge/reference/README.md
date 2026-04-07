# Tensor API 文档

## 总体作用

Tensor API 是昇腾 C 算子开发的高级 C++ 模板库，提供基于 Layout、TensorTrait、Pointer 的层次化张量抽象，让开发者专注于算法逻辑而无需关心底层内存布局和硬件细节。

## 核心特性

- **类型安全的模板编程**：编译期检查 Layout、数据类型、Buffer 位置的正确性
- **层次化表述法**：使用 Shape/Stride/Coord/Tile 明确表达张量的多维结构
- **自动格式转换**：DataCopy/LoadData 接口根据源和目标 Layout 自动进行随路分形转换
- **硬件无关的接口**：同一套 API 在不同昇腾芯片上工作，底层指令由编译器自动适配

## 文档导航

### 快速入门
- [Hello Tensor API](00_quick_start/hello_tensor_api.md) - 5分钟上手完整 matmul 示例

### 核心概念
- [Layout 与层次化表述法](01_fundamentals/layout_and_hierarchical_notation.md) - 理解 Shape/Stride 的层次化表示
- [分形布局详解](01_fundamentals/fractal_layouts.md) - NZ/ZN/ZZ Layout 的原理和使用场景
- [NPU 存储层次](01_fundamentals/memory_hierarchy.md) - GM/L1/L0A/L0B/L0C/UB 的结构和数据流

### 按开发阶段查阅

#### 阶段 1：Tensor 定义
- [Shape 和 Stride 定义](02_tensor_definition/shape_and_stride.md)
- [Coord 和 Tile 定义](02_tensor_definition/coord_and_tile.md)
- [Layout 构造接口](02_tensor_definition/layout_construction.md)
- [Tensor 构造接口](02_tensor_definition/tensor_construction.md)

#### 阶段 2：分块切分
- [Tile 操作接口](03_tiling_partitioning/tile_operations.md)
- [ZippedDivided 切分](03_tiling_partitioning/zipped_divided.md)
- [InnerPartition 切分](03_tiling_partitioning/inner_partition.md)
- [LocalTile 切分](03_tiling_partitioning/local_tile.md)

#### 阶段 3：GM → L1 搬运
- [GM→L1 搬运总览](04_data_movement_gm2l1/gm2l1_overview.md)
- [DataCopy 接口详解](04_data_movement_gm2l1/data_copy_gm2l1.md)
- [随路格式转换](04_data_movement_gm2l1/format_conversion.md)
- [指针构造接口](04_data_movement_gm2l1/pointer_construction.md)

#### 阶段 4：L1 → L0 搬运
- [L1→L0 搬运总览](05_data_movement_l12l0/l12l0_overview.md)
- [LoadData 接口详解](05_data_movement_l12l0/load_data.md)
- [L0A/L0B Buffer](05_data_movement_l12l0/l0a_l0b_buffers.md)
- [BiasTable Buffer](05_data_movement_l12l0/bias_table.md)

#### 阶段 5：Cube 计算
- [MMAD 计算总览](06_cube_compute/mmad_overview.md)
- [Mmad 接口详解](06_cube_compute/mmad_interface.md)
- [L0C Buffer](06_cube_compute/l0c_buffer.md)
- [累加操作](06_cube_compute/accumulator.md)

#### 阶段 6：L0C → GM 写回
- [L0C→GM 写回总览](07_data_movement_l0c2gm/l0c2gm_overview.md)
- [FixPipe 接口详解](07_data_movement_l0c2gm/fixpipe.md)
- [量化功能](07_data_movement_l0c2gm/quantization.md)

### 高级主题
- [自定义 Layout 设计](08_advanced_topics/custom_layout.md)
- [Layout 转换技巧](08_advanced_topics/layout_transform.md)
- [张量切片高级用法](08_advanced_topics/tensor_slicing.md)
- [性能优化建议](08_advanced_topics/performance_optimization.md)

### API 参考手册
- [Layout 相关 API 列表](09_api_reference/layout_apis.md)
- [Tensor 相关 API 列表](09_api_reference/tensor_apis.md)
- [Pointer 相关 API 列表](09_api_reference/pointer_apis.md)
- [Copy 相关 API 列表](09_api_reference/copy_apis.md)
- [Compute 相关 API 列表](09_api_reference/compute_apis.md)

### 完整示例
- [基础矩阵乘法](10_examples/basic_matmul.md)
- [带 Bias 的矩阵乘法](10_examples/matmul_with_bias.md)
- [带 Tiling 的矩阵乘法](10_examples/matmul_with_tiling.md)
- [高级优化的矩阵乘法](10_examples/advanced_matmul.md)

## 引入方式

所有 Tensor API 接口通过以下头文件引入：

```cpp
#include "tensor_api/tensor_api_impl.h"
```

## 与传统 Ascend C API 的对比

| 特性 | 传统 Ascend C API | Tensor API |
|-----|-----------------|-----------|
| Layout 表达 | 通过参数描述（如 Nd2NzParams） | 通过 Layout 模板类型 |
| 类型安全 | 运行时检查 | 编译期静态检查 |
| 格式转换 | 手动设置参数 | 根据 Layout 自动适配 |
| 接口复杂度 | 多个重载函数 | 统一模板接口 |
| 代码可读性 | 中等 | 高（意图明确） |
| 学习曲线 | 较平缓 | 较陡峭（需理解模板） |

## 适用场景

**推荐使用 Tensor API：**
- 新开发的矩阵计算算子
- 需要复杂 Layout 转换的场景
- 追求代码可维护性和可读性
- 有 C++ 模板编程经验的开发者

**继续使用传统 API：**
- 简单的矢量计算算子
- 现有代码维护
- 对编译时间敏感的场景
- 不熟悉模板编程的开发者

## 开发环境要求

- **CANN 版本**：8.5.0 及以上
- **芯片架构**：Atlas A3/A2 训练/推理系列产品（dav-3510）
- **编译器**：Ascend C 编译器（支持 C++17）
- **头文件路径**：`third_party/tensor_api/include/`

## 参考资源

- [Ascend C 官方文档](https://www.hiascend.com/document)
- [Tensor API 源码](../../third_party/tensor_api/)
- [现有 Tensor API 文档](../../asc-devkit/docs/api/context/tensor_api/)
- [示例代码](../../asc-devkit/examples/)

---

**提示**：如果你是第一次使用 Tensor API，建议先阅读 [快速入门](00_quick_start/hello_tensor_api.md)。
