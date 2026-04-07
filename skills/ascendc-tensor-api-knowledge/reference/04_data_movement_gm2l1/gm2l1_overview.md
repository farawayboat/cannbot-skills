# 阶段 3：GM 到 L1 Buffer 数据搬运

## 总体作用

GM 到 L1 搬运是 Cube 核算子（如 matmul）的第一步数据准备阶段，将 Global Memory（GM）上的输入数据搬运到 AI Core 内部的 L1 Buffer，为后续搬运到 L0 Buffer 进行矩阵计算做准备。

**核心任务**：
- 从 GM 读取左矩阵（A矩阵）和右矩阵（B矩阵）
- 根据需要执行随路格式转换（如 ND → NZ）
- 将数据写入 L1 Buffer（A1/B1 位置）

## 数据流动路径

```
Global Memory (GM)
    ↓ DataCopy
L1 Buffer (A1/B1)
    ↓ LoadData (下一阶段)
L0A/L0B Buffer
    ↓ Mmad (计算阶段)
L0C Buffer
```

## 关键概念

### 1. L1 Buffer 的作用
- **容量**：通常为 512KB，供左矩阵、右矩阵、bias 等共用
- **作用**：减少从 GM 重复读取数据的次数，提高性能
- **位置**：`TPosition::A1`（左矩阵）、`TPosition::B1`（右矩阵）

### 2. 随路格式转换
DataCopy 接口支持在搬运过程中自动进行 Layout 转换：
- **RowMajor → NZ**：适合 matmul 的左矩阵
- **ColumnMajor → NZ**：适合 matmul 的右矩阵（转置情况）
- **ND → NZ**：通用 ND 格式到分形 NZ 格式
- **NZ → NZ**：保持分形格式，支持非连续搬运

### 3. Layout 类型选择

| Layout 类型 | 适用场景 | 内存排布特点 |
|-----------|---------|------------|
| **RowMajor** | GM 上的 ND 格式输入 | 行优先连续存储 |
| **ColumnMajor** | GM 上的列优先格式 | 列优先连续存储 |
| **NZ** | L1/L0 上的分形格式 | (m/16, k/16, 16, 16) 分块 |
| **ZN** | L1/L0 上的另一种分形 | (k/16, n/16, 16, 16) 分块 |

## 可用接口

本阶段主要使用以下接口：

### 1. DataCopy（数据搬运）
**作用**：执行 GM → L1 的数据搬运，支持随路格式转换

**使用场景**：
- 将 GM 上的输入矩阵搬运到 L1 Buffer
- 需要进行格式转换（如 ND → NZ）
- 支持连续和非连续数据搬运

**详细文档**：[DataCopy 接口详解](data_copy_gm2l1.md)

### 2. MakeGlobalPtr（构造 GM 指针）
**作用**：构造指向 Global Memory 的迭代器指针

**使用场景**：
- 需要对 GM 上的 tensor 进行分块切分
- 配合 ZippedDivided/InnerPartition 使用

**详细文档**：[指针构造接口](pointer_construction.md)

### 3. MakeLayout（构造 Layout）
**作用**：根据 Shape 和 Stride 构造 Layout 对象

**使用场景**：
- 定义 GM 上的输入数据 Layout（RowMajor/ColumnMajor）
- 定义 L1 上的目标数据 Layout（NZ/ZN）

**详细文档**：[Layout 构造接口](../02_tensor_definition/layout_construction.md)

### 4. MakeTensorTrait（构造 Tensor 特性）
**作用**：将 Layout、数据类型、Buffer 位置打包成 TensorTrait

**使用场景**：
- 为 GlobalTensor 和 LocalTensor 定义完整特性
- 指定数据类型（half/float/int8_t 等）
- 指定 Buffer 位置（GM/A1/B1）

**详细文档**：[Tensor 构造接口](../02_tensor_definition/tensor_construction.md)

## 开发流程

### 标准流程（5 步）

```cpp
// Step 1: 定义 GM 上的 Layout（输入数据格式）
auto srcLayout = AscendC::MakeRowMajorLayout<half>(m, k);

// Step 2: 定义 L1 上的 Layout（目标数据格式）
auto dstLayout = AscendC::MakeNZLayout<half>(m, k);

// Step 3: 构造 TensorTrait
auto srcTrait = AscendC::MakeTensorTrait<half, TPosition::GM>(srcLayout);
auto dstTrait = AscendC::MakeTensorTrait<half, TPosition::A1>(dstLayout);

// Step 4: 构造 GlobalTensor 和 LocalTensor
GlobalTensor<decltype(srcTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);

LocalTensor<decltype(dstTrait)> l1Tensor;
l1Tensor.SetTensorTrait(dstTrait);

// Step 5: 执行 DataCopy
AscendC::DataCopy(l1Tensor, gmTensor);
```

### 带切分的流程（适用于大矩阵）

```cpp
// Step 1: 构造 GM 上的 tensor 和全局 Layout
auto gmLayout = AscendC::MakeRowMajorLayout<half>(M, K);
auto gmTrait = AscendC::MakeTensorTrait<half, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);

// Step 2: 切分出当前核处理的 tile
auto tile = AscendC::MakeTile<M_TILE, K_TILE>();
auto gmTile = AscendC::ZippedDivided(gmTensor, tile);

// Step 3: 构造 L1 tensor
auto l1Layout = AscendC::MakeNZLayout<half>(M_TILE, K_TILE);
auto l1Trait = AscendC::MakeTensorTrait<half, TPosition::A1>(l1Layout);
LocalTensor<decltype(l1Trait)> l1Tensor;
l1Tensor.SetTensorTrait(l1Trait);

// Step 4: DataCopy tile 数据
AscendC::DataCopy(l1Tensor, gmTile);
```

## 性能优化建议

### 1. 利用 L1 Buffer 做缓存
- 对于需要多次使用的矩阵块，优先搬运到 L1
- L1 容量有限（512KB），合理规划左/右矩阵占用

### 2. 选择合适的 Layout
- **NZ Layout**：适合 matmul 左矩阵（A）
- **ZN Layout**：适合 matmul 右矩阵（B，转置情况）
- 分形尺寸：16 × (32/sizeof(T))，确保对齐

### 3. 对齐要求
- 起始地址：32 字节对齐
- 数据长度：32 字节对齐
- NZ 分形：内层 16 × 16 元素

### 4. 连续搬运优先
- 连续搬运性能优于非连续搬运
- 如果必须非连续，尽量保持外层矩阵列方向连续

## 常见错误

### 1. Layout 不匹配
**错误现象**：编译报错或运行时搬运结果错误

**原因**：源 Layout 和目标 Layout 的 Shape 不一致

**解决方法**：
```cpp
// 错误：Shape 不匹配
auto srcLayout = MakeRowMajorLayout<half>(128, 64);
auto dstLayout = MakeNZLayout<half>(120, 60);  // ❌ 尺寸不一致

// 正确：Shape 一致
auto srcLayout = MakeRowMajorLayout<half>(128, 64);
auto dstLayout = MakeNZLayout<half>(128, 64);  // ✅
```

### 2. Buffer 位置错误
**错误现象**：编译报错

**原因**：TensorTrait 的 TPosition 与实际 Buffer 不匹配

**解决方法**：
```cpp
// 错误：Buffer 位置不匹配
auto trait = MakeTensorTrait<half, TPosition::A1>(layout);
GlobalTensor<decltype(trait)> gmTensor;  // ❌ A1 用于 LocalTensor

// 正确：
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(layout);  // ✅ GM
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(layout);  // ✅ A1
```

### 3. 地址未设置
**错误现象**：运行时地址错误或卡死

**原因**：GlobalTensor 未调用 SetGlobalBuffer

**解决方法**：
```cpp
GlobalTensor<TraitType> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);  // ✅ 必须设置地址
```

## 完整示例

参见：
- [基础矩阵乘法示例](../10_examples/basic_matmul.md) - 完整的 GM→L1→L0→Compute→GM 流程
- [DataCopy 格式转换示例](data_copy_gm2l1.md#完整示例) - ND→NZ 转换代码

## 下一阶段

数据已搬运到 L1 Buffer，下一阶段将通过 [LoadData](../05_data_movement_l12l0/load_data.md) 接口将数据从 L1 搬运到 L0A/L0B Buffer，为矩阵计算做准备。

---

**相关文档**：
- [上一阶段：分块切分](../03_tiling_partitioning/tile_operations.md)
- [下一阶段：L1→L0 搬运](../05_data_movement_l12l0/l12l0_overview.md)
- [返回目录](../README.md)
