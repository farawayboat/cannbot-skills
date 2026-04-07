# Layout 与层次化表述法

## 总体作用

Layout 是 Tensor API 的核心概念，用于描述张量数据在内存中的排布方式。通过 **Shape**（形状）和 **Stride**（步长）的组合，Layout 可以表达从简单的行优先/列优先到复杂的分形格式等各种内存布局。

**为什么需要 Layout？**
- NPU 硬件对不同 Buffer 有不同的数据排布要求
- 不同计算单元（Cube/Vector）需要不同的数据格式
- 同一份逻辑数据可能有多种内存排布方式
- Layout 让编译器自动处理格式转换和数据搬运

## 核心概念

### 1. Shape（形状）

Shape 定义张量的逻辑形状，即各维度的大小。

```cpp
// 一维张量：长度为 128
auto shape1D = MakeShape(128);

// 二维矩阵：128 行 × 64 列
auto shape2D = MakeShape(128, 64);

// 三维张量：32 × 64 × 128
auto shape3D = MakeShape(32, 64, 128);

// 四维张量：Batch × Channel × Height × Width
auto shape4D = MakeShape(16, 32, 64, 128);
```

**Shape 本质**：`Std::tuple<Integral...>`，每个元素表示对应维度的大小。

### 2. Stride（步长）

Stride 定义各维度在内存中的步长，即相邻元素在内存地址上的间隔（单位：元素个数）。

```cpp
// 行优先矩阵（RowMajor）
// Shape: (128, 64)
// Stride: (64, 1)  <- 行步长 64，列步长 1
auto strideRowMajor = MakeStride(64, 1);

// 列优先矩阵（ColumnMajor）
// Shape: (128, 64)
// Stride: (1, 128)  <- 行步长 1，列步长 128
auto strideColMajor = MakeStride(1, 128);
```

**Stride 本质**：`Std::tuple<Integral...>`，每个元素表示对应维度的步长。

### 3. Layout 的构成

```cpp
template <typename ShapeType, typename StrideType>
struct Layout {
    ShapeType shape;    // 形状
    StrideType stride;  // 步长
    
    // 坐标到内存索引的映射
    template <typename CoordType>
    auto operator()(const CoordType& coord) const;
};
```

**Layout = Shape + Stride**
- Shape 描述"是什么"（逻辑形状）
- Stride 描述"在哪里"（内存位置）
- Layout 将逻辑坐标映射到内存地址

## 基本用法

### 示例 1：行优先矩阵（RowMajor）

```cpp
// 4×2 矩阵，行优先存储
auto shape = MakeShape(4, 2);  // 4 行 2 列
auto stride = MakeStride(2, 1); // 行步长 2，列步长 1
auto layout = MakeLayout(shape, stride);
```

**内存排布**：
```
逻辑视图          内存地址视图
┌─────┬─────┐    地址: 0  1  2  3  4  5  6  7  8  9  10 11 12 13
│ a00 │ a01 │    元素: 00 01 10 11 20 21 30 31
├─────┼─────┤           ↑  ↑  ↑  ↑  ↑  ↑  ↑  ↑
│ a10 │ a11 │          行0  行1  行2  行3
├─────┼─────┤
│ a20 │ a21 │
├─────┼─────┤
│ a30 │ a31 │
└─────┴─────┘
```

**坐标到地址映射**：
```
元素 (i, j) 的地址 = i * Stride[0] + j * Stride[1]
                  = i * 2 + j * 1

例如：(2, 1) -> 2 * 2 + 1 * 1 = 5
      a21 存储在地址 5
```

### 示例 2：列优先矩阵（ColumnMajor）

```cpp
// 4×2 矩阵，列优先存储
auto shape = MakeShape(4, 2);  // 4 行 2 列
auto stride = MakeStride(1, 4); // 行步长 1，列步长 4
auto layout = MakeLayout(shape, stride);
```

**内存排布**：
```
逻辑视图          内存地址视图
┌─────┬─────┐    地址: 0  1  2  3  4  5  6  7  8  9  10 11 12 13
│ a00 │ a01 │    元素: 00 10 20 30 01 11 21 31
├─────┼─────┤           ↑  ↑  ↑  ↑  ↑  ↑  ↑  ↑
│ a10 │ a11 │          列0  列1
├─────┼─────┤
│ a20 │ a21 │
├─────┼─────┤
│ a30 │ a31 │
└─────┴─────┘
```

**坐标到地址映射**：
```
元素 (i, j) 的地址 = i * Stride[0] + j * Stride[1]
                  = i * 1 + j * 4

例如：(2, 1) -> 2 * 1 + 1 * 4 = 6
      a21 存储在地址 6
```

## 层次化表述法

### 为什么需要层次化表述？

简单 Shape/Stride 可以表达行优先/列优先，但无法表达复杂的分形格式（如 NZ/ZN）。层次化表述法允许 Shape/Stride 的元素本身也是元组（tuple），从而表达多层嵌套的内存排布。

### 层次化结构

```cpp
// 层次化 Layout 通用格式
Layout = ((Shape) : (Stride))
Shape = ((ShapeRow0, ShapeRow1), (ShapeColumn0, ShapeColumn1))
Stride = ((StrideRow0, StrideRow1), (StrideColumn0, StrideColumn1))
```

**含义**：
- **内层矩阵**：ShapeRow0 × ShapeColumn0，表示最内层的分块大小
- **外层矩阵**：ShapeRow1 × ShapeColumn1，表示有多少个内层分块
- **两层结构**：先定位外层块，再定位内层元素

### 示例 3：层次化 Layout（两层矩阵）

```cpp
// 两层矩阵示例
// Shape: ((2, 3), (2, 4))
// Stride: ((1, 4), (2, 12))

auto shape = MakeShape(
    MakeShape(2, 3),   // 行方向：(内层 2 行，外层 3 块)
    MakeShape(2, 4)    // 列方向：(内层 2 列，外层 4 块)
);

auto stride = MakeStride(
    MakeStride(1, 4),  // 行步长：(内层步长 1，外层步长 4)
    MakeStride(2, 12)  // 列步长：(内层步长 2，外层步长 12)
);

auto layout = MakeLayout(shape, stride);
```

**内存排布示意图**：
```
外层矩阵：3 × 4 块
内层矩阵：每块 2 × 2 元素

┌─────────┬─────────┬─────────┬─────────┐
│ 内层0,0 │ 内层0,1 │ 内层0,2 │ 内层0,3 │
│  2×2    │  2×2    │  2×2    │  2×2    │
├─────────┼─────────┼─────────┼─────────┤
│ 内层1,0 │ 内层1,1 │ 内层1,2 │ 内层1,3 │
│  2×2    │  2×2    │  2×2    │  2×2    │
├─────────┼─────────┼─────────┼─────────┤
│ 内层2,0 │ 内层2,1 │ 内层2,2 │ 内层2,3 │
│  2×2    │  2×2    │  2×2    │  2×2    │
└─────────┴─────────┴─────────┴─────────┘

总形状：(2×3) × (2×4) = 6 × 8 = 48 元素
```

**层次化索引**：
```
元素 (外层行 i1, 内层行 i0, 外层列 j1, 内层列 j0) 的地址：
addr = i1 * StrideRow1 + i0 * StrideRow0 
     + j1 * StrideColumn1 + j0 * StrideColumn0

例如：(外层 1, 内层 0, 外层 2, 内层 1)
     = 1 * 4 + 0 * 1 + 2 * 12 + 1 * 2
     = 4 + 0 + 24 + 2 = 30
```

### 示例 4：完整内存排布图

假设 `Shape = ((2, 3), (2, 4))`, `Stride = ((1, 4), (2, 12))`：

```
内存地址: 0  1  2  3  4  5  6  7  8  9  10 11 12 13 14 15 ...
元素:    00 10 01 11 02 12 20 30 21 31 22 32 40 50 41 51 ...
         └内层0,0┘ └内层0,1┘ └内层0,2┘ └内层0,3┘

内存地址: ... 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 ...
元素:    ... 03 13 04 14 05 15 23 33 24 34 25 35 43 53 44 54 ...
             └内层1,0┘ └内层1,1┘ └内层1,2┘ └内层1,3┘
```

## 常用 Layout 类型

### 1. RowMajor Layout（行优先）

```cpp
// 内层 Shape: (1, 1)  <- 单个元素
// 外层 Shape: (row, column)
// Stride: ((0, column), (0, 1))

auto layout = MakeRowMajorLayout<T>(row, column);

// 示例：128×64 矩阵
auto layout128x64 = MakeRowMajorLayout<half>(128, 64);
// Shape: ((1, 128), (1, 64))
// Stride: ((0, 64), (0, 1))
```

**特点**：
- 内层只有 1 个元素（无分块）
- 外层按行优先连续存储
- 适合 GM 上的 ND 格式数据

### 2. ColumnMajor Layout（列优先）

```cpp
// 内层 Shape: (1, 1)  <- 单个元素
// 外层 Shape: (row, column)
// Stride: ((0, 1), (0, row))

auto layout = MakeColumnMajorLayout<T>(row, column);

// 示例：128×64 矩阵
auto layout128x64 = MakeColumnMajorLayout<half>(128, 64);
// Shape: ((1, 128), (1, 64))
// Stride: ((0, 1), (0, 128))
```

**特点**：
- 内层只有 1 个元素（无分块）
- 外层按列优先连续存储
- 适合转置矩阵或特定算法需求

### 3. NZ Layout（N 字型分形）

```cpp
// 内层 Shape: (16, 16/sizeof(T))
// 外层 Shape: (row/16, column/16)
// Stride: ((16, row), (1, row*column/16))

auto layout = MakeNZLayout<T>(row, column);

// 示例：128×64 矩阵（half 类型）
auto layoutNZ = MakeNZLayout<half>(128, 64);
// Shape: ((16, 8), (16, 4))
// Stride: ((16, 128), (1, 2048))
// 内层: 16×16 (half=2字节, 16*2=32字节)
// 外层: (128/16)×(64/16) = 8×4
```

**特点**：
- 固定内层分块大小：16 × 16（half）或 16 × 8（float）
- 外层按 N 字型存储（外层行优先）
- **适合 Cube 核矩阵计算**
- 详细说明见 [分形布局详解](fractal_layouts.md)

### 4. ZN Layout（Z 字型分形）

```cpp
// 内层 Shape: (16/sizeof(T), 16)
// 外层 Shape: (row/16, column/16)
// Stride: ((1, column), (16, column*row/16))

auto layout = MakeZNLayout<T>(row, column);

// 示例：128×64 矩阵（half 类型）
auto layoutZN = MakeZNLayout<half>(128, 64);
// Shape: ((16, 8), (16, 4))
// Stride: ((1, 1024), (16, 64))
// 内层: 16×16
// 外层: 8×4
```

**特点**：
- 固定内层分块大小：16 × 16
- 外层按 Z 字型存储（外层列优先）
- 适合转置矩阵或特定计算模式
- 详细说明见 [分形布局详解](fractal_layouts.md)

## Layout 接口

### 1. MakeLayout

```cpp
template <typename ShapeType, typename StrideType>
__aicore__ inline constexpr auto MakeLayout(
    const ShapeType& shape, 
    const StrideType& stride
);
```

**作用**：根据 Shape 和 Stride 构造 Layout 对象

**示例**：
```cpp
auto shape = MakeShape(128, 64);
auto stride = MakeStride(64, 1);
auto layout = MakeLayout(shape, stride);
```

### 2. MakeShape

```cpp
template <typename... Integrals>
__aicore__ inline constexpr auto MakeShape(const Integrals&... dims);
```

**作用**：构造 Shape 对象

**示例**：
```cpp
auto shape1D = MakeShape(128);                    // 一维
auto shape2D = MakeShape(128, 64);               // 二维
auto shape3D = MakeShape(32, 64, 128);           // 三维
auto shapeHierarchical = MakeShape(             // 层次化
    MakeShape(16, 8), 
    MakeShape(16, 4)
);
```

### 3. MakeStride

```cpp
template <typename... Integrals>
__aicore__ inline constexpr auto MakeStride(const Integrals&... strides);
```

**作用**：构造 Stride 对象

**示例**：
```cpp
auto stride1D = MakeStride(1);                    // 一维
auto stride2D = MakeStride(64, 1);               // 二维
auto strideHierarchical = MakeStride(            // 层次化
    MakeStride(16, 128), 
    MakeStride(1, 2048)
);
```

### 4. GetShape / GetStride

```cpp
template <typename LayoutType>
__aicore__ inline constexpr auto GetShape(const LayoutType& layout);

template <typename LayoutType>
__aicore__ inline constexpr auto GetStride(const LayoutType& layout);
```

**作用**：从 Layout 中提取 Shape 或 Stride

**示例**：
```cpp
auto layout = MakeRowMajorLayout<half>(128, 64);
auto shape = GetShape(layout);   // ((1, 128), (1, 64))
auto stride = GetStride(layout); // ((0, 64), (0, 1))

// 访问 Shape 元素
size_t row = Std::get<0>(Std::get<0>(shape));  // 外层行数 = 128
size_t col = Std::get<1>(Std::get<1>(shape));  // 外层列数 = 64
```

### 5. 快速构造 Layout

```cpp
// 行优先 Layout
auto layoutRM = MakeRowMajorLayout<T>(row, column);

// 列优先 Layout
auto layoutCM = MakeColumnMajorLayout<T>(row, column);

// NZ 分形 Layout
auto layoutNZ = MakeNZLayout<T>(row, column);

// ZN 分形 Layout
auto layoutZN = MakeZNLayout<T>(row, column);
```

## Layout 选择指南

| 场景 | 推荐 Layout | 理由 |
|-----|-----------|------|
| GM 上的输入数据 | RowMajor | 通常是 ND 格式 |
| GM 上的输出数据 | RowMajor | 兼容性好 |
| L1 上的左矩阵（A） | NZ | Cube 核计算要求 |
| L1 上的右矩阵（B） | NZ 或 ZN | 取决于是否转置 |
| L0A/L0B Buffer | NZ | Cube 核硬件要求 |
| L0C Buffer | NZ | Cube 核输出格式 |
| Vector 核计算 | RowMajor/ND | Vector 核灵活性高 |

## 性能优化建议

### 1. 连续访问
- 连续 Layout（Stride=1）性能最优
- 避免跨步访问（Stride 过大）

### 2. 分块大小对齐
- NZ Layout 内层 16×16，确保外层维度是 16 的倍数
- 不对齐时会有 padding，浪费存储和计算

### 3. 选择正确的 Layout
- GM → L1：RowMajor → NZ（自动转换）
- L1 → L0：保持 NZ（避免二次转换）
- L0C → GM：NZ → RowMajor（自动转换）

## 常见错误

### 错误 1：Shape 和 Stride 维度不匹配

```cpp
// ❌ 错误：Shape 是 2D，Stride 是 1D
auto shape = MakeShape(128, 64);
auto stride = MakeStride(1);  // 维度不匹配！
auto layout = MakeLayout(shape, stride);  // 编译错误

// ✅ 正确：维度匹配
auto shape = MakeShape(128, 64);
auto stride = MakeStride(64, 1);  // 2D Stride
auto layout = MakeLayout(shape, stride);
```

### 错误 2：Stride 设置错误导致地址越界

```cpp
// ❌ 错误：Stride 过大
auto shape = MakeShape(128, 64);
auto stride = MakeStride(1000000, 1);  // 行步长过大！
// 访问元素 (127, 0) 时地址 = 127 * 1000000 = 越界！

// ✅ 正确：合理 Stride
auto stride = MakeStride(64, 1);  // 行步长 = 列数
```

### 错误 3：层次化 Layout 的 Stride 计算错误

```cpp
// ❌ 错误：外层 Stride 未考虑内层尺寸
// Shape: ((16, 8), (16, 4))
// Stride: ((16, 16), (1, 1))  // 外层 Stride 错误！

// ✅ 正确：外层 Stride = 内层尺寸 × 内层 Stride
// Stride: ((16, 16*8), (1, 1*16)) = ((16, 128), (1, 16))
```

## 总结

### 核心要点
1. **Layout = Shape + Stride**
   - Shape：逻辑形状
   - Stride：内存步长
   - Layout：坐标到地址的映射

2. **层次化表述法**
   - 支持多层嵌套结构
   - 表达复杂分形格式
   - Shape/Stride 元素可以是 tuple

3. **常用 Layout 类型**
   - RowMajor：行优先（GM 常用）
   - ColumnMajor：列优先（转置场景）
   - NZ/ZN：分形格式（Cube 核专用）

4. **Layout 接口**
   - MakeLayout/MakeShape/MakeStride：构造
   - GetShape/GetStride：查询
   - MakeRowMajorLayout/MakeNZLayout 等：快速构造

### 下一步
- [分形布局详解](fractal_layouts.md) - 深入理解 NZ/ZN Layout
- [NPU 存储层次](memory_hierarchy.md) - 了解各级 Buffer 的 Layout 要求
- [Tensor 构造接口](../02_tensor_definition/tensor_construction.md) - 如何使用 Layout 构造 Tensor

---

**上一页**：[Hello Tensor API](../00_quick_start/hello_tensor_api.md)  
**下一页**：[分形布局详解](fractal_layouts.md)  
**返回目录**：[文档导航](../README.md)
