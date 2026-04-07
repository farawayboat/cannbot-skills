# 阶段 4：L1 到 L0 Buffer 数据搬运

## 总体作用

L1 到 L0 搬运是将数据从 L1 Buffer（512KB 共享缓存）搬运到 Cube 核专用的 L0A/L0B Buffer（各 64KB），为矩阵乘加计算准备输入数据。

**核心任务**：
- 从 L1 Buffer 读取左矩阵（A）和右矩阵（B）
- 通过 LoadData 搬运到 L0A/L0B Buffer
- 可选：从 L1 搬运 Bias 到 BiasTable

## 数据流动路径

```
L1 Buffer (A1/B1/C1)
    ↓ LoadData
L0A/L0B Buffer (A2/B2)
    ↓ Mmad (计算阶段)
L0C Buffer (CO1)
```

## 关键概念

### 1. L0A/L0B Buffer 的作用

- **L0A Buffer**：
  - 容量：64KB
  - 用途：Cube 核左矩阵输入
  - 位置：`TPosition::A2`
  - Layout：必须 NZ 分形

- **L0B Buffer**：
  - 容量：64KB
  - 用途：Cube 核右矩阵输入
  - 位置：`TPosition::B2`
  - Layout：NZ 或 ZN 分形

### 2. BiasTable Buffer

- **容量**：1KB
- **用途**：matmul 的 Bias 输入
- **位置**：`TPosition::C2`
- **Layout**：RowMajor 连续向量
- **长度限制**：half ≤ 512, float ≤ 256

## 可用接口

### 1. LoadData（L1 → L0 搬运）

**作用**：将数据从 L1 Buffer 搬运到 L0A/L0B Buffer

**使用场景**：
- A1 → A2（左矩阵）
- B1 → B2（右矩阵）
- 支持 NZ → NZ 格式保持
- 支持坐标偏移

**详细文档**：[LoadData 接口详解](load_data.md)

### 2. DataCopy（L1 → BiasTable）

**作用**：将 Bias 数据从 L1 搬运到 BiasTable

**使用场景**：
- C1 → C2（Bias）
- RowMajor → RowMajor

**详细文档**：[BiasTable Buffer](bias_table.md)

## 开发流程

### 标准流程

```cpp
// Step 1: 构造 L1 Tensor
auto l1LayoutA = MakeNZLayout<half>(128, 64);
auto l1TraitA = MakeTensorTrait<half, TPosition::A1>(l1LayoutA);
LocalTensor<decltype(l1TraitA)> a1Local;
// ... 假设 a1Local 已有数据

// Step 2: 构造 L0 Tensor
auto l0LayoutA = MakeNZLayout<half>(128, 64);
auto l0TraitA = MakeTensorTrait<half, TPosition::A2>(l0LayoutA);
LocalTensor<decltype(l0TraitA)> a2Local;

// Step 3: LoadData 搬运
LoadData(a2Local, a1Local);
// 数据从 L1 搬运到 L0A
```

### 带 Bias 的流程

```cpp
// A1 → A2
LoadData(a2Local, a1Local);

// B1 → B2
LoadData(b2Local, b1Local);

// C1 (Bias) → BiasTable (C2)
auto l1LayoutBias = MakeRowMajorLayout<half>(1, 256);
auto l1TraitBias = MakeTensorTrait<half, TPosition::C1>(l1LayoutBias);
LocalTensor<decltype(l1TraitBias)> biasL1;

auto biasTableLayout = MakeRowMajorLayout<half>(1, 256);
auto biasTableTrait = MakeTensorTrait<half, TPosition::C2>(biasTableLayout);
LocalTensor<decltype(biasTableTrait)> biasTable;

DataCopy(biasTable, biasL1);

// 准备完毕，可以执行 Mmad
```

## 性能优化建议

### 1. 利用双缓冲

```cpp
// L0A 双缓冲：2 个 buffer
LocalTensor<decltype(l0TraitA)> a2BufferA, a2BufferB;

// Pipeline：
// Iter 1: LoadData a2BufferA
// Iter 2: Mmad(a2BufferA), LoadData a2BufferB
// Iter 3: Mmad(a2BufferB), LoadData a2BufferA
```

### 2. 最大化 L0 Buffer 利用

```cpp
// ✅ 推荐：充分利用 64KB
// 128×256×2 = 64KB (half)
auto l0Layout = MakeNZLayout<half>(128, 256);

// ❌ 不推荐：浪费 L0 空间
// 64×64×2 = 8KB (太小，未充分利用)
auto l0Layout = MakeNZLayout<half>(64, 64);
```

### 3. Bias 长度对齐

```cpp
// ✅ 推荐：Bias 长度 ≤ 512 (half)
auto biasLayout = MakeRowMajorLayout<half>(1, 256);  // ✅

// ❌ 不推荐：Bias 过长
auto biasLayout = MakeRowMajorLayout<half>(1, 1024);  // ❌ 超过 BiasTable 容量
```

## 常见错误

### 错误 1：L0 Layout 不是分形格式

```cpp
// ❌ 错误：L0A 使用 RowMajor
auto l0Layout = MakeRowMajorLayout<half>(128, 64);
auto l0Trait = MakeTensorTrait<half, TPosition::A2>(l0Layout);  // 编译错误！

// ✅ 正确：L0A 使用 NZ
auto l0Layout = MakeNZLayout<half>(128, 64);
auto l0Trait = MakeTensorTrait<half, TPosition::A2>(l0Layout);
```

### 错误 2：Bias 过长

```cpp
// ❌ 错误：Bias 超过 BiasTable 容量
auto biasLayout = MakeRowMajorLayout<half>(1, 1024);  // 1024 > 512

// ✅ 正确：分批处理 Bias
// Batch 1: Bias[0:512]
// Batch 2: Bias[512:1024]
```

## 完整示例

参见：
- [LoadData 接口详解](load_data.md) - L1→L0 搬运详细示例
- [完整 matmul 示例](../10_examples/basic_matmul.md) - 完整流程

## 下一阶段

数据已搬运到 L0A/L0B Buffer，下一阶段将通过 [Mmad](../06_cube_compute/mmad_interface.md) 接口执行矩阵乘加计算，结果写入 L0C Buffer。

---

**相关文档**：
- [上一阶段：GM→L1 搬运](../04_data_movement_gm2l1/gm2l1_overview.md)
- [下一阶段：Cube 计算](../06_cube_compute/mmad_overview.md)
- [返回目录](../README.md)
