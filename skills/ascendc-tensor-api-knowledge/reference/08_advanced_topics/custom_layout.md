# 自定义 Layout 设计

## 总体作用

除了预定义的 Layout（RowMajor/NZ/ZN），Tensor API 支持自定义 Layout，用于特殊的数据排布需求，如非连续存储、特殊步长等场景。

## 自定义 Layout 场景

### 1. 非连续存储

```cpp
// GM 上带步长的矩阵
constexpr size_t M = 128;
constexpr size_t K = 64;
constexpr size_t GM_STRIDE_M = 256;  // GM 行步长

auto shape = MakeShape(MakeShape(1, M), MakeShape(1, K));
auto stride = MakeStride(
    MakeStride(0, GM_STRIDE_M),  // 外层行步长
    MakeStride(0, 1)              // 列步长
);
auto layout = MakeLayout(shape, stride);
```

### 2. 广播维度

```cpp
// 广播矩阵：1×64（广播到 M×64）
auto shape = MakeShape(MakeShape(1, 1), MakeShape(1, 64));
auto stride = MakeStride(
    MakeStride(0, 0),    // 行步长 0（广播）
    MakeStride(0, 1)     // 列步长 1
);
auto layout = MakeLayout(shape, stride);
```

### 3. 子矩阵视图

```cpp
// 从大矩阵中提取子矩阵
constexpr size_t M_GLOBAL = 1024;
constexpr size_t K_GLOBAL = 512;
constexpr size_t M_OFFSET = 128;
constexpr size_t K_OFFSET = 64;
constexpr size_t M_TILE = 128;
constexpr size_t K_TILE = 64;

auto shape = MakeShape(MakeShape(1, M_TILE), MakeShape(1, K_TILE));
auto stride = MakeStride(
    MakeStride(0, K_GLOBAL),  // 行步长 = 全局列数
    MakeStride(0, 1)          // 列步长
);
auto tileLayout = MakeLayout(shape, stride);

// 起始地址偏移
size_t offset = M_OFFSET * K_GLOBAL + K_OFFSET;
```

## 完整示例

### 示例 1：非连续 GM 数据搬运

```cpp
using namespace AscendC;

// GM 数据：1024×512，但每行实际存储 1024 个元素
// 需要搬运的子矩阵：128×64

constexpr size_t M_GLOBAL = 1024;
constexpr size_t K_GLOBAL = 512;
constexpr size_t GM_STRIDE = 1024;  // GM 行步长（大于 K_GLOBAL）

constexpr size_t M_TILE = 128;
constexpr size_t K_TILE = 64;

// 自定义 GM Layout（非连续）
auto gmShape = MakeShape(MakeShape(1, M_TILE), MakeShape(1, K_TILE));
auto gmStride = MakeStride(
    MakeStride(0, GM_STRIDE),  // 外层行步长 = 1024
    MakeStride(0, 1)           // 列步长
);
auto gmLayout = MakeLayout(gmShape, gmStride);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);

// GM Tensor
GlobalTensor<decltype(gmTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);

// L1 Layout（连续 NZ）
auto l1Layout = MakeNZLayout<half>(M_TILE, K_TILE);
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);
LocalTensor<decltype(l1Trait)> l1Tensor;

// DataCopy（自动处理非连续步长）
DataCopy(l1Tensor, gmTensor);
```

### 示例 2：广播 Bias

```cpp
// Bias：1×N，广播到 M×N
constexpr size_t M = 128;
constexpr size_t N = 256;

// Bias Layout（广播）
auto biasShape = MakeShape(MakeShape(1, 1), MakeShape(1, N));
auto biasStride = MakeStride(
    MakeStride(0, 0),   // 行步长 0（广播）
    MakeStride(0, 1)    // 列步长 1
);
auto biasLayout = MakeLayout(biasShape, biasStride);

// BiasTable（连续）
auto biasTableLayout = MakeRowMajorLayout<half>(1, N);

// DataCopy（自动广播）
DataCopy(biasTable, biasTensor);
```

## 性能建议

### 1. 优先使用连续 Layout

```cpp
// ✅ 推荐：连续 Layout
auto layout = MakeRowMajorLayout<half>(128, 64);

// ⚠️ 谨慎：非连续 Layout（性能较差）
auto layout = MakeLayout(shape, stride);  // 步长过大
```

### 2. 对齐步长

```cpp
// ✅ 推荐：步长是 16 的倍数（分形对齐）
constexpr size_t STRIDE = 256;  // 256 % 16 = 0

// ❌ 不推荐：步长未对齐
constexpr size_t STRIDE = 100;  // 100 % 16 ≠ 0
```

## 常见错误

### 错误 1：步长导致越界

```cpp
// ❌ 错误：步长过大
auto stride = MakeStride(MakeStride(0, 1000000), MakeStride(0, 1));
// 访问元素时可能越界

// ✅ 正确：合理步长
auto stride = MakeStride(MakeStride(0, 64), MakeStride(0, 1));
```

---

**相关文档**：
- [Layout 构造接口](../02_tensor_definition/layout_construction.md)
- [返回目录](../README.md)
