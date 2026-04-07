# BiasTable Buffer 详解

## 总体作用

BiasTable Buffer 是 Cube 核专用的 Bias 输入缓冲区，容量为 1KB，用于存储矩阵乘法的偏置向量，配合 Mmad 实现矩阵乘加操作。

## Buffer 特性

| 属性 | 值 |
|-----|---|
| **容量** | 1KB = 1024 字节 |
| **位置** | `TPosition::C2` |
| **延迟** | ~1 cycle |
| **对齐** | 64 字节 |
| **用途** | Cube 核 Bias 输入 |
| **Layout** | RowMajor（连续向量） |
| **访问** | Cube 核硬件自动管理 |

## 容量限制

### half 类型（2 字节）

```cpp
// BiasTable 容量：1KB = 1024 字节
// 最大元素数：1024 / 2 = 512 元素

// ✅ 合理长度
auto biasLayout = MakeRowMajorLayout<half>(1, 256);  // 256 ≤ 512 ✅

// ❌ 超出容量
auto biasLayout = MakeRowMajorLayout<half>(1, 1024);  // 1024 > 512 ❌
```

### float 类型（4 字节）

```cpp
// 最大元素数：1024 / 4 = 256 元素

// ✅ 合理长度
auto biasLayout = MakeRowMajorLayout<float>(1, 128);  // 128 ≤ 256 ✅

// ❌ 超出容量
auto biasLayout = MakeRowMajorLayout<float>(1, 512);  // 512 > 256 ❌
```

## Layout 要求

### 必须使用 RowMajor

```cpp
// ✅ 正确：RowMajor 连续向量
auto biasLayout = MakeRowMajorLayout<half>(1, 256);
auto biasTrait = MakeTensorTrait<half, TPosition::C2>(biasLayout);

// ❌ 错误：使用 NZ Layout
auto biasLayout = MakeNZLayout<half>(1, 256);  // 编译错误！
```

### Shape 格式

```cpp
// ✅ 推荐：Shape (1, N)
auto biasLayout = MakeRowMajorLayout<half>(1, 256);

// ✅ 也可以：Shape (N,)
auto biasLayout = MakeRowMajorLayout<half>(256);

// ❌ 错误：多维 Shape
auto biasLayout = MakeRowMajorLayout<half>(16, 16);  // 不支持！
```

## 使用示例

### 示例 1：标准 Bias 设置

```cpp
using namespace AscendC;

// Bias 向量：1×256
constexpr size_t N = 256;

// L1 Bias Tensor
auto l1BiasLayout = MakeRowMajorLayout<half>(1, N);
auto l1BiasTrait = MakeTensorTrait<half, TPosition::C1>(l1BiasLayout);
LocalTensor<decltype(l1BiasTrait)> biasL1;
// ... 假设 biasL1 已有数据

// BiasTable Tensor
auto biasTableLayout = MakeRowMajorLayout<half>(1, N);
auto biasTableTrait = MakeTensorTrait<half, TPosition::C2>(biasTableLayout);
LocalTensor<decltype(biasTableTrait)> biasTable;

// DataCopy: C1 → BiasTable (C2)
DataCopy(biasTable, biasL1);

// 准备完毕，可以执行 Mmad with Bias
```

### 示例 2：matmul with Bias

```cpp
// C = A × B + Bias
// A: 128×64, B: 64×256, C: 128×256
// Bias: 1×256

// Step 1: LoadData A1 → A2
LoadData(a2Local, a1Local);

// Step 2: LoadData B1 → B2
LoadData(b2Local, b1Local);

// Step 3: DataCopy Bias C1 → BiasTable
DataCopy(biasTable, biasL1);

// Step 4: Mmad with Bias
Mmad(cL0C, a2Local, b2Local, biasTable);
// C = A × B + Bias
```

### 示例 3：长 Bias 分批处理

```cpp
// Bias 长度：1024（超过 BiasTable 容量 512）
// 解决方案：分批处理

constexpr size_t N_GLOBAL = 1024;
constexpr size_t N_BATCH = 512;

// 分 2 批处理
for (size_t batch = 0; batch < 2; batch++) {
    // BiasTile
    auto biasTileLayout = MakeRowMajorLayout<half>(1, N_BATCH);
    auto biasTileTrait = MakeTensorTrait<half, TPosition::C1>(biasTileLayout);
    LocalTensor<decltype(biasTileTrait)> biasTile;
    
    // BiasTable
    auto biasTableLayout = MakeRowMajorLayout<half>(1, N_BATCH);
    auto biasTableTrait = MakeTensorTrait<half, TPosition::C2>(biasTableLayout);
    LocalTensor<decltype(biasTableTrait)> biasTable;
    
    // DataCopy
    DataCopy(biasTable, biasTile);
    
    // Mmad 当前批次
    // ... 处理 128×512 的输出
}
```

## 性能优化

### 1. Bias 长度适配

```cpp
// ✅ 推荐：Bias 长度 ≤ 512 (half)
auto biasLayout = MakeRowMajorLayout<half>(1, 256);  // ✅

// ❌ 不推荐：Bias 过长
auto biasLayout = MakeRowMajorLayout<half>(1, 1024);  // ❌ 需要分批
```

### 2. Bias 复用

```cpp
// ✅ 推荐：Bias 复用（广播）
// Bias 长度 N，对所有 M 行都使用同一个 Bias

for (size_t i = 0; i < M_TILES; i++) {
    // 同一个 Bias 用于所有行
    Mmad(cL0C, a2Local, b2Local, biasTable);
}
```

## 常见错误

### 错误 1：Bias 超出容量

```cpp
// ❌ 错误：Bias 过长
auto biasLayout = MakeRowMajorLayout<half>(1, 1024);  // 1024 > 512

// ✅ 正确：分批处理
// Batch 1: Bias[0:512]
// Batch 2: Bias[512:1024]
```

### 错误 2：Layout 错误

```cpp
// ❌ 错误：BiasTable 使用 NZ Layout
auto biasLayout = MakeNZLayout<half>(1, 256);

// ✅ 正确：使用 RowMajor
auto biasLayout = MakeRowMajorLayout<half>(1, 256);
```

### 错误 3：Buffer 位置错误

```cpp
// ❌ 错误：Bias 使用错误的位置
auto biasTrait = MakeTensorTrait<half, TPosition::A1>(biasLayout);  // 应该是 C2

// ✅ 正确：BiasTable 位置
auto biasTrait = MakeTensorTrait<half, TPosition::C2>(biasLayout);
```

## 总结

**BiasTable Buffer** 关键要点：
- **容量**：1KB
- **长度限制**：half ≤ 512, float ≤ 256
- **Layout**：RowMajor 连续向量
- **位置**：`TPosition::C2`
- **用途**：Mmad 的 Bias 输入

---

**相关文档**：
- [Mmad 接口详解](../06_cube_compute/mmad_interface.md)
- [L1→L0 搬运总览](l12l0_overview.md)
- [返回目录](../README.md)
