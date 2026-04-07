# Tile 操作接口

## 总体作用

Tile 操作接口用于将大张量切分为小块（Tile），实现多核并行处理和数据局部性优化，是大规模矩阵计算的核心技术。

## 核心概念

### Tile 的作用

1. **适应有限 Buffer 容量**：L0A/L0B 只有 64KB，无法一次装载大矩阵
2. **多核并行**：不同核处理不同的 Tile，实现并行计算
3. **数据复用**：Tile 在 L1 缓存，减少 GM 访问次数
4. **提高局部性**：小块数据在 Cache 中效率更高

### Tile 切分示例

```
全局矩阵：1024×512
Tile 尺寸：128×64
Tile 数量：(1024/128) × (512/64) = 8 × 8 = 64 个

┌─────┬─────┬─────┬─────┬─────┬─────┬─────┬─────┐
│(0,0)│(0,1)│(0,2)│ ... │ ... │ ... │ ... │(0,7)│
├─────┼─────┼─────┼─────┼─────┼─────┼─────┼─────┤
│(1,0)│(1,1)│ ... │ ... │ ... │ ... │ ... │     │
├─────┼─────┼─────┼─────┼─────┼─────┼─────┼─────┤
│ ... │ ... │ ... │ ... │ ... │ ... │ ... │     │
├─────┼─────┼─────┼─────┼─────┼─────┼─────┼─────┤
│(7,0)│(7,1)│ ... │ ... │ ... │ ... │ ... │(7,7)│
└─────┴─────┴─────┴─────┴─────┴─────┴─────┴─────┘
每个 Tile: 128×64
```

## 接口列表

### 1. MakeTile

```cpp
template <size_t... Dims>
__aicore__ inline constexpr auto MakeTile();
```

**作用**：构造 Tile 对象，定义分块尺寸

**模板参数**：
- `Dims...`：各维度的分块大小

**返回值**：Tile 对象

**示例**：
```cpp
using namespace AscendC;

// 2D Tile：128×64
auto tile2D = MakeTile<128, 64>();

// 3D Tile：32×64×128
auto tile3D = MakeTile<32, 64, 128>();

// 4D Tile：16×32×64×64 (NCHW)
auto tile4D = MakeTile<16, 32, 64, 64>();
```

### 2. ZippedDivided

```cpp
template <typename TensorType, typename TileType, typename... CoordTypes>
__aicore__ inline auto ZippedDivided(
    const TensorType& tensor, 
    const TileType& tile,
    const CoordTypes&... coords
);
```

**作用**：根据 Tile 和坐标切分 Tensor，返回子 Tensor 视图

**参数**：
- `tensor`：源 Tensor（通常是 GlobalTensor）
- `tile`：Tile 对象
- `coords...`：Tile 坐标（Coord 对象）

**返回值**：子 Tensor 视图（不拷贝数据）

**示例**：
```cpp
// 全局张量：1024×512
auto gmLayout = MakeRowMajorLayout<half>(1024, 512);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);

// Tile 定义：128×64
auto tile = MakeTile<128, 64>();

// 切分出第 (2, 3) 个 tile
auto coord = MakeCoord(2, 3);
auto gmTile = ZippedDivided(gmTensor, tile, coord);

// gmTile 现在是 128×64 的子张量
// 起始位置：(2*128, 3*64) = (256, 192)
```

### 3. InnerPartition

```cpp
template <typename TensorType, typename TileType, typename... CoordTypes>
__aicore__ inline auto InnerPartition(
    const TensorType& tensor, 
    const TileType& tile,
    const CoordTypes&... coords
);
```

**作用**：内层切分，保留外层结构，适用于层次化 Layout

**参数**：
- `tensor`：源 Tensor
- `tile`：Tile 对象
- `coords...`：内层坐标

**返回值**：切分后的 Tensor 视图

**示例**：
```cpp
// 层次化 Layout
auto layout = MakeNZLayout<half>(128, 64);
auto trait = MakeTensorTrait<half, TPosition::A1>(layout);
LocalTensor<decltype(trait)> l1Tensor;

// 内层 Tile：16×16
auto tile = MakeTile<16, 16>();
auto coord = MakeCoord(2, 3);

// 切分内层
auto innerTile = InnerPartition(l1Tensor, tile, coord);
```

### 4. LocalTile

```cpp
template <typename TensorType, typename TileType, typename... CoordTypes>
__aicore__ inline auto LocalTile(
    const TensorType& tensor, 
    const TileType& tile,
    const CoordTypes&... coords
);
```

**作用**：获取 Local Tensor 的 Tile 视图（专用于 LocalTensor）

**参数**：
- `tensor`：LocalTensor
- `tile`：Tile 对象
- `coords...`：Tile 坐标

**返回值**：LocalTensor 的 Tile 视图

**示例**：
```cpp
// L1 Tensor：512×256
auto l1Layout = MakeNZLayout<half>(512, 256);
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);
LocalTensor<decltype(l1Trait)> l1Tensor;

// Tile：128×64
auto tile = MakeTile<128, 64>();
auto coord = MakeCoord(1, 2);

// 获取 Tile 视图
auto l1Tile = LocalTile(l1Tensor, tile, coord);
// l1Tile 指向 l1Tensor 的第 (1, 2) 个 128×64 分块
```

## 完整示例

### 示例 1：matmul 多核 Tiling

```cpp
#include "tensor_api/tensor_api_impl.h"
using namespace AscendC;

// 全局矩阵尺寸
constexpr size_t M_GLOBAL = 1024;
constexpr size_t K_GLOBAL = 512;
constexpr size_t N_GLOBAL = 1024;

// Tile 尺寸
constexpr size_t M_TILE = 128;
constexpr size_t K_TILE = 64;
constexpr size_t N_TILE = 256;

// Tile 数量
constexpr size_t NUM_M = M_GLOBAL / M_TILE;  // 8
constexpr size_t NUM_K = K_GLOBAL / K_TILE;  // 8
constexpr size_t NUM_N = N_GLOBAL / N_TILE;  // 4

extern "C" __global__ __aicore__ void matmul_tiling(
    GM_ADDR a_gm, GM_ADDR b_gm, GM_ADDR c_gm)
{
    // Step 1: 定义全局 Layout 和 Tensor
    auto gmLayoutA = MakeRowMajorLayout<half>(M_GLOBAL, K_GLOBAL);
    auto gmTraitA = MakeTensorTrait<half, TPosition::GM>(gmLayoutA);
    GlobalTensor<decltype(gmTraitA)> aGlobal;
    aGlobal.SetGlobalBuffer((__gm__ half*)a_gm);
    
    // ... 类似定义 bGlobal, cGlobal
    
    // Step 2: 定义 Tile
    auto tileA = MakeTile<M_TILE, K_TILE>();
    auto tileB = MakeTile<K_TILE, N_TILE>();
    auto tileC = MakeTile<M_TILE, N_TILE>();
    
    // Step 3: 多核并行（简单行分配）
    size_t core_id = GetBlockIdx();
    size_t num_cores = GetBlockNum();
    
    for (size_t tile_m = core_id; tile_m < NUM_M; tile_m += num_cores) {
        for (size_t tile_n = 0; tile_n < NUM_N; tile_n++) {
            // 累加 K 方向的所有 tile
            ProcessTileMN(tile_m, tile_n, aGlobal, bGlobal, cGlobal, tileA, tileB, tileC);
        }
    }
}

void ProcessTileMN(
    size_t tile_m, size_t tile_n,
    GlobalTensor<...>& aGlobal, 
    GlobalTensor<...>& bGlobal, 
    GlobalTensor<...>& cGlobal,
    auto tileA, auto tileB, auto tileC)
{
    // L1/L0 Tensor 定义
    auto l1LayoutA = MakeNZLayout<half>(M_TILE, K_TILE);
    auto l1TraitA = MakeTensorTrait<half, TPosition::A1>(l1LayoutA);
    LocalTensor<decltype(l1TraitA)> a1Local;
    
    // ... 类似定义 b1Local, cL0C 等
    
    // 初始化 L0C 为 0（用于累加）
    // ...
    
    // K 方向循环累加
    for (size_t tile_k = 0; tile_k < NUM_K; tile_k++) {
        // Step 4: 切分 GM Tile
        auto coordA = MakeCoord(tile_m, tile_k);
        auto gmTileA = ZippedDivided(aGlobal, tileA, coordA);
        
        auto coordB = MakeCoord(tile_k, tile_n);
        auto gmTileB = ZippedDivided(bGlobal, tileB, coordB);
        
        // Step 5: GM → L1
        DataCopy(a1Local, gmTileA);
        DataCopy(b1Local, gmTileB);
        
        // Step 6: L1 → L0
        LoadData(a2Local, a1Local);
        LoadData(b2Local, b1Local);
        
        // Step 7: Cube 计算（累加）
        Mmad(cL0C, a2Local, b2Local);  // 累加到 cL0C
    }
    
    // Step 8: L0C → GM
    auto coordC = MakeCoord(tile_m, tile_n);
    auto gmTileC = ZippedDivided(cGlobal, tileC, coordC);
    FixPipe(gmTileC, cL0C);
}
```

### 示例 2：两级 Tiling（大 Tile → 小 Tile）

```cpp
// 两级 Tiling：大 Tile 适配 L1，小 Tile 适配 L0

constexpr size_t M_MACRO = 256;   // 大 Tile（适配 L1）
constexpr size_t K_MACRO = 128;
constexpr size_t M_MICRO = 128;   // 小 Tile（适配 L0）
constexpr size_t K_MICRO = 64;

auto macroTile = MakeTile<M_MACRO, K_MACRO>();
auto microTile = MakeTile<M_MICRO, K_MICRO>();

// 全局矩阵：1024×512
auto gmLayout = MakeRowMajorLayout<half>(1024, 512);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);

// 切分大 Tile
for (size_t mi = 0; mi < 4; mi++) {
    for (size_t mj = 0; mj < 4; mj++) {
        auto macroCoord = MakeCoord(mi, mj);
        auto macroTensor = ZippedDivided(gmTensor, macroTile, macroCoord);
        
        // 切分小 Tile
        for (size_t si = 0; si < 2; si++) {
            for (size_t sj = 0; sj < 2; sj++) {
                auto microCoord = MakeCoord(si, sj);
                auto microTensor = ZippedDivided(macroTensor, microTile, microCoord);
                
                // 处理 128×64 的小 Tile
                ProcessMicroTile(microTensor);
            }
        }
    }
}
```

## 性能优化

### 1. Tile 尺寸选择原则

```cpp
// ✅ 推荐：Tile 足够大，减少 GM 访问
// 但不超过 L0A/L0B 容量（64KB）

// half 类型：64KB / 2 = 32768 元素
// 128×256 = 32768 ✅
// 256×128 = 32768 ✅

// ❌ 不推荐：Tile 太小
// 16×16 = 256 元素（太小，GM 访问次数多）
```

### 2. 对齐 Tile 尺寸

```cpp
// ✅ 推荐：Tile 对齐到分形大小（16）
constexpr size_t M_TILE = 128;  // 128 / 16 = 8 ✅
constexpr size_t K_TILE = 64;   // 64 / 16 = 4 ✅

// ❌ 不推荐：未对齐
constexpr size_t M_TILE = 120;  // 120 / 16 = 7.5 ❌
```

### 3. 负载均衡

```cpp
// 多核并行：循环分配
size_t core_id = GetBlockIdx();
size_t num_cores = GetBlockNum();

for (size_t tile_m = core_id; tile_m < NUM_M; tile_m += num_cores) {
    for (size_t tile_n = 0; tile_n < NUM_N; tile_n++) {
        ProcessTile(tile_m, tile_n);
    }
}
```

## 常见错误

### 错误 1：Tile 尺寸超过 Buffer 容量

```cpp
// ❌ 错误：Tile 太大，无法放入 L0A（64KB）
constexpr size_t M_TILE = 512;   // 512×256×2 = 256KB > 64KB
constexpr size_t K_TILE = 256;

auto l0Layout = MakeNZLayout<half>(M_TILE, K_TILE);
auto l0Trait = MakeTensorTrait<half, TPosition::A2>(l0Layout);
LocalTensor<decltype(l0Trait)> l0Tensor;  // 运行时 Buffer 不足！

// ✅ 正确：Tile 适配 L0A 容量
constexpr size_t M_TILE = 128;   // 128×64×2 = 16KB << 64KB
constexpr size_t K_TILE = 64;
```

### 错误 2：Tile 坐标越界

```cpp
// ❌ 错误：坐标超出范围
auto tile = MakeTile<128, 64>();
auto coord = MakeCoord(10, 10);  // 超出矩阵范围（假设只有 8×8 个 tile）
auto tileTensor = ZippedDivided(gmTensor, tile, coord);  // 越界！

// ✅ 正确：检查坐标范围
size_t max_tile_m = M_GLOBAL / M_TILE;
size_t max_tile_k = K_GLOBAL / K_TILE;
if (coord_m < max_tile_m && coord_k < max_tile_k) {
    auto coord = MakeCoord(coord_m, coord_k);
    auto tileTensor = ZippedDivided(gmTensor, tile, coord);
}
```

### 错误 3：Tile 尺寸未对齐全局矩阵

```cpp
// ❌ 错误：全局矩阵不是 Tile 的整数倍
// 全局：1000×500, Tile: 128×64
// 1000 / 128 = 7.8125（不是整数）

// ✅ 正确：全局矩阵是 Tile 的整数倍
// 全局：1024×512, Tile: 128×64
// 1024 / 128 = 8 ✅
// 512 / 64 = 8 ✅
```

## 总结

### 核心接口

1. **MakeTile**：定义 Tile 尺寸
2. **ZippedDivided**：切分 GlobalTensor
3. **InnerPartition**：内层切分（层次化）
4. **LocalTile**：LocalTensor 的 Tile 视图

### 性能原则

1. **Tile 足够大**：减少 GM 访问
2. **适配 Buffer**：不超过 L0A/L0B 容量
3. **对齐分形**：Tile 尺寸是 16 的倍数
4. **负载均衡**：多核并行处理

---

**相关文档**：
- [Coord 和 Tile 定义](../02_tensor_definition/coord_and_tile.md)
- [NPU 存储层次](../01_fundamentals/memory_hierarchy.md)
- [返回目录](../README.md)
