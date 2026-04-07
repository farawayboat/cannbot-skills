# Hello Tensor API - 5分钟快速上手

## 总体作用

本文档通过一个完整的矩阵乘法（matmul）示例，带你快速了解 Tensor API 的核心使用流程，涵盖从 GM 读取数据到最终写回结果的完整数据通路。

**示例算子**：C = A × B + Bias
- A：M×K 矩阵（左矩阵）
- B：K×N 矩阵（右矩阵）
- C：M×N 矩阵（输出矩阵）
- Bias：1×N 向量（偏置）

## 完整代码示例

```cpp
#include "tensor_api/tensor_api_impl.h"

using namespace AscendC;

// 矩阵尺寸
constexpr size_t M = 128;
constexpr size_t K = 64;
constexpr size_t N = 256;

extern "C" __global__ __aicore__ void matmul_kernel(
    GM_ADDR a_gm, GM_ADDR b_gm, GM_ADDR bias_gm, GM_ADDR c_gm)
{
    // ============================================
    // 阶段 1：定义 Layout 和 Tensor
    // ============================================
    
    // 1.1 GM 上的 Layout（输入数据为 RowMajor）
    auto gmLayoutA = MakeRowMajorLayout<half>(M, K);
    auto gmLayoutB = MakeRowMajorLayout<half>(K, N);
    auto gmLayoutBias = MakeRowMajorLayout<half>(1, N);
    auto gmLayoutC = MakeRowMajorLayout<float>(M, N);
    
    // 1.2 L1 上的 Layout（转换为 NZ 分形格式）
    auto l1LayoutA = MakeNZLayout<half>(M, K);
    auto l1LayoutB = MakeNZLayout<half>(K, N);
    auto l1LayoutBias = MakeRowMajorLayout<half>(1, N);
    
    // 1.3 L0 上的 Layout（NZ 分形）
    auto l0LayoutA = MakeNZLayout<half>(M, K);
    auto l0LayoutB = MakeNZLayout<half>(K, N);
    
    // 1.4 L0C 上的 Layout（NZ 分形输出）
    auto l0cLayout = MakeNZLayout<float>(M, N);
    
    // 1.5 构造 TensorTrait
    auto gmTraitA = MakeTensorTrait<half, TPosition::GM>(gmLayoutA);
    auto gmTraitB = MakeTensorTrait<half, TPosition::GM>(gmLayoutB);
    auto gmTraitBias = MakeTensorTrait<half, TPosition::GM>(gmLayoutBias);
    auto gmTraitC = MakeTensorTrait<float, TPosition::GM>(gmLayoutC);
    
    auto l1TraitA = MakeTensorTrait<half, TPosition::A1>(l1LayoutA);
    auto l1TraitB = MakeTensorTrait<half, TPosition::B1>(l1LayoutB);
    auto l1TraitBias = MakeTensorTrait<half, TPosition::C1>(l1LayoutBias);
    
    auto l0TraitA = MakeTensorTrait<half, TPosition::A2>(l0LayoutA);
    auto l0TraitB = MakeTensorTrait<half, TPosition::B2>(l0LayoutB);
    
    auto l0cTrait = MakeTensorTrait<float, TPosition::CO1>(l0cLayout);
    
    // 1.6 构造 Tensor
    GlobalTensor<decltype(gmTraitA)> aGlobal, bGlobal, biasGlobal;
    aGlobal.SetGlobalBuffer((__gm__ half*)a_gm);
    bGlobal.SetGlobalBuffer((__gm__ half*)b_gm);
    biasGlobal.SetGlobalBuffer((__gm__ half*)bias_gm);
    
    GlobalTensor<decltype(gmTraitC)> cGlobal;
    cGlobal.SetGlobalBuffer((__gm__ float*)c_gm);
    
    LocalTensor<decltype(l1TraitA)> a1Local, b1Local, biasL1;
    LocalTensor<decltype(l0TraitA)> a2Local, b2Local;
    LocalTensor<decltype(l0cTrait)> cL0C;
    
    // ============================================
    // 阶段 2：GM → L1 搬运（带格式转换）
    // ============================================
    
    // 2.1 搬运左矩阵 A：GM → A1 (RowMajor → NZ)
    DataCopy(a1Local, aGlobal);
    
    // 2.2 搬运右矩阵 B：GM → B1 (RowMajor → NZ)
    DataCopy(b1Local, bGlobal);
    
    // 2.3 搬运 Bias：GM → C1 (RowMajor → RowMajor)
    DataCopy(biasL1, biasGlobal);
    
    // ============================================
    // 阶段 3：L1 → L0 搬运
    // ============================================
    
    // 3.1 搬运左矩阵 A：L1 → L0A
    LoadData(a2Local, a1Local);
    
    // 3.2 搬运右矩阵 B：L1 → L0B
    LoadData(b2Local, b1Local);
    
    // ============================================
    // 阶段 4：Cube 计算
    // ============================================
    
    // 4.1 设置 Bias（从 L1 搬运到 BiasTable）
    LocalTensor<decltype(l1TraitBias)> biasTable;
    // biasTable 需要设置到 TPosition::C2 (BiasTable)
    DataCopy(biasTable, biasL1);
    
    // 4.2 执行矩阵乘加：C = A × B + Bias
    Mmad(cL0C, a2Local, b2Local, biasTable);
    
    // ============================================
    // 阶段 5：L0C → GM 写回
    // ============================================
    
    // 5.1 写回结果：L0C → GM (NZ → RowMajor)
    FixPipe(cGlobal, cL0C);
}
```

## 代码详解

### 阶段 1：定义 Layout 和 Tensor

#### 1.1 Layout 定义
```cpp
// GM 上的 Layout：RowMajor（行优先）
auto gmLayoutA = MakeRowMajorLayout<half>(M, K);
// 等价于：
// Shape: ((1, 128), (1, 64))
// Stride: ((0, 64), (0, 1))

// L1/L0 上的 Layout：NZ 分形格式
auto l1LayoutA = MakeNZLayout<half>(M, K);
// 等价于：
// Shape: ((16, 8), (16, 4))
// Stride: ((16, 128), (1, 2048))
// 内层矩阵：16 × 16，外层矩阵：8 × 4
```

**为什么需要不同的 Layout？**
- **GM**：数据通常是 ND 格式（RowMajor）
- **L1/L0**：Cube 核计算需要分形格式（NZ/ZN）
- Tensor API 会自动处理格式转换

#### 1.2 TensorTrait 构造
```cpp
auto gmTraitA = MakeTensorTrait<half, TPosition::GM>(gmLayoutA);
//                ↑数据类型      ↑Buffer位置    ↑Layout
```

**TensorTrait 包含**：
- 数据类型（half/float/int8_t 等）
- Buffer 位置（GM/A1/B1/A2/B2/CO1 等）
- Layout 信息（Shape/Stride）

#### 1.3 Tensor 构造
```cpp
// GlobalTensor：GM 上的张量
GlobalTensor<decltype(gmTraitA)> aGlobal;
aGlobal.SetGlobalBuffer((__gm__ half*)a_gm);  // 设置 GM 地址

// LocalTensor：Local Buffer 上的张量
LocalTensor<decltype(l1TraitA)> a1Local;  // A1 = L1 Buffer（左矩阵）
```

**Buffer 位置常量**：
- `TPosition::GM`：Global Memory
- `TPosition::A1/B1`：L1 Buffer（Cube 核）
- `TPosition::A2/B2`：L0A/L0B Buffer（Cube 核）
- `TPosition::CO1`：L0C Buffer（输出）
- `TPosition::C2`：BiasTable Buffer

### 阶段 2：GM → L1 搬运

```cpp
DataCopy(a1Local, aGlobal);  // RowMajor → NZ 自动转换
```

**发生了什么？**
1. 从 GM 读取 128×64 的 half 数据（RowMajor）
2. 自动转换为 NZ 分形格式（16×16 分块）
3. 写入 L1 Buffer（A1 位置）
4. 编译器生成最优的搬运指令

**为什么不需要手动设置参数？**
- Tensor API 根据 `gmTraitA` 和 `l1TraitA` 的 Layout 自动推导
- 编译期静态检查类型和 Layout 兼容性
- 代码简洁且类型安全

### 阶段 3：L1 → L0 搬运

```cpp
LoadData(a2Local, a1Local);  // NZ → NZ（保持格式）
```

**发生了什么？**
1. 从 L1 Buffer 读取 NZ 格式数据
2. 写入 L0A Buffer（Cube 核专用）
3. 为矩阵计算做准备

**L1 vs L0**：
- **L1**：较大的缓冲区（512KB），共享存储
- **L0A/L0B**：Cube 核专用 Buffer（64KB），直接参与计算

### 阶段 4：Cube 计算

```cpp
Mmad(cL0C, a2Local, b2Local, biasTable);
```

**发生了什么？**
1. 从 L0A/L0B 读取矩阵 A 和 B
2. 执行矩阵乘法：A × B
3. 从 BiasTable 读取 Bias
4. 执行加法：结果 + Bias
5. 写入 L0C Buffer

**Mmad**：Matrix Multiply and Add
- 一次完成乘法和加法
- 支持累加（多次调用累加结果）
- L0C 用于存储累加结果

### 阶段 5：L0C → GM 写回

```cpp
FixPipe(cGlobal, cL0C);  // NZ → RowMajor 自动转换
```

**发生了什么？**
1. 从 L0C 读取 NZ 格式的输出
2. 自动转换为 RowMajor 格式
3. 写回 GM

**FixPipe**：从 L0C 搬运到 GM 的专用接口
- 支持格式转换（NZ → RowMajor/ND）
- 支持量化（可选）
- 支持反量化（可选）

## 数据流动全景图

```
┌─────────────────────────────────────────────────────────────┐
│ Global Memory (GM)                                          │
│  - aGlobal (half, RowMajor, 128×64)                        │
│  - bGlobal (half, RowMajor, 64×256)                        │
│  - biasGlobal (half, RowMajor, 1×256)                      │
└────────────┬────────────────────────────────────────────────┘
             │ DataCopy (RowMajor → NZ 自动转换)
             ↓
┌─────────────────────────────────────────────────────────────┐
│ L1 Buffer (512KB, Cube 核共享)                              │
│  - a1Local (half, NZ, 128×64, TPosition::A1)              │
│  - b1Local (half, NZ, 64×256, TPosition::B1)              │
│  - biasL1 (half, RowMajor, 1×256, TPosition::C1)          │
└────────────┬────────────────────────────────────────────────┘
             │ LoadData (NZ → NZ)
             ↓
┌─────────────────────────────────────────────────────────────┐
│ L0A/L0B Buffer (64KB, Cube 核专用)                          │
│  - a2Local (half, NZ, 128×64, TPosition::A2)              │
│  - b2Local (half, NZ, 64×256, TPosition::B2)              │
└────────────┬────────────────────────────────────────────────┘
             │ Mmad (矩阵乘加)
             ↓
┌─────────────────────────────────────────────────────────────┐
│ L0C Buffer (输出)                                            │
│  - cL0C (float, NZ, 128×256, TPosition::CO1)              │
│  - biasTable (half, RowMajor, 1×256, TPosition::C2)       │
└────────────┬────────────────────────────────────────────────┘
             │ FixPipe (NZ → RowMajor)
             ↓
┌─────────────────────────────────────────────────────────────┐
│ Global Memory (GM)                                          │
│  - cGlobal (float, RowMajor, 128×256)                      │
└─────────────────────────────────────────────────────────────┘
```

## 关键要点总结

### 1. 核心概念
- **Layout**：描述张量的内存排布（Shape + Stride）
- **TensorTrait**：封装数据类型、Buffer 位置、Layout
- **Tensor**：带类型的张量对象（GlobalTensor/LocalTensor）

### 2. 三大接口
- **DataCopy**：GM ↔ L1 搬运，支持格式转换
- **LoadData**：L1 → L0 搬运
- **Mmad**：矩阵乘加计算
- **FixPipe**：L0C → GM 写回

### 3. 数据通路
```
GM → DataCopy → L1 → LoadData → L0A/L0B → Mmad → L0C → FixPipe → GM
```

### 4. 自动格式转换
- **无需手动设置参数**
- **编译期类型检查**
- **根据 Layout 自动适配**

## 下一步学习

### 按阶段深入学习
1. [Layout 与层次化表述法](../01_fundamentals/layout_and_hierarchical_notation.md) - 理解 Shape/Stride
2. [分形布局详解](../01_fundamentals/fractal_layouts.md) - NZ/ZN Layout 原理
3. [NPU 存储层次](../01_fundamentals/memory_hierarchy.md) - 各级 Buffer 特性

### 按开发流程学习
1. [Tensor 定义阶段](../02_tensor_definition/shape_and_stride.md) - 如何定义 Shape/Stride/Layout
2. [GM→L1 搬运阶段](../04_data_movement_gm2l1/gm2l1_overview.md) - DataCopy 详解
3. [L1→L0 搬运阶段](../05_data_movement_l12l0/l12l0_overview.md) - LoadData 详解
4. [Cube 计算阶段](../06_cube_compute/mmad_overview.md) - Mmad 详解
5. [L0C→GM 写回阶段](../07_data_movement_l0c2gm/l0c2gm_overview.md) - FixPipe 详解

### 完整示例
- [基础矩阵乘法](../10_examples/basic_matmul.md) - 完整代码
- [带 Tiling 的矩阵乘法](../10_examples/matmul_with_tiling.md) - 多核切分
- [高级优化的矩阵乘法](../10_examples/advanced_matmul.md) - 双缓冲+流水线

## 常见问题

### Q1: 为什么需要 NZ/ZN 分形格式？
**A**: Cube 核硬件设计要求输入数据必须是分形格式（16×16 分块），以提高数据访问效率和计算性能。

### Q2: Layout 转换是自动的吗？
**A**: 是的，Tensor API 会根据源和目标的 Layout 自动生成转换指令，开发者无需手动处理。

### Q3: 如何选择 TPosition？
**A**: 
- GM 上的数据：`TPosition::GM`
- L1 上的左矩阵：`TPosition::A1`
- L1 上的右矩阵：`TPosition::B1`
- L0A：`TPosition::A2`
- L0B：`TPosition::B2`
- L0C：`TPosition::CO1`
- BiasTable：`TPosition::C2`

### Q4: 必须按照这个顺序吗？
**A**: 必须遵循数据通路顺序：GM → L1 → L0 → Compute → L0C → GM，这是硬件限制。

---

**上一页**：[Tensor API 总览](../README.md)  
**下一页**：[Layout 与层次化表述法](../01_fundamentals/layout_and_hierarchical_notation.md)  
**返回目录**：[文档导航](../README.md)
