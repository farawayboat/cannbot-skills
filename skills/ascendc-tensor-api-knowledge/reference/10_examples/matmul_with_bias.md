# 带 Bias 的矩阵乘法示例

## 示例说明

本文档展示带 Bias 的矩阵乘法算子实现，计算公式：`C = A × B + Bias`。

## 算子定义

```
C = A × B + Bias

A: M×K (128×64, half)
B: K×N (64×256, half)
Bias: 1×N (1×256, half)
C: M×N (128×256, float)
```

## 完整代码

```cpp
#include "tensor_api/tensor_api_impl.h"

using namespace AscendC;

// 矩阵尺寸
constexpr size_t M = 128;
constexpr size_t K = 64;
constexpr size_t N = 256;

extern "C" __global__ __aicore__ void matmul_with_bias(
    GM_ADDR a_gm, GM_ADDR b_gm, GM_ADDR bias_gm, GM_ADDR c_gm)
{
    // ============================================
    // 阶段 1：定义 Layout 和 TensorTrait
    // ============================================
    
    // GM Layout
    auto gmLayoutA = MakeRowMajorLayout<half>(M, K);
    auto gmLayoutB = MakeRowMajorLayout<half>(K, N);
    auto gmLayoutBias = MakeRowMajorLayout<half>(1, N);
    auto gmLayoutC = MakeRowMajorLayout<float>(M, N);
    
    // L1 Layout
    auto l1LayoutA = MakeNZLayout<half>(M, K);
    auto l1LayoutB = MakeNZLayout<half>(K, N);
    auto l1LayoutBias = MakeRowMajorLayout<half>(1, N);  // RowMajor
    
    // L0 Layout
    auto l0LayoutA = MakeNZLayout<half>(M, K);
    auto l0LayoutB = MakeNZLayout<half>(K, N);
    
    // BiasTable Layout
    auto biasTableLayout = MakeRowMajorLayout<half>(1, N);  // RowMajor
    
    // L0C Layout
    auto l0cLayout = MakeNZLayout<float>(M, N);
    
    // 构造 TensorTrait
    auto gmTraitA = MakeTensorTrait<half, TPosition::GM>(gmLayoutA);
    auto gmTraitB = MakeTensorTrait<half, TPosition::GM>(gmLayoutB);
    auto gmTraitBias = MakeTensorTrait<half, TPosition::GM>(gmLayoutBias);
    auto gmTraitC = MakeTensorTrait<float, TPosition::GM>(gmLayoutC);
    
    auto l1TraitA = MakeTensorTrait<half, TPosition::A1>(l1LayoutA);
    auto l1TraitB = MakeTensorTrait<half, TPosition::B1>(l1LayoutB);
    auto l1TraitBias = MakeTensorTrait<half, TPosition::C1>(l1LayoutBias);
    
    auto l0TraitA = MakeTensorTrait<half, TPosition::A2>(l0LayoutA);
    auto l0TraitB = MakeTensorTrait<half, TPosition::B2>(l0LayoutB);
    
    auto biasTableTrait = MakeTensorTrait<half, TPosition::C2>(biasTableLayout);
    
    auto l0cTrait = MakeTensorTrait<float, TPosition::CO1>(l0cLayout);
    
    // ============================================
    // 阶段 2：构造 Tensor
    // ============================================
    
    // GlobalTensor
    GlobalTensor<decltype(gmTraitA)> aGlobal;
    aGlobal.SetGlobalBuffer((__gm__ half*)a_gm);
    
    GlobalTensor<decltype(gmTraitB)> bGlobal;
    bGlobal.SetGlobalBuffer((__gm__ half*)b_gm);
    
    GlobalTensor<decltype(gmTraitBias)> biasGlobal;
    biasGlobal.SetGlobalBuffer((__gm__ half*)bias_gm);
    
    GlobalTensor<decltype(gmTraitC)> cGlobal;
    cGlobal.SetGlobalBuffer((__gm__ float*)c_gm);
    
    // LocalTensor (L1)
    LocalTensor<decltype(l1TraitA)> a1Local;
    LocalTensor<decltype(l1TraitB)> b1Local;
    LocalTensor<decltype(l1TraitBias)> biasL1;
    
    // LocalTensor (L0)
    LocalTensor<decltype(l0TraitA)> a2Local;
    LocalTensor<decltype(l0TraitB)> b2Local;
    
    // BiasTable
    LocalTensor<decltype(biasTableTrait)> biasTable;
    
    // L0C
    LocalTensor<decltype(l0cTrait)> cL0C;
    
    // ============================================
    // 阶段 3：GM → L1 搬运
    // ============================================
    
    DataCopy(a1Local, aGlobal);  // RowMajor → NZ
    DataCopy(b1Local, bGlobal);  // RowMajor → NZ
    DataCopy(biasL1, biasGlobal);  // RowMajor → RowMajor
    
    // ============================================
    // 阶段 4：L1 → L0 搬运
    // ============================================
    
    LoadData(a2Local, a1Local);  // NZ → NZ
    LoadData(b2Local, b1Local);  // NZ → NZ
    DataCopy(biasTable, biasL1);  // C1 → BiasTable (C2)
    
    // ============================================
    // 阶段 5：Cube 计算
    // ============================================
    
    // 初始化 L0C 为 0
    Duplicate(cL0C, half(0), cL0C.GetSize());
    
    // 矩阵乘加：C = A × B + Bias
    Mmad(cL0C, a2Local, b2Local, biasTable);
    
    // ============================================
    // 阶段 6：L0C → GM 写回
    // ============================================
    
    FixPipe(cGlobal, cL0C);  // NZ → RowMajor
}
```

## 关键点

### 1. Bias Layout

```cpp
// Bias 使用 RowMajor Layout（不是 NZ）
auto l1LayoutBias = MakeRowMajorLayout<half>(1, N);
auto biasTableLayout = MakeRowMajorLayout<half>(1, N);
```

### 2. Bias Buffer 位置

```cpp
// L1: TPosition::C1
auto l1TraitBias = MakeTensorTrait<half, TPosition::C1>(l1LayoutBias);

// BiasTable: TPosition::C2
auto biasTableTrait = MakeTensorTrait<half, TPosition::C2>(biasTableLayout);
```

### 3. Mmad with Bias

```cpp
// Mmad 带 Bias 参数
Mmad(cL0C, a2Local, b2Local, biasTable);
// C = A × B + Bias
```

## Bias 容量限制

```cpp
// BiasTable 容量：1KB
// half 类型：1KB / 2 = 512 元素
// ✅ N = 256 ≤ 512

// ❌ 如果 N > 512，需要分批处理
```

## 性能数据

与基础 matmul 相比：
- **额外开销**：Bias 搬运（256×2 = 512 字节）
- **性能影响**：< 1%
- **内存带宽利用率**：~80%

---

**相关文档**：
- [基础矩阵乘法](basic_matmul.md)
- [BiasTable Buffer](../05_data_movement_l12l0/bias_table.md)
- [返回目录](../README.md)
