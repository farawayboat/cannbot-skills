# Shape 和 Stride 定义

## 总体作用

Shape 和 Stride 是 Layout 的两个核心组成部分，分别定义张量的逻辑形状和内存步长。理解 Shape/Stride 是掌握 Tensor API 的基础。

## Shape（形状）

### 定义
Shape 定义张量在各维度上的大小，描述数据的逻辑形状。

### 基本用法

```cpp
#include "tensor_api/tensor_api_impl.h"
using namespace AscendC;

// 1D 张量
auto shape1D = MakeShape(128);  // 长度为 128 的向量

// 2D 矩阵
auto shape2D = MakeShape(128, 64);  // 128×64 矩阵

// 3D 张量
auto shape3D = MakeShape(32, 64, 128);  // 32×64×128 张量

// 4D 张量（NCHW）
auto shape4D = MakeShape(16, 32, 64, 64);  // Batch×Channel×Height×Width
```

### 层次化 Shape

```cpp
// 两层结构：外层 + 内层
auto shapeHierarchical = MakeShape(
    MakeShape(16, 8),   // 行方向：(内层16, 外层8)
    MakeShape(16, 4)    // 列方向：(内层16, 外层4)
);
// 实际形状：(16×8) × (16×4) = 128 × 64
```

### 访问 Shape 元素

```cpp
auto shape = MakeShape(128, 64);

// 使用 Std::get 访问
size_t row = Std::get<0>(shape);  // 128
size_t col = Std::get<1>(shape);  // 64

// 层次化 Shape
auto shapeH = MakeShape(MakeShape(16, 8), MakeShape(16, 4));
size_t innerRow = Std::get<0>(Std::get<0>(shapeH));  // 16
size_t outerRow = Std::get<1>(Std::get<0>(shapeH));  // 8
```

## Stride（步长）

### 定义
Stride 定义相邻元素在各维度上的内存地址间隔（单位：元素个数）。

### 基本用法

```cpp
// 行优先矩阵（RowMajor）
auto strideRM = MakeStride(64, 1);  // (行步长64, 列步长1)

// 列优先矩阵（ColumnMajor）
auto strideCM = MakeStride(1, 128);  // (行步长1, 列步长128)

// 3D 张量
auto stride3D = MakeStride(4096, 64, 1);  // (D1步长, D2步长, D3步长)
```

### 层次化 Stride

```cpp
// 两层结构
auto strideHierarchical = MakeStride(
    MakeStride(16, 128),   // 行步长：(内层16, 外层128)
    MakeStride(1, 2048)    // 列步长：(内层1, 外层2048)
);
```

### 坐标到地址映射

```cpp
// 行优先 2D 矩阵
auto shape = MakeShape(128, 64);
auto stride = MakeStride(64, 1);

// 元素 (i, j) 的地址 = i * stride[0] + j * stride[1]
// 例如：(10, 20) -> 10 * 64 + 20 * 1 = 660

// 层次化 Layout
auto shapeH = MakeShape(MakeShape(16, 8), MakeShape(16, 4));
auto strideH = MakeStride(MakeStride(16, 128), MakeStride(1, 2048));

// 元素 (i1, i0, j1, j0) 的地址 = 
//   i1 * 128 + i0 * 16 + j1 * 2048 + j0 * 1
```

## 常用 Stride 模式

### 1. 连续存储（Compact）

```cpp
// 2D 行优先
// Shape: (M, N)
// Stride: (N, 1)  <- 连续存储

auto shape = MakeShape(128, 64);
auto stride = MakeStride(64, 1);  // 连续
```

### 2. 非连续存储（Strided）

```cpp
// 带步长的矩阵
// Shape: (M, N)
// Stride: (stride_m, 1)  <- 行方向有步长

constexpr size_t GM_STRIDE_M = 256;
auto shape = MakeShape(128, 64);
auto stride = MakeStride(GM_STRIDE_M, 1);  // 非连续
```

### 3. 广播（Broadcasting）

```cpp
// 广播维度：Stride = 0
auto shape = MakeShape(1, 64);    // 1×64 向量
auto stride = MakeStride(0, 1);   // 行步长 0（广播）
```

## 接口列表

### MakeShape

```cpp
template <typename... Integrals>
__aicore__ inline constexpr auto MakeShape(const Integrals&... dims);
```

**作用**：构造 Shape 对象

**示例**：
```cpp
auto shape = MakeShape(128, 64, 32);
```

### MakeStride

```cpp
template <typename... Integrals>
__aicore__ inline constexpr auto MakeStride(const Integrals&... strides);
```

**作用**：构造 Stride 对象

**示例**：
```cpp
auto stride = MakeStride(4096, 32, 1);
```

### GetShape / GetStride

```cpp
template <typename LayoutType>
__aicore__ inline constexpr auto GetShape(const LayoutType& layout);

template <typename LayoutType>
__aicore__ inline constexpr auto GetStride(const LayoutType& layout);
```

**作用**：从 Layout 提取 Shape 或 Stride

**示例**：
```cpp
auto layout = MakeRowMajorLayout<half>(128, 64);
auto shape = GetShape(layout);
auto stride = GetStride(layout);
```

## 常见错误

### 错误 1：Shape 和 Stride 维度不匹配

```cpp
// ❌ 错误
auto shape = MakeShape(128, 64);   // 2D
auto stride = MakeStride(1);       // 1D，维度不匹配！

// ✅ 正确
auto shape = MakeShape(128, 64);
auto stride = MakeStride(64, 1);   // 2D
```

### 错误 2：Stride 导致地址越界

```cpp
// ❌ 错误：Stride 过大
auto shape = MakeShape(128, 64);
auto stride = MakeStride(1000000, 1);  // 访问 (127, 0) 时越界

// ✅ 正确
auto stride = MakeStride(64, 1);
```

## 最佳实践

1. **优先使用连续 Layout**：性能最优
2. **Shape 对齐**：矩阵尺寸尽量是 16 的倍数（分形要求）
3. **避免过大 Stride**：会导致缓存效率低下
4. **使用自动计算**：`MakeRowMajorLayout` 等接口自动计算 Stride

---

**相关文档**：
- [Coord 和 Tile 定义](coord_and_tile.md)
- [Layout 构造接口](layout_construction.md)
- [返回目录](../README.md)
