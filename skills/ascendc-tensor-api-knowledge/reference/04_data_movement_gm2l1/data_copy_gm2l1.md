# DataCopy 接口详解（GM → L1）

## 总体作用

`DataCopy` 接口用于执行 Global Memory（GM）到 L1 Buffer 之间的数据搬运，支持随路 Layout 格式转换（如 RowMajor → NZ），是 Cube 核算子数据输入的核心接口。

## 使用场景

### 适用场景
- ✅ 将 GM 上的输入矩阵搬运到 L1 Buffer（A1/B1 位置）
- ✅ 需要进行格式转换（ND → NZ、RowMajor → NZ 等）
- ✅ 支持连续和非连续数据搬运
- ✅ 矩阵乘法、卷积等 Cube 计算算子的数据准备

### 不适用场景
- ❌ L1 → L0 搬运（应使用 `LoadData` 接口）
- ❌ L0C → GM 搬运（应使用 `FixPipe` 接口）
- ❌ Vector 核的数据搬运（应使用传统 DataCopy Ext 接口）

## 函数原型

```cpp
template <const DataCopyTrait& trait = DEFAULT_DATA_COPY_TRAIT, 
          typename DstTensor, typename SrcTensor>
__aicore__ inline void DataCopy(const DstTensor& dst, const SrcTensor& src)
```

### 模板参数说明

| 参数名 | 类型 | 说明 |
|-------|------|------|
| `DataCopyTrait` | `const DataCopyTrait&` | 预留参数，保持默认值即可 |
| `DstTensor` | `LocalTensor<TensorTrait>` | 目标张量，必须为 L1 Buffer（A1/B1/C1 位置） |
| `SrcTensor` | `GlobalTensor<TensorTrait>` 或 `LocalTensor<TensorTrait>` | 源张量，通常为 GM 或其他 Local Buffer |

### 参数说明

| 参数名 | 输入/输出 | 说明 |
|-------|----------|------|
| `dst` | 输出 | 目的张量，LocalTensor 类型，TPosition 为 A1/B1/C1 |
| `src` | 输入 | 源张量，GlobalTensor 或 LocalTensor 类型 |

## 返回值

无返回值（void）

## 约束说明

### 1. Buffer 位置约束

| 源位置 | 目的位置 | 是否支持 | 说明 |
|--------|---------|---------|------|
| GM | A1 | ✅ | 左矩阵输入，matmul 使用 |
| GM | B1 | ✅ | 右矩阵输入，matmul 使用 |
| GM | C1 | ✅ | L1 Buffer 其他用途 |
| L1 | A1 | ✅ | L1 内部搬运 |
| L1 | C2 (BiasTable) | ✅ | Bias 数据搬运 |
| L1 | C2PIPE2GM (Fixpipe) | ✅ | Fixpipe Buffer 搬运 |

### 2. Layout 约束

**GM → A1/B1（矩阵计算场景）**

| 源 Layout | 目标 Layout | 是否支持 | 约束条件 |
|----------|-----------|---------|---------|
| RowMajor | NZ | ✅ | 仅支持连续排布 |
| ColumnMajor | NZ | ✅ | 仅支持连续排布 |
| ND | ND | ✅ | 支持连续和非连续 |
| NZ | NZ | ✅ | 支持连续和非连续，外层列方向必须连续 |
| ZN | ZN | ✅ | 支持连续和非连续 |
| ZZ | ZZ | ✅ | 支持连续和非连续 |

**约束细节**：
- NZ Layout 内层矩阵 Shape 固定为：`16 × (32 / sizeof(T))`
- 非连续搬运时，外层矩阵列方向必须连续（StrideColumn1 = StrideRow1 × ShapeRow1）

### 3. 数据对齐约束

| 存储位置 | 起始地址对齐 | 数据长度对齐 |
|---------|------------|------------|
| GM | 无要求 | 32 字节对齐 |
| L1 (A1/B1/C1) | 32 字节对齐 | 32 字节对齐 |
| BiasTable (C2) | 64 字节对齐 | 64 字节对齐 |
| Fixpipe (C2PIPE2GM) | 128 字节对齐 | 128 字节对齐 |

### 4. 数据类型约束

| 源类型 | 目标类型 | 是否支持 |
|--------|---------|---------|
| half | half | ✅ |
| bfloat16_t | bfloat16_t | ✅ |
| float | float | ✅ |
| int8_t | int8_t | ✅ |
| int16_t | int16_t | ✅ |
| int32_t | int32_t | ✅ |
| uint8_t | uint8_t | ✅ |
| uint16_t | uint16_t | ✅ |
| uint32_t | uint32_t | ✅ |

**注意**：源和目标的基础数据类型必须一致，不支持自动类型转换。

### 5. Shape 维度约束
- Shape 和 Stride 最多支持 4 个维度
- 不同 Buffer 位置的维度配置有固定要求（详见 Layout 文档）

## 基本用法

### 示例 1：RowMajor → NZ 格式转换（matmul 左矩阵）

```cpp
#include "tensor_api/tensor_api_impl.h"

using namespace AscendC;

// 假设矩阵尺寸：M=128, K=64
constexpr size_t M = 128;
constexpr size_t K = 64;

// Step 1: 定义 GM 上的 Layout（RowMajor）
auto srcLayout = MakeRowMajorLayout<half>(M, K);
// srcLayout: Shape((1, 128), (1, 64)), Stride((0, 64), (0, 1))

// Step 2: 定义 L1 上的 Layout（NZ）
auto dstLayout = MakeNZLayout<half>(M, K);
// dstLayout: Shape((16, 8), (16, 4)), Stride((16, 128), (1, 2048))
//            内层: 16 × 16, 外层: (128/16) × (64/16)

// Step 3: 构造 TensorTrait
auto srcTrait = MakeTensorTrait<half, TPosition::GM>(srcLayout);
auto dstTrait = MakeTensorTrait<half, TPosition::A1>(dstLayout);

// Step 4: 构造 Tensor
GlobalTensor<decltype(srcTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);  // 设置 GM 地址

LocalTensor<decltype(dstTrait)> l1Tensor;
l1Tensor.SetTensorTrait(dstTrait);

// Step 5: 执行 DataCopy（自动格式转换）
DataCopy(l1Tensor, gmTensor);
// 编译器会自动生成 ND → NZ 的格式转换指令
```

### 示例 2：带 Tile 切分的 GM → L1 搬运

```cpp
#include "tensor_api/tensor_api_impl.h"

using namespace AscendC;

// 全局矩阵尺寸
constexpr size_t M_GLOBAL = 1024;
constexpr size_t K_GLOBAL = 512;

// 当前核处理的 tile 尺寸
constexpr size_t M_TILE = 128;
constexpr size_t K_TILE = 64;

// Step 1: 构造全局 Layout 和 Tensor
auto gmLayout = MakeRowMajorLayout<half>(M_GLOBAL, K_GLOBAL);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);

GlobalTensor<decltype(gmTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);

// Step 2: 定义 Tile 并切分
auto tile = MakeTile<M_TILE, K_TILE>();
auto gmTile = ZippedDivided(gmTensor, tile, blockIdx_x, blockIdx_y);

// Step 3: 构造 L1 Layout 和 Tensor
auto l1Layout = MakeNZLayout<half>(M_TILE, K_TILE);
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);

LocalTensor<decltype(l1Trait)> l1Tensor;
l1Tensor.SetTensorTrait(l1Trait);

// Step 4: DataCopy tile 数据
DataCopy(l1Tensor, gmTile);
// 只搬运当前核负责的 128×64 数据块
```

### 示例 3：Bias 数据搬运（L1 → BiasTable）

```cpp
#include "tensor_api/tensor_api_impl.h"

using namespace AscendC;

constexpr size_t N = 1024;  // Bias 向量长度

// Step 1: L1 上的 Bias（RowMajor）
auto l1Layout = MakeRowMajorLayout<half>(1, N);
auto l1Trait = MakeTensorTrait<half, TPosition::C1>(l1Layout);

LocalTensor<decltype(l1Trait)> l1Tensor;
l1Tensor.SetTensorTrait(l1Trait);
// ... 假设 L1 上已有数据

// Step 2: BiasTable 上的 Bias（RowMajor）
auto biasLayout = MakeRowMajorLayout<half>(1, N);
auto biasTrait = MakeTensorTrait<half, TPosition::C2>(biasLayout);  // C2 = BiasTable

LocalTensor<decltype(biasTrait)> biasTensor;
biasTensor.SetTensorTrait(biasTrait);

// Step 3: DataCopy L1 → BiasTable
DataCopy(biasTensor, l1Tensor);
```

## 高级用法

### 示例 4：非连续搬运（带步长）

```cpp
// 假设需要搬运的矩阵在 GM 上有步长（非连续存储）
// 例如：只搬运奇数行

constexpr size_t M = 128;
constexpr size_t K = 64;
constexpr size_t GM_STRIDE_M = 256;  // GM 上相邻行间隔 256 个元素

// Step 1: 构造非连续的 Layout
// Shape: (1, 128), (1, 64)
// Stride: (0, 256), (0, 1)  - 行方向步长 256，列方向步长 1
auto srcLayout = MakeLayout(
    MakeShape(Int<1>{}, Int<M>{}), Int<1>{}, Int<K>{}),
    MakeStride((Int<0>{}, Int<GM_STRIDE_M>{}), (Int<0>{}, Int<1>{}))
);

// Step 2: 目标 Layout（连续 NZ）
auto dstLayout = MakeNZLayout<half>(M, K);

// Step 3: 构造 Trait 和 Tensor
auto srcTrait = MakeTensorTrait<half, TPosition::GM>(srcLayout);
auto dstTrait = MakeTensorTrait<half, TPosition::A1>(dstLayout);

GlobalTensor<decltype(srcTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);

LocalTensor<decltype(dstTrait)> l1Tensor;
l1Tensor.SetTensorTrait(dstTrait);

// Step 4: DataCopy（自动处理步长）
DataCopy(l1Tensor, gmTensor);
```

### 示例 5：矩阵转置（ColumnMajor → NZ）

```cpp
// B 矩阵转置场景：K×N → N×K
constexpr size_t K = 64;
constexpr size_t N = 128;

// GM 上存储为 K×N（ColumnMajor）
auto srcLayout = MakeColumnMajorLayout<half>(K, N);

// L1 上需要 N×K 的 NZ 格式
auto dstLayout = MakeNZLayout<half>(N, K);  // 注意尺寸是 N×K

auto srcTrait = MakeTensorTrait<half, TPosition::GM>(srcLayout);
auto dstTrait = MakeTensorTrait<half, TPosition::B1>(dstLayout);

GlobalTensor<decltype(srcTrait)> bGlobal;
bGlobal.SetGlobalBuffer((__gm__ half*)b_gm_addr);

LocalTensor<decltype(dstTrait)> b1Local;
b1Local.SetTensorTrait(dstTrait);

// DataCopy 会自动处理转置和格式转换
DataCopy(b1Local, bGlobal);
```

## 性能优化建议

### 1. 优先使用连续搬运
- 连续搬运性能优于非连续搬运
- 尽量保证源数据在 GM 上连续存储

### 2. 合理设置 Tile 大小
- Tile 大小应匹配 L1 Buffer 容量（512KB）
- 左右矩阵 Tile 共享 L1，需要平衡分配

### 3. 利用双缓冲
- 为 GM→L1 搬运设置双缓冲，与 L1→L0 搬运并行
- 需要在 Queue 中分配 2 个 buffer

### 4. 地址对齐
- 确保 GM 地址至少 32 字节对齐
- L1 Buffer 地址 32 字节对齐（编译器自动处理）

### 5. 减小搬运粒度
- 一次搬运大块数据比多次搬运小块更高效
- 但要注意 L1 Buffer 容量限制

## 常见错误

### 错误 1：Layout Shape 不匹配

```cpp
// ❌ 错误：源和目标 Shape 不一致
auto srcLayout = MakeRowMajorLayout<half>(128, 64);
auto dstLayout = MakeNZLayout<half>(120, 60);  // Shape 不匹配！

// ✅ 正确：Shape 一致
auto srcLayout = MakeRowMajorLayout<half>(128, 64);
auto dstLayout = MakeNZLayout<half>(128, 64);  // 128 = 16*8, 64 = 16*4
```

### 错误 2：Buffer 位置不匹配

```cpp
// ❌ 错误：GlobalTensor 的 TPosition 不是 GM
auto trait = MakeTensorTrait<half, TPosition::A1>(layout);
GlobalTensor<decltype(trait)> gmTensor;  // A1 是 L1 位置！

// ✅ 正确：使用 GM 位置
auto trait = MakeTensorTrait<half, TPosition::GM>(layout);
GlobalTensor<decltype(trait)> gmTensor;
```

### 错误 3：忘记设置 GM 地址

```cpp
// ❌ 错误：未调用 SetGlobalBuffer
GlobalTensor<TraitType> gmTensor;
DataCopy(l1Tensor, gmTensor);  // 运行时地址错误！

// ✅ 正确：设置 GM 地址
GlobalTensor<TraitType> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);
DataCopy(l1Tensor, gmTensor);
```

### 错误 4：数据类型不匹配

```cpp
// ❌ 错误：源和目标数据类型不一致
auto srcTrait = MakeTensorTrait<half, TPosition::GM>(srcLayout);
auto dstTrait = MakeTensorTrait<float, TPosition::A1>(dstLayout);  // half → float

GlobalTensor<decltype(srcTrait)> gmTensor;
LocalTensor<decltype(dstTrait)> l1Tensor;
DataCopy(l1Tensor, gmTensor);  // 编译错误！

// ✅ 正确：数据类型一致
auto srcTrait = MakeTensorTrait<half, TPosition::GM>(srcLayout);
auto dstTrait = MakeTensorTrait<half, TPosition::A1>(dstLayout);  // half → half
```

## 与传统 API 对比

| 特性 | Tensor API DataCopy | 传统 DataCopy (Nd2NzParams) |
|-----|-------------------|---------------------------|
| Layout 表达 | 通过 Layout 模板类型 | 通过参数结构体 |
| 格式转换 | 自动（基于 Layout） | 手动设置参数 |
| 类型安全 | 编译期检查 | 运行时检查 |
| 代码可读性 | 高（意图明确） | 中（参数复杂） |
| 调试难度 | 低（编译错误明确） | 高（运行时错误） |

**Tensor API 示例**：
```cpp
auto srcLayout = MakeRowMajorLayout<half>(128, 64);
auto dstLayout = MakeNZLayout<half>(128, 64);
auto srcTrait = MakeTensorTrait<half, TPosition::GM>(srcLayout);
auto dstTrait = MakeTensorTrait<half, TPosition::A1>(dstLayout);
GlobalTensor<decltype(srcTrait)> gmTensor;
LocalTensor<decltype(dstTrait)> l1Tensor;
DataCopy(l1Tensor, gmTensor);  // 简洁明了
```

**传统 API 示例**：
```cpp
Nd2NzParams nd2nzParams;
nd2nzParams.ndNum = 1;
nd2nzParams.nValue = 128;
nd2nzParams.dValue = 64;
nd2nzParams.srcNdMatrixStride = 0;
nd2nzParams.srcDValue = 64;
nd2nzParams.dstNzC0Stride = CeilCubeBlock(128) * CUBE_BLOCK;
nd2nzParams.dstNzNStride = 1;
nd2nzParams.dstNzMatrixStride = 0;
DataCopy(l1Tensor, gmTensor, nd2nzParams);  // 参数复杂
```

## 完整示例

参见：
- [基础矩阵乘法](../../10_examples/basic_matmul.md) - 完整的 matmul 实现，包含 GM→L1→L0→Compute→GM 全流程
- [GM→L1 总览](gm2l1_overview.md) - 本阶段的详细说明

## 相关接口

- [LoadData](../05_data_movement_l12l0/load_data.md) - L1 → L0 搬运接口
- [FixPipe](../07_data_movement_l0c2gm/fixpipe.md) - L0C → GM 写回接口
- [MakeLayout](../02_tensor_definition/layout_construction.md) - Layout 构造接口
- [MakeTensorTrait](../02_tensor_definition/tensor_construction.md) - TensorTrait 构造接口

## 参考文档

- [现有 DataCopy 文档](../../../asc-devkit/docs/api/context/tensor_api/arch/DataCopy.md)
- [NPU 存储层次](../01_fundamentals/memory_hierarchy.md)
- [分形布局详解](../01_fundamentals/fractal_layouts.md)

---

**上一接口**：[Layout 构造](../02_tensor_definition/layout_construction.md)  
**下一接口**：[LoadData](../05_data_movement_l12l0/load_data.md)  
**返回目录**：[GM→L1 搬运总览](gm2l1_overview.md)
