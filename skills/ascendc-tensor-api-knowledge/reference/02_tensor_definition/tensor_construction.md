# Tensor 构造接口

## 总体作用

Tensor 构造接口用于创建带类型的张量对象，包括 GlobalTensor（GM 上的张量）和 LocalTensor（Local Buffer 上的张量）。Tensor 封装了数据类型、Buffer 位置、Layout 等完整信息。

## 核心概念

### TensorTrait

TensorTrait 是张量的特性描述，包含：
- **数据类型**：half/float/int8_t 等
- **Buffer 位置**：GM/A1/B1/A2/B2/CO1 等
- **Layout**：Shape + Stride

```cpp
// TensorTrait 的构成
TensorTrait = DataType + TPosition + Layout
```

### GlobalTensor vs LocalTensor

| 特性 | GlobalTensor | LocalTensor |
|-----|-------------|------------|
| 位置 | Global Memory (GM) | Local Buffer (L1/L0/UB) |
| 容量 | GB 级别 | KB 级别 |
| 访问 | 所有核共享 | 单核独享 |
| 初始化 | 需要设置 GM 地址 | 编译器自动分配 |
| TPosition | GM | A1/B1/A2/B2/CO1/VECIN 等 |

## 接口列表

### 1. MakeTensorTrait

```cpp
template <typename T, TPosition position, typename LayoutType>
__aicore__ inline constexpr auto MakeTensorTrait(const LayoutType& layout);
```

**作用**：构造 TensorTrait 对象

**模板参数**：
- `T`：数据类型（half/float/int8_t 等）
- `position`：Buffer 位置（TPosition 枚举）
- `LayoutType`：Layout 类型（自动推导）

**参数**：
- `layout`：Layout 对象

**返回值**：TensorTrait 对象

**示例**：
```cpp
using namespace AscendC;

// 构造 GM 上的 TensorTrait
auto gmLayout = MakeRowMajorLayout<half>(128, 64);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);

// 构造 L1 上的 TensorTrait
auto l1Layout = MakeNZLayout<half>(128, 64);
auto l1TraitA = MakeTensorTrait<half, TPosition::A1>(l1Layout);  // 左矩阵
auto l1TraitB = MakeTensorTrait<half, TPosition::B1>(l1Layout);  // 右矩阵

// 构造 L0 上的 TensorTrait
auto l0TraitA = MakeTensorTrait<half, TPosition::A2>(l1Layout);  // L0A
auto l0TraitB = MakeTensorTrait<half, TPosition::B2>(l1Layout);  // L0B

// 构造 L0C 上的 TensorTrait
auto l0cLayout = MakeNZLayout<float>(128, 256);
auto l0cTrait = MakeTensorTrait<float, TPosition::CO1>(l0cLayout);
```

### 2. GlobalTensor

```cpp
template <typename TensorTraitType>
class GlobalTensor {
public:
    // 设置 GM 地址
    void SetGlobalBuffer(__gm__ void* buffer);
    
    // 获取 Layout
    auto GetLayout() const;
    
    // 其他方法...
};
```

**作用**：GM 上的张量对象

**模板参数**：
- `TensorTraitType`：TensorTrait 类型

**主要方法**：
- `SetGlobalBuffer`：设置 GM 地址（必须调用）

**示例**：
```cpp
// 定义 Trait
auto gmLayout = MakeRowMajorLayout<half>(128, 64);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);

// 构造 GlobalTensor
GlobalTensor<decltype(gmTrait)> gmTensor;

// 设置 GM 地址（必须！）
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);
```

### 3. LocalTensor

```cpp
template <typename TensorTraitType>
class LocalTensor {
public:
    // 设置 TensorTrait
    void SetTensorTrait(const TensorTraitType& trait);
    
    // 获取 Layout
    auto GetLayout() const;
    
    // 其他方法...
};
```

**作用**：Local Buffer 上的张量对象

**模板参数**：
- `TensorTraitType`：TensorTrait 类型

**主要方法**：
- `SetTensorTrait`：设置 TensorTrait（可选，也可自动推导）

**示例**：
```cpp
// 定义 Trait
auto l1Layout = MakeNZLayout<half>(128, 64);
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);

// 构造 LocalTensor
LocalTensor<decltype(l1Trait)> l1Tensor;

// 设置 Trait（可选）
l1Tensor.SetTensorTrait(l1Trait);
```

## TPosition 完整列表

### Cube 核相关位置

| TPosition | 名称 | Buffer | 容量 | 对齐 | 用途 |
|-----------|------|--------|------|------|------|
| `GM` | Global Memory | GM | GB | 无 | 全局存储 |
| `A1` | L1 Buffer (左) | L1 | 512KB 共享 | 32B | 左矩阵输入 |
| `B1` | L1 Buffer (右) | L1 | 512KB 共享 | 32B | 右矩阵输入 |
| `C1` | L1 Buffer (Bias) | L1 | 512KB 共享 | 32B | Bias 输入 |
| `A2` | L0A Buffer | L0A | 64KB | 512B | Cube 左矩阵 |
| `B2` | L0B Buffer | L0B | 64KB | 512B | Cube 右矩阵 |
| `C2` | BiasTable | BiasTable | 1KB | 64B | Cube Bias |
| `CO1` | L0C Buffer | L0C | 64KB×2 | 64B | Cube 输出 |
| `C2PIPE2GM` | Fixpipe | Fixpipe | ~4KB/次 | 128B | L0C→GM |

### Vector 核相关位置

| TPosition | 名称 | Buffer | 容量 | 对齐 | 用途 |
|-----------|------|--------|------|------|------|
| `VECIN` | UB 输入 | UB | ~128KB | 32B | Vector 输入 |
| `VECOUT` | UB 输出 | UB | ~128KB | 32B | Vector 输出 |
| `VECCALC` | UB 计算 | UB | ~128KB | 32B | Vector 计算 |

## 完整示例

### 示例 1：matmul 的 Tensor 构造

```cpp
#include "tensor_api/tensor_api_impl.h"
using namespace AscendC;

// 矩阵尺寸
constexpr size_t M = 128;
constexpr size_t K = 64;
constexpr size_t N = 256;

// Step 1: 定义 Layout
auto gmLayoutA = MakeRowMajorLayout<half>(M, K);
auto gmLayoutB = MakeRowMajorLayout<half>(K, N);
auto gmLayoutC = MakeRowMajorLayout<float>(M, N);
auto gmLayoutBias = MakeRowMajorLayout<half>(1, N);

auto l1LayoutA = MakeNZLayout<half>(M, K);
auto l1LayoutB = MakeNZLayout<half>(K, N);
auto l1LayoutBias = MakeRowMajorLayout<half>(1, N);

auto l0LayoutA = MakeNZLayout<half>(M, K);
auto l0LayoutB = MakeNZLayout<half>(K, N);

auto l0cLayout = MakeNZLayout<float>(M, N);

// Step 2: 构造 TensorTrait
auto gmTraitA = MakeTensorTrait<half, TPosition::GM>(gmLayoutA);
auto gmTraitB = MakeTensorTrait<half, TPosition::GM>(gmLayoutB);
auto gmTraitC = MakeTensorTrait<float, TPosition::GM>(gmLayoutC);
auto gmTraitBias = MakeTensorTrait<half, TPosition::GM>(gmLayoutBias);

auto l1TraitA = MakeTensorTrait<half, TPosition::A1>(l1LayoutA);
auto l1TraitB = MakeTensorTrait<half, TPosition::B1>(l1LayoutB);
auto l1TraitBias = MakeTensorTrait<half, TPosition::C1>(l1LayoutBias);

auto l0TraitA = MakeTensorTrait<half, TPosition::A2>(l0LayoutA);
auto l0TraitB = MakeTensorTrait<half, TPosition::B2>(l0LayoutB);

auto l0cTrait = MakeTensorTrait<float, TPosition::CO1>(l0cLayout);

// Step 3: 构造 GlobalTensor
GlobalTensor<decltype(gmTraitA)> aGlobal, bGlobal;
aGlobal.SetGlobalBuffer((__gm__ half*)a_gm_addr);
bGlobal.SetGlobalBuffer((__gm__ half*)b_gm_addr);

GlobalTensor<decltype(gmTraitC)> cGlobal;
cGlobal.SetGlobalBuffer((__gm__ float*)c_gm_addr);

GlobalTensor<decltype(gmTraitBias)> biasGlobal;
biasGlobal.SetGlobalBuffer((__gm__ half*)bias_gm_addr);

// Step 4: 构造 LocalTensor
LocalTensor<decltype(l1TraitA)> a1Local;
LocalTensor<decltype(l1TraitB)> b1Local;
LocalTensor<decltype(l1TraitBias)> biasL1;

LocalTensor<decltype(l0TraitA)> a2Local;
LocalTensor<decltype(l0TraitB)> b2Local;

LocalTensor<decltype(l0cTrait)> cL0C;

// 准备完毕，可以进行数据搬运和计算
```

### 示例 2：带 Tiling 的 Tensor 构造

```cpp
// 全局矩阵：1024×512
// Tile 尺寸：128×64

constexpr size_t M_GLOBAL = 1024;
constexpr size_t K_GLOBAL = 512;
constexpr size_t M_TILE = 128;
constexpr size_t K_TILE = 64;

// 全局 Layout
auto gmLayoutGlobal = MakeRowMajorLayout<half>(M_GLOBAL, K_GLOBAL);
auto gmTraitGlobal = MakeTensorTrait<half, TPosition::GM>(gmLayoutGlobal);

// GlobalTensor
GlobalTensor<decltype(gmTraitGlobal)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);

// Tile Layout
auto tile = MakeTile<M_TILE, K_TILE>();
auto gmLayoutTile = MakeRowMajorLayout<half>(M_TILE, K_TILE);
auto gmTraitTile = MakeTensorTrait<half, TPosition::GM>(gmLayoutTile);

// 切分出 Tile
auto coord = MakeCoord(2, 3);  // 第 (2, 3) 个 tile
auto gmTile = ZippedDivided(gmTensor, tile, coord);

// L1 Tile
auto l1LayoutTile = MakeNZLayout<half>(M_TILE, K_TILE);
auto l1TraitTile = MakeTensorTrait<half, TPosition::A1>(l1LayoutTile);
LocalTensor<decltype(l1TraitTile)> l1Tile;

// DataCopy tile
DataCopy(l1Tile, gmTile);
```

### 示例 3：Vector 核计算

```cpp
// Vector 核逐元素加法：C = A + B
// A, B, C: 1024 向量

constexpr size_t SIZE = 1024;

// UB Layout
auto ubLayout = MakeRowMajorLayout<half>(1, SIZE);
auto ubTrait = MakeTensorTrait<half, TPosition::VECIN>(ubLayout);

// UB Tensor
LocalTensor<decltype(ubTrait)> aUB, bUB;
LocalTensor<decltype(MakeTensorTrait<half, TPosition::VECOUT>(ubLayout))> cUB;

// GM Tensor
auto gmLayout = MakeRowMajorLayout<half>(1, SIZE);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> aGM, bGM, cGM;
aGM.SetGlobalBuffer((__gm__ half*)a_gm);
bGM.SetGlobalBuffer((__gm__ half*)b_gm);
cGM.SetGlobalBuffer((__gm__ half*)c_gm);

// GM → UB
DataCopy(aUB, aGM);
DataCopy(bUB, bGM);

// Vector 核计算
Add(cUB, aUB, bUB, SIZE);

// UB → GM
DataCopy(cGM, cUB);
```

## 性能优化

### 1. 使用 decltype 简化类型

```cpp
// ✅ 推荐：使用 decltype 自动推导
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> gmTensor;

// ❌ 不推荐：手动写类型（冗长）
GlobalTensor<TensorTrait<half, TPosition::GM, decltype(gmLayout)>> gmTensor;
```

### 2. 复用 TensorTrait

```cpp
// ✅ 推荐：复用相同的 Trait
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);
LocalTensor<decltype(l1Trait)> tensor1, tensor2, tensor3;

// 多个 Tensor 共享同一个 Trait 类型
```

### 3. 合理规划 Buffer 位置

```cpp
// ✅ 正确：根据用途选择 TPosition
auto l1TraitA = MakeTensorTrait<half, TPosition::A1>(layout);  // 左矩阵
auto l1TraitB = MakeTensorTrait<half, TPosition::B1>(layout);  // 右矩阵

// ❌ 错误：混淆 A1/B1
auto l1TraitA = MakeTensorTrait<half, TPosition::B1>(layout);  // 应该是 A1！
```

## 常见错误

### 错误 1：忘记设置 GM 地址

```cpp
// ❌ 错误：未调用 SetGlobalBuffer
GlobalTensor<TraitType> gmTensor;
DataCopy(l1Tensor, gmTensor);  // 运行时地址错误！

// ✅ 正确
GlobalTensor<TraitType> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);
DataCopy(l1Tensor, gmTensor);
```

### 错误 2：Buffer 位置不匹配

```cpp
// ❌ 错误：LocalTensor 使用 GM 位置
auto trait = MakeTensorTrait<half, TPosition::GM>(layout);
LocalTensor<decltype(trait)> localTensor;  // 错误！

// ✅ 正确
auto trait = MakeTensorTrait<half, TPosition::A1>(layout);
LocalTensor<decltype(trait)> localTensor;
```

### 错误 3：数据类型不匹配

```cpp
// ❌ 错误：Trait 数据类型与 Layout 不一致
auto layout = MakeNZLayout<half>(128, 64);
auto trait = MakeTensorTrait<float, TPosition::A1>(layout);  // half vs float

// ✅ 正确
auto layout = MakeNZLayout<half>(128, 64);
auto trait = MakeTensorTrait<half, TPosition::A1>(layout);
```

## 总结

### 核心要点

1. **TensorTrait** = DataType + TPosition + Layout
2. **GlobalTensor**：GM 上的张量，需要 `SetGlobalBuffer`
3. **LocalTensor**：Local Buffer 上的张量，自动分配
4. **TPosition**：指定 Buffer 位置（GM/A1/B1/A2/B2/CO1 等）

### 构造流程

```
1. 定义 Layout
   ↓
2. 构造 TensorTrait
   ↓
3. 声明 Tensor (GlobalTensor/LocalTensor)
   ↓
4. 设置地址或 Trait
   ↓
5. 使用 Tensor 进行数据搬运和计算
```

### 选择原则

- **GM 数据**：`GlobalTensor` + `TPosition::GM`
- **L1 左矩阵**：`LocalTensor` + `TPosition::A1`
- **L1 右矩阵**：`LocalTensor` + `TPosition::B1`
- **L0A**：`LocalTensor` + `TPosition::A2`
- **L0B**：`LocalTensor` + `TPosition::B2`
- **L0C**：`LocalTensor` + `TPosition::CO1`
- **UB**：`LocalTensor` + `TPosition::VECIN/VECOUT`

---

**相关文档**：
- [Layout 构造接口](layout_construction.md)
- [NPU 存储层次](../01_fundamentals/memory_hierarchy.md)
- [返回目录](../README.md)
