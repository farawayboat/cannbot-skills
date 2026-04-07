# Layout 构造接口

## 总体作用

Layout 构造接口提供多种方式创建 Layout 对象，包括手动构造、快速构造和预定义Layout模板。

## 接口列表

### 1. MakeLayout（手动构造）

```cpp
template <typename ShapeType, typename StrideType>
__aicore__ inline constexpr auto MakeLayout(
    const ShapeType& shape, 
    const StrideType& stride
);
```

**作用**：根据 Shape 和 Stride 手动构造 Layout

**参数**：
- `shape`：Shape 对象，定义张量形状
- `stride`：Stride 对象，定义内存步长

**返回值**：Layout 对象

**示例**：
```cpp
using namespace AscendC;

// 手动构造 RowMajor Layout
auto shape = MakeShape(128, 64);
auto stride = MakeStride(64, 1);
auto layout = MakeLayout(shape, stride);

// 手动构造层次化 Layout
auto shapeH = MakeShape(
    MakeShape(16, 8),
    MakeShape(16, 4)
);
auto strideH = MakeStride(
    MakeStride(16, 128),
    MakeStride(1, 2048)
);
auto layoutH = MakeLayout(shapeH, strideH);
```

### 2. MakeRowMajorLayout（行优先）

```cpp
template <typename T>
__aicore__ inline constexpr auto MakeRowMajorLayout(
    size_t row, 
    size_t column
);
```

**作用**：快速构造连续的行优先 Layout

**参数**：
- `T`：数据类型（half/float/int8_t 等）
- `row`：行数
- `column`：列数

**返回值**：RowMajor Layout 对象

**Layout 结构**：
```
Shape:  ((1, row), (1, column))
Stride: ((0, column), (0, 1))
```

**示例**：
```cpp
// 128×64 矩阵，行优先存储
auto layout = MakeRowMajorLayout<half>(128, 64);

// 等价于：
auto shape = MakeShape(MakeShape(1, 128), MakeShape(1, 64));
auto stride = MakeStride(MakeStride(0, 64), MakeStride(0, 1));
auto layout = MakeLayout(shape, stride);
```

**适用场景**：
- ✅ GM 上的 ND 格式数据
- ✅ Vector 核计算
- ✅ 输入/输出张量

### 3. MakeColumnMajorLayout（列优先）

```cpp
template <typename T>
__aicore__ inline constexpr auto MakeColumnMajorLayout(
    size_t row, 
    size_t column
);
```

**作用**：快速构造连续的列优先 Layout

**参数**：
- `T`：数据类型
- `row`：行数
- `column`：列数

**返回值**：ColumnMajor Layout 对象

**Layout 结构**：
```
Shape:  ((1, row), (1, column))
Stride: ((0, 1), (0, row))
```

**示例**：
```cpp
// 128×64 矩阵，列优先存储
auto layout = MakeColumnMajorLayout<half>(128, 64);

// 等价于：
auto shape = MakeShape(MakeShape(1, 128), MakeShape(1, 64));
auto stride = MakeStride(MakeStride(0, 1), MakeStride(0, 128));
auto layout = MakeLayout(shape, stride);
```

**适用场景**：
- ✅ 转置矩阵
- ✅ 特定算法需求
- ✅ 列优先存储格式

### 4. MakeNZLayout（N字型分形）

```cpp
template <typename T>
__aicore__ inline constexpr auto MakeNZLayout(
    size_t row, 
    size_t column
);
```

**作用**：快速构造连续的 NZ 分形 Layout

**参数**：
- `T`：数据类型
- `row`：行数（必须是16的倍数）
- `column`：列数（必须是16或32/sizeof(T)的倍数）

**返回值**：NZ Layout 对象

**Layout 结构**：
```
Shape:  ((16, row/16), (16/sizeof(T), column/(16/sizeof(T))))
Stride: ((16/sizeof(T), row), (1, row*column/16))
```

**示例**：
```cpp
// 128×64 矩阵（half），NZ 分形
auto layout = MakeNZLayout<half>(128, 64);

// 内层分块：16×16
// 外层分块：8×4
// Shape:  ((16, 8), (16, 4))
// Stride: ((16, 128), (1, 2048))
```

**适用场景**：
- ✅ **Cube 核矩阵乘法左矩阵（A）**
- ✅ L1 Buffer（A1）
- ✅ L0A Buffer（A2）

### 5. MakeZNLayout（Z字型分形）

```cpp
template <typename T>
__aicore__ inline constexpr auto MakeZNLayout(
    size_t row, 
    size_t column
);
```

**作用**：快速构造连续的 ZN 分形 Layout

**参数**：
- `T`：数据类型
- `row`：行数
- `column`：列数

**返回值**：ZN Layout 对象

**Layout 结构**：
```
Shape:  ((16/sizeof(T), row/(16/sizeof(T))), (16, column/16))
Stride: ((1, column), (16/sizeof(T), row*column/16))
```

**示例**：
```cpp
// 64×128 矩阵（half），ZN 分形
auto layout = MakeZNLayout<half>(64, 128);

// 内层分块：16×16
// 外层分块：4×8
// Shape:  ((16, 4), (16, 8))
// Stride: ((1, 1024), (16, 64))
```

**适用场景**：
- ✅ **Cube 核矩阵乘法右矩阵（B，转置场景）**
- ✅ L1 Buffer（B1）
- ✅ L0B Buffer（B2）

## Layout 查询接口

### GetShape

```cpp
template <typename LayoutType>
__aicore__ inline constexpr auto GetShape(const LayoutType& layout);
```

**作用**：从 Layout 提取 Shape

**示例**：
```cpp
auto layout = MakeRowMajorLayout<half>(128, 64);
auto shape = GetShape(layout);
// shape = ((1, 128), (1, 64))
```

### GetStride

```cpp
template <typename LayoutType>
__aicore__ inline constexpr auto GetStride(const LayoutType& layout);
```

**作用**：从 Layout 提取 Stride

**示例**：
```cpp
auto layout = MakeRowMajorLayout<half>(128, 64);
auto stride = GetStride(layout);
// stride = ((0, 64), (0, 1))
```

### Size

```cpp
template <typename LayoutType>
__aicore__ inline constexpr auto Size(const LayoutType& layout);
```

**作用**：返回 Layout 的总元素个数

**示例**：
```cpp
auto layout = MakeRowMajorLayout<half>(128, 64);
auto size = Size(layout);  // 128 * 64 = 8192
```

### Rank

```cpp
template <typename LayoutType>
__aicore__ inline constexpr auto Rank(const LayoutType& layout);
```

**作用**：返回 Layout 的维度数

**示例**：
```cpp
auto layout = MakeRowMajorLayout<half>(128, 64);
auto rank = Rank(layout);  // 2
```

## 非连续 Layout 构造

### 带步长的 RowMajor Layout

```cpp
// GM 上带步长的矩阵
constexpr size_t M = 128;
constexpr size_t K = 64;
constexpr size_t GM_STRIDE_M = 256;  // GM 上行步长

auto shape = MakeShape(MakeShape(1, M), MakeShape(1, K));
auto stride = MakeStride(
    MakeStride(0, GM_STRIDE_M),  // 外层行步长
    MakeStride(0, 1)              // 列步长
);
auto layout = MakeLayout(shape, stride);
```

### 带 Padding 的 NZ Layout

```cpp
// 矩阵尺寸未对齐，需要 padding
constexpr size_t M = 120;
constexpr size_t K = 60;
constexpr size_t M_PAD = ((M + 15) / 16) * 16;  // 128
constexpr size_t K_PAD = ((K + 15) / 16) * 16;  // 64

// 自动 padding
auto layout = MakeNZLayout<half>(M_PAD, K_PAD);

// 实际使用时只访问前 120×60 个元素
```

## Layout 选择指南

### 按 Buffer 位置选择

| Buffer 位置 | 推荐 Layout | 构造接口 |
|-----------|----------|---------|
| GM（输入） | RowMajor | `MakeRowMajorLayout` |
| GM（输出） | RowMajor | `MakeRowMajorLayout` |
| A1（左矩阵） | NZ | `MakeNZLayout` |
| B1（右矩阵） | NZ 或 ZN | `MakeNZLayout` 或 `MakeZNLayout` |
| A2（L0A） | NZ | `MakeNZLayout` |
| B2（L0B） | NZ 或 ZN | `MakeNZLayout` 或 `MakeZNLayout` |
| CO1（L0C） | NZ | `MakeNZLayout` |

### 按算子类型选择

| 算子 | A 矩阵 | B 矩阵 | C 矩阵 |
|-----|-------|-------|-------|
| matmul | NZ | NZ | NZ |
| matmul (B转置) | NZ | ZN | NZ |
| conv2d | NZ | NZ | NZ |

## 完整示例

### 示例 1：matmul 的 Layout 定义

```cpp
// C = A × B + Bias
// A: 128×64, B: 64×256, C: 128×256, Bias: 1×256

// GM Layout
auto gmLayoutA = MakeRowMajorLayout<half>(128, 64);
auto gmLayoutB = MakeRowMajorLayout<half>(64, 256);
auto gmLayoutC = MakeRowMajorLayout<float>(128, 256);
auto gmLayoutBias = MakeRowMajorLayout<half>(1, 256);

// L1 Layout
auto l1LayoutA = MakeNZLayout<half>(128, 64);
auto l1LayoutB = MakeNZLayout<half>(64, 256);
auto l1LayoutBias = MakeRowMajorLayout<half>(1, 256);

// L0 Layout
auto l0LayoutA = MakeNZLayout<half>(128, 64);
auto l0LayoutB = MakeNZLayout<half>(64, 256);

// L0C Layout
auto l0cLayout = MakeNZLayout<float>(128, 256);
```

### 示例 2：带步长的 Layout

```cpp
// 从大矩阵中提取子矩阵
constexpr size_t M_GLOBAL = 1024;
constexpr size_t K_GLOBAL = 512;
constexpr size_t M_OFFSET = 128;
constexpr size_t K_OFFSET = 64;
constexpr size_t M_TILE = 128;
constexpr size_t K_TILE = 64;

// 全局 Layout
auto gmLayout = MakeRowMajorLayout<half>(M_GLOBAL, K_GLOBAL);

// 子矩阵 Layout（带偏移）
auto shape = MakeShape(MakeShape(1, M_TILE), MakeShape(1, K_TILE));
auto stride = MakeStride(
    MakeStride(0, K_GLOBAL),  // 行步长 = 全局列数
    MakeStride(0, 1)           // 列步长
);
auto tileLayout = MakeLayout(shape, stride);

// 起始地址偏移
size_t offset = M_OFFSET * K_GLOBAL + K_OFFSET;
```

## 性能优化

### 1. 优先使用快速构造接口

```cpp
// ✅ 推荐：使用快速接口
auto layout = MakeNZLayout<half>(128, 64);

// ❌ 不推荐：手动构造（易出错）
auto shape = MakeShape(...);
auto stride = MakeStride(...);
auto layout = MakeLayout(shape, stride);
```

### 2. 确保尺寸对齐

```cpp
// ✅ 推荐：对齐到 16 的倍数
auto layout = MakeNZLayout<half>(128, 64);  // 128/16=8, 64/16=4

// ❌ 不推荐：未对齐
auto layout = MakeNZLayout<half>(120, 60);  // 需要padding
```

### 3. 使用连续 Layout

```cpp
// ✅ 推荐：连续存储
auto layout = MakeRowMajorLayout<half>(128, 64);

// ❌ 不推荐：非连续存储（性能差）
auto shape = MakeShape(128, 64);
auto stride = MakeStride(10000, 1);  // 步长过大
auto layout = MakeLayout(shape, stride);
```

## 常见错误

### 错误 1：维度不匹配

```cpp
// ❌ 错误
auto shape = MakeShape(128, 64);   // 2D
auto stride = MakeStride(1);       // 1D
auto layout = MakeLayout(shape, stride);  // 编译错误

// ✅ 正确
auto shape = MakeShape(128, 64);
auto stride = MakeStride(64, 1);   // 2D
auto layout = MakeLayout(shape, stride);
```

### 错误 2：未对齐的分形 Layout

```cpp
// ❌ 错误：尺寸不是 16 的倍数
auto layout = MakeNZLayout<half>(120, 60);  // 运行时错误

// ✅ 正确
auto layout = MakeNZLayout<half>(128, 64);
```

### 错误 3：数据类型不匹配

```cpp
// ❌ 错误：Layout 数据类型与 Tensor 数据类型不一致
auto layout = MakeNZLayout<half>(128, 64);
auto trait = MakeTensorTrait<float, TPosition::A1>(layout);  // half vs float

// ✅ 正确
auto layout = MakeNZLayout<half>(128, 64);
auto trait = MakeTensorTrait<half, TPosition::A1>(layout);
```

## 总结

### 核心接口
1. **手动构造**：`MakeLayout(shape, stride)`
2. **快速构造**：
   - `MakeRowMajorLayout`：行优先
   - `MakeColumnMajorLayout`：列优先
   - `MakeNZLayout`：N字型分形
   - `MakeZNLayout`：Z字型分形

3. **查询接口**：
   - `GetShape` / `GetStride`
   - `Size` / `Rank`

### 选择原则
- GM：RowMajor
- L1/L0：NZ/ZN 分形
- 优先使用快速构造接口
- 确保尺寸对齐

---

**相关文档**：
- [Layout与层次化表述法](../01_fundamentals/layout_and_hierarchical_notation.md)
- [Tensor 构造接口](tensor_construction.md)
- [返回目录](../README.md)
