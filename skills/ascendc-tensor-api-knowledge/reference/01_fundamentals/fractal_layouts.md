# 分形布局详解（Fractal Layouts）

## 总体作用

分形布局（Fractal Layout）是 NPU Cube 核专用数据格式，将大矩阵划分为固定大小的分形块（Fractal Block），按特定规则在内存中排布，以优化矩阵计算的数据访问模式。

**为什么需要分形布局？**
- Cube 核硬件要求输入数据必须是 16×16 分块
- 分形布局提高数据局部性和访问效率
- 减少内存带宽消耗
- 支持高效的矩阵乘加计算

## 三种分形布局

### 1. NZ Layout（N 字型分形）

#### 基本定义
```
内层矩阵（Inner Matrix）：
  - Shape: (16, 16/sizeof(T))
  - 固定大小：16×16（half）或 16×8（float）
  - 按行优先连续存储

外层矩阵（Outer Matrix）：
  - Shape: (row/16, column/16)
  - 按 N 字型存储（外层行优先）
  - 外层行步长 = 内层行数，外层列步长 = 总元素数/16
```

#### 内存排布图解

**128×64 矩阵（half 类型）**：
```
逻辑视图（分块）：
┌─────┬─────┬─────┬─────┐
│ B00 │ B01 │ B02 │ B03 │  外层第 0 行
├─────┼─────┼─────┼─────┤
│ B10 │ B11 │ B12 │ B13 │  外层第 1 行
├─────┼─────┼─────┼─────┤
│ ... │ ... │ ... │ ... │
├─────┼─────┼─────┼─────┤
│ B70 │ B71 │ B72 │ B73 │  外层第 7 行
└─────┴─────┴─────┴─────┘
每个 Bxy 是 16×16 的内层分块

内存排布（N 字型）：
地址 0-255:    B00 (16×16=256 元素)
地址 256-511:  B01
地址 512-767:  B02
地址 768-1023: B03
地址 1024:     B10（外层行优先）
...
```

#### Layout 表达式
```cpp
auto layout = MakeNZLayout<half>(128, 64);

// 展开后：
Shape:  ((16, 8), (16, 4))  // ((内层行, 外层行), (内层列, 外层列))
Stride: ((16, 128), (1, 2048))
        // ((内层行步长, 外层行步长), (内层列步长, 外层列步长))

// 索引计算：
元素 (i1, i0, j1, j0) 的地址 = 
    i1 * 128 + i0 * 16 + j1 * 2048 + j0 * 1
```

#### 适用场景
- ✅ **Cube 核矩阵乘法的左矩阵（A）**
- ✅ 标准 matmul：C = A × B + Bias
- ✅ 不需要转置的输入矩阵
- ✅ L1 Buffer 和 L0A Buffer

### 2. ZN Layout（Z 字型分形）

#### 基本定义
```
内层矩阵（Inner Matrix）：
  - Shape: (16/sizeof(T), 16)
  - 固定大小：16×16
  - 按列优先存储

外层矩阵（Outer Matrix）：
  - Shape: (row/16, column/16)
  - 按 Z 字型存储（外层列优先）
  - 外层列步长 = 内层列数，外层行步长 = 总元素数/16
```

#### 内存排布图解

**64×128 矩阵（half 类型）**：
```
逻辑视图（分块）：
┌─────┬─────┬─────┬─────┐
│ B00 │ B01 │ B02 │ B03 │
├─────┼─────┼─────┼─────┤
│ B10 │ B11 │ B12 │ B13 │
├─────┼─────┼─────┼─────┤
│ B20 │ B21 │ B22 │ B23 │
├─────┼─────┼─────┼─────┤
│ B30 │ B31 │ B32 │ B33 │
└─────┴─────┴─────┴─────┘
每个 Bxy 是 16×16 的内层分块

内存排布（Z 字型）：
地址 0-255:    B00
地址 256-511:  B10（外层列优先！）
地址 512-767:  B20
地址 768-1023: B30
地址 1024:     B01
...
```

#### Layout 表达式
```cpp
auto layout = MakeZNLayout<half>(64, 128);

// 展开后：
Shape:  ((16, 4), (16, 8))  // ((内层行, 外层行), (内层列, 外层列))
Stride: ((1, 1024), (16, 64))
        // ((内层行步长, 外层行步长), (内层列步长, 外层列步长))

// 索引计算：
元素 (i1, i0, j1, j0) 的地址 = 
    i1 * 1024 + i0 * 1 + j1 * 64 + j0 * 16
```

#### 适用场景
- ✅ **Cube 核矩阵乘法的右矩阵（B）**
- ✅ 需要转置的输入矩阵
- ✅ 特定的矩阵乘法优化场景
- ✅ L1 Buffer 和 L0B Buffer

### 3. ZZ Layout

#### 基本定义
```
内层矩阵（Inner Matrix）：
  - Shape: (16/sizeof(T), 16)
  - 按列优先存储

外层矩阵（Outer Matrix）：
  - Shape: (row/16, column/16)
  - 按 Z 字型存储（外层列优先）
  - 与 ZN 类似，但内层也是 Z 字型
```

#### 适用场景
- ✅ 特定的矩阵转置场景
- ✅ 特殊的 Cube 核计算模式
- ❌ 较少使用

## 分形尺寸计算

### half 类型（2 字节）

```cpp
内层分块：16 × 16 元素
内层字节数：16 × 16 × 2 = 512 字节
C0 维度（列/16）：16 / sizeof(half) = 8

// 128×64 矩阵
外层分块数：(128/16) × (64/16) = 8 × 4 = 32 个分块
总字节数：32 × 512 = 16384 字节
```

### float 类型（4 字节）

```cpp
内层分块：16 × 8 元素  // 注意：列方向只有 8
内层字节数：16 × 8 × 4 = 512 字节
C0 维度（列/16）：16 / sizeof(float) = 4

// 128×64 矩阵
外层分块数：(128/16) × (64/8) = 8 × 8 = 64 个分块
总字节数：64 × 512 = 32768 字节
```

### int8_t 类型（1 字节）

```cpp
内层分块：16 × 32 元素  // 列方向有 32
内层字节数：16 × 32 × 1 = 512 字节
C0 维度（列/16）：16 / sizeof(int8_t) = 16

// 128×64 矩阵
外层分块数：(128/16) × (64/32) = 8 × 2 = 16 个分块
总字节数：16 × 512 = 8192 字节
```

## 快速构造接口

### MakeNZLayout

```cpp
template <typename T>
__aicore__ inline constexpr auto MakeNZLayout(size_t row, size_t column);
```

**作用**：快速构造连续的 NZ Layout

**示例**：
```cpp
// 128×64 矩阵（half）
auto layout = MakeNZLayout<half>(128, 64);

// 等价于：
auto shape = MakeShape(
    MakeShape(Int<16>{}, Int<8>{}),   // ((16, 8), ...)
    MakeShape(Int<16>{}, Int<4>{})    // ..., (16, 4))
);
auto stride = MakeStride(
    MakeStride(Int<16>{}, Int<128>{}), // ((16, 128), ...)
    MakeStride(Int<1>{}, Int<2048>{})  // ..., (1, 2048))
);
auto layout = MakeLayout(shape, stride);
```

### MakeZNLayout

```cpp
template <typename T>
__aicore__ inline constexpr auto MakeZNLayout(size_t row, size_t column);
```

**作用**：快速构造连续的 ZN Layout

**示例**：
```cpp
// 64×128 矩阵（half）
auto layout = MakeZNLayout<half>(64, 128);

// 等价于：
auto shape = MakeShape(
    MakeShape(Int<16>{}, Int<4>{}),   // ((16, 4), ...)
    MakeShape(Int<16>{}, Int<8>{})    // ..., (16, 8))
);
auto stride = MakeStride(
    MakeStride(Int<1>{}, Int<1024>{}), // ((1, 1024), ...)
    MakeStride(Int<16>{}, Int<64>{})   // ..., (16, 64))
);
auto layout = MakeLayout(shape, stride);
```

## 非连续分形布局

### 示例：带 Padding 的 NZ Layout

```cpp
// 矩阵尺寸：120×60（不能被 16 整除）
// 需要 Padding 到 128×64

constexpr size_t M = 120;
constexpr size_t K = 60;
constexpr size_t M_PAD = ((M + 15) / 16) * 16;  // 128
constexpr size_t K_PAD = ((K + 15) / 16) * 16;  // 64

// 自动 Padding
auto layout = MakeNZLayout<half>(M_PAD, K_PAD);

// 或者手动构造（支持非连续）
auto shape = MakeShape(
    MakeShape(Int<16>{}, Int<M_PAD / 16>{}),
    MakeShape(Int<16>{}, Int<K_PAD / 16>{})
);
auto stride = MakeStride(
    MakeStride(Int<16>{}, Int<M_PAD>{}),
    MakeStride(Int<1>{}, Int<M_PAD * K_PAD>{})
);
```

### 示例：带步长的 NZ Layout

```cpp
// 矩阵在 GM 上有步长（非连续存储）
constexpr size_t M = 128;
constexpr size_t K = 64;
constexpr size_t GM_STRIDE_M = 256;  // GM 上相邻行间隔 256

auto shape = MakeShape(
    MakeShape(Int<16>{}, Int<M / 16>{}),
    MakeShape(Int<16>{}, Int<K / 16>{})
);
auto stride = MakeStride(
    MakeStride(Int<16>{}, Int<GM_STRIDE_M>{}),  // 外层行步长
    MakeStride(Int<1>{}, Int<GM_STRIDE_M * K>{}) // 外层列步长
);
auto layout = MakeLayout(shape, stride);
```

## Layout 选择指南

### 按 Buffer 位置选择

| Buffer 位置 | 推荐 Layout | 原因 |
|-----------|----------|------|
| GM（输入） | RowMajor/ColumnMajor | ND 格式，易于读写 |
| L1（左矩阵） | NZ | Cube 核要求，高效访问 |
| L1（右矩阵） | NZ 或 ZN | 取决于是否转置 |
| L0A | NZ | Cube 核硬件要求 |
| L0B | NZ 或 ZN | 与 L1 保持一致 |
| L0C | NZ | 累加输出格式 |

### 按算子类型选择

| 算子 | A 矩阵 Layout | B 矩阵 Layout | 说明 |
|-----|-------------|-------------|------|
| matmul | NZ | NZ | 标准 C=A×B |
| matmul (B转置) | NZ | ZN | C=A×B^T |
| conv2d | NZ | NZ | im2col 后等价于 matmul |

### 按性能需求选择

| 需求 | 推荐选择 | 说明 |
|-----|---------|------|
| 最高性能 | NZ（连续） | 连续存储，最小化访存延迟 |
| 内存受限 | NZ（带 padding） | 节省内存，牺牲少量性能 |
| 转置计算 | ZN | 避免显式转置，直接使用 ZN |

## 格式转换路径

### GM → L1 格式转换

```
RowMajor (GM)  →  NZ (L1)
Shape: ((1, 128), (1, 64))  →  ((16, 8), (16, 4))
Stride: ((0, 64), (0, 1))   →  ((16, 128), (1, 2048))

DataCopy 自动完成转换：
  - 读取 128×64 个元素
  - 重排为 8×4 个 16×16 分块
  - 写入 L1 Buffer
```

### L1 → L0 格式保持

```
NZ (L1)  →  NZ (L0A)
Layout 保持不变，只是搬运位置

LoadData 只搬运，不转换格式
```

### L0C → GM 格式转换

```
NZ (L0C)  →  RowMajor (GM)
Shape: ((16, 8), (16, 4))  →  ((1, 128), (1, 64))
Stride: ((16, 128), (1, 2048))  →  ((0, 64), (0, 1))

FixPipe 自动完成转换：
  - 读取 8×4 个 16×16 分块
  - 重排为 128×64 个元素
  - 写回 GM
```

## 性能优化建议

### 1. 矩阵尺寸对齐

```cpp
// ❌ 不推荐：未对齐，需要 padding
size_t M = 120;  // 120 / 16 = 7.5
size_t K = 60;   // 60 / 16 = 3.75

// ✅ 推荐：对齐到 16 的倍数
size_t M = 128;  // 128 / 16 = 8
size_t K = 64;   // 64 / 16 = 4
```

### 2. 连续存储

```cpp
// ✅ 连续 NZ Layout
auto layout = MakeNZLayout<half>(128, 64);
// 外层 Stride = (128, 2048) = (128, 128*16)

// ❌ 非连续 NZ Layout（性能差）
auto stride = MakeStride(
    MakeStride(Int<16>{}, Int<256>{}),  // 外层行步长 > 128
    MakeStride(Int<1>{}, Int<4096>{})
);
```

### 3. 避免 Padding

```cpp
// Padding 会浪费计算和存储
// 120×60 实际计算，但占用 128×64 空间
// 浪费率：(128×64 - 120×60) / (128×64) = 11.7%

// ✅ 设计算子时考虑对齐
constexpr size_t TILE_M = 128;  // 设计为 16 的倍数
constexpr size_t TILE_K = 64;
constexpr size_t TILE_N = 256;
```

### 4. L1 Buffer 规划

```cpp
// L1 Buffer 总容量：512KB
// 分配给左/右矩阵和 bias

constexpr size_t M = 128;
constexpr size_t K = 64;
constexpr size_t N = 256;

// 左矩阵（NZ）：128×64×2 = 16KB
// 右矩阵（NZ）：64×256×2 = 32KB
// Bias（RowMajor）：1×256×2 = 512B
// 总计：48.5KB << 512KB ✅ 空间充足
```

## 常见错误

### 错误 1：矩阵尺寸未对齐

```cpp
// ❌ 错误：尺寸不是 16 的倍数
auto layout = MakeNZLayout<half>(120, 60);  // 运行时错误或结果错误

// ✅ 正确：对齐到 16 的倍数
auto layout = MakeNZLayout<half>(128, 64);
```

### 错误 2：Layout 类型不匹配

```cpp
// ❌ 错误：L0A 必须是 NZ，不能是 RowMajor
auto layoutL0A = MakeRowMajorLayout<half>(128, 64);
LocalTensor<decltype(MakeTensorTrait<half, TPosition::A2>(layoutL0A))> l0aTensor;

// ✅ 正确：L0A 使用 NZ
auto layoutL0A = MakeNZLayout<half>(128, 64);
```

### 错误 3：内层 Stride 设置错误

```cpp
// ❌ 错误：内层 Stride 不是固定值
auto stride = MakeStride(
    MakeStride(Int<32>{}, Int<128>{}),  // 内层行步长错误！应该是 16
    MakeStride(Int<2>{}, Int<2048>{})   // 内层列步长错误！应该是 1
);

// ✅ 正确：内层 Stride 固定
auto stride = MakeStride(
    MakeStride(Int<16>{}, Int<128>{}),  // 内层行步长 16
    MakeStride(Int<1>{}, Int<2048>{})   // 内层列步长 1
);
```

## 总结

### 核心要点

1. **三种分形布局**
   - NZ：N 字型，适合左矩阵
   - ZN：Z 字型，适合右矩阵（转置）
   - ZZ：较少使用

2. **分形尺寸**
   - half：16×16 分块
   - float：16×8 分块
   - int8_t：16×32 分块

3. **自动转换**
   - DataCopy：RowMajor → NZ
   - LoadData：保持 NZ
   - FixPipe：NZ → RowMajor

4. **性能优化**
   - 矩阵尺寸对齐到 16 的倍数
   - 使用连续 Layout
   - 避免 Padding
   - 合理规划 L1 Buffer

### 下一步

- [NPU 存储层次](memory_hierarchy.md) - 了解各级 Buffer 的特性和约束
- [DataCopy 详解](../04_data_movement_gm2l1/data_copy_gm2l1.md) - 如何在搬运时自动转换格式
- [完整示例](../10_examples/basic_matmul.md) - 实际使用分形布局的代码

---

**上一页**：[Layout 与层次化表述法](layout_and_hierarchical_notation.md)  
**下一页**：[NPU 存储层次](memory_hierarchy.md)  
**返回目录**：[文档导航](../README.md)
