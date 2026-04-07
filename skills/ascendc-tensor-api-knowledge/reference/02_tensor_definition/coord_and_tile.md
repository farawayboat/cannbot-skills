# Coord 和 Tile 定义

## 总体作用

Coord（坐标）用于定位张量中的元素或块，Tile（分块）用于描述张量的分块切分方式。两者配合使用可以实现高效的多核并行计算和数据局部性优化。

## Coord（坐标）

### 定义
Coord 定义张量中元素或分块的逻辑坐标，用于索引和定位。

### 基本用法

```cpp
#include "tensor_api/tensor_api_impl.h"
using namespace AscendC;

// 1D 坐标
auto coord1D = MakeCoord(10);  // 第 10 个元素

// 2D 坐标（矩阵）
auto coord2D = MakeCoord(8, 16);  // (行=8, 列=16)

// 3D 坐标
auto coord3D = MakeCoord(4, 8, 16);  // (D0=4, D1=8, D2=16)

// 4D 坐标（NCHW）
auto coord4D = MakeCoord(2, 16, 32, 48);  // (N=2, C=16, H=32, W=48)
```

### 层次化 Coord

```cpp
// 两层结构
auto coordH = MakeCoord(
    MakeCoord(8, 2),   // 外层坐标：(外层行=8, 外层列=2)
    MakeCoord(4, 10)   // 内层坐标：(内层行=4, 内层列=10)
);
// 定位到：(8*内层行数+4, 2*内层列数+10)
```

### 坐标到索引转换

```cpp
// 通过 Layout 转换坐标到线性索引
auto layout = MakeRowMajorLayout<half>(128, 64);
auto coord = MakeCoord(10, 20);

// Layout 提供坐标映射
auto index = layout(coord);  // 10 * 64 + 20 = 660
```

## Tile（分块）

### 定义
Tile 定义张量的分块尺寸，用于将大张量切分为小块以适应有限的 Buffer 容量。

### 基本用法

```cpp
// 1D Tile
auto tile1D = MakeTile<128>();  // 分块大小 128

// 2D Tile
auto tile2D = MakeTile<128, 64>();  // (行=128, 列=64)

// 3D Tile
auto tile3D = MakeTile<32, 64, 128>();  // (D0=32, D1=64, D2=128)
```

### Tile 切分

```cpp
// 全局张量：1024×512 矩阵
// Tile 尺寸：128×64

constexpr size_t M_GLOBAL = 1024;
constexpr size_t K_GLOBAL = 512;
constexpr size_t M_TILE = 128;
constexpr size_t K_TILE = 64;

// Tile 数量
constexpr size_t NUM_M_TILES = M_GLOBAL / M_TILE;  // 8
constexpr size_t NUM_K_TILES = K_GLOBAL / K_TILE;  // 8

// 当前核处理第 (tile_m, tile_k) 个分块
for (size_t tile_m = 0; tile_m < NUM_M_TILES; tile_m++) {
    for (size_t tile_k = 0; tile_k < NUM_K_TILES; tile_k++) {
        // 处理 tile (tile_m, tile_k)
        ProcessTile(tile_m, tile_k);
    }
}
```

## Tile 操作接口

### 1. MakeTile

```cpp
template <size_t... Dims>
__aicore__ inline constexpr auto MakeTile();
```

**作用**：构造 Tile 对象

**示例**：
```cpp
auto tile = MakeTile<128, 64>();  // 128×64 分块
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

**作用**：根据 Tile 和坐标切分 Tensor，返回子 Tensor

**示例**：
```cpp
// 全局张量
auto gmLayout = MakeRowMajorLayout<half>(1024, 512);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);

// Tile 定义
auto tile = MakeTile<128, 64>();

// 切分出第 (2, 3) 个 tile
auto tileCoord = MakeCoord(2, 3);
auto gmTile = ZippedDivided(gmTensor, tile, tileCoord);

// gmTile 现在指向 128×64 的子张量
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

**作用**：内层切分，保留外层结构

**示例**：
```cpp
auto tile = MakeTile<16, 16>();
auto coord = MakeCoord(2, 3);
auto partitioned = InnerPartition(gmTensor, tile, coord);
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

**作用**：获取 Local Tensor 的 Tile 视图

**示例**：
```cpp
auto l1Layout = MakeNZLayout<half>(512, 256);
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);
LocalTensor<decltype(l1Trait)> l1Tensor;

auto tile = MakeTile<128, 64>();
auto coord = MakeCoord(1, 2);
auto l1Tile = LocalTile(l1Tensor, tile, coord);
```

## Tile 切分示例

### 示例 1：matmul 多核切分

```cpp
// C = A × B
// A: 1024×512, B: 512×1024, C: 1024×1024

// Tile 尺寸
constexpr size_t M_TILE = 128;
constexpr size_t K_TILE = 64;
constexpr size_t N_TILE = 256;

// A 矩阵切分
auto tileA = MakeTile<M_TILE, K_TILE>();
for (size_t i = 0; i < 1024 / M_TILE; i++) {
    for (size_t j = 0; j < 512 / K_TILE; j++) {
        auto coord = MakeCoord(i, j);
        auto tileA_ij = ZippedDivided(aGlobal, tileA, coord);
        // 处理 tileA_ij (128×64)
    }
}

// B 矩阵切分
auto tileB = MakeTile<K_TILE, N_TILE>();
// ...

// C 矩阵切分
auto tileC = MakeTile<M_TILE, N_TILE>();
// ...
```

### 示例 2：层次化 Tile

```cpp
// 两级切分：大 Tile → 小 Tile
constexpr size_t M_MACRO = 256;   // 大 Tile
constexpr size_t K_MACRO = 128;
constexpr size_t M_MICRO = 128;   // 小 Tile
constexpr size_t K_MICRO = 64;

// 全局矩阵：1024×512
auto macroTile = MakeTile<M_MACRO, K_MACRO>();   // 256×128
auto microTile = MakeTile<M_MICRO, K_MICRO>();   // 128×64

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
            }
        }
    }
}
```

## 性能优化

### 1. Tile 尺寸选择

```cpp
// ❌ 不推荐：Tile 太小，GM 访问次数多
constexpr size_t M_TILE = 16;   // 太小
constexpr size_t K_TILE = 16;

// ✅ 推荐：Tile 足够大，利用 L1 缓存
constexpr size_t M_TILE = 128;  // 接近 L0A 容量
constexpr size_t K_TILE = 64;
constexpr size_t N_TILE = 256;
```

### 2. 对齐 Tile 尺寸

```cpp
// ✅ 推荐：Tile 尺寸对齐到分形大小（16）
constexpr size_t M_TILE = 128;  // 128 / 16 = 8 ✅
constexpr size_t K_TILE = 64;   // 64 / 16 = 4 ✅

// ❌ 不推荐：未对齐，需要 padding
constexpr size_t M_TILE = 120;  // 120 / 16 = 7.5 ❌
```

### 3. 负载均衡

```cpp
// 多核并行：每个核处理不同的 Tile
size_t core_id = GetBlockIdx();
size_t num_cores = GetBlockNum();

// 简单分配：按行分配
for (size_t tile_m = core_id; tile_m < NUM_M_TILES; tile_m += num_cores) {
    for (size_t tile_k = 0; tile_k < NUM_K_TILES; tile_k++) {
        ProcessTile(tile_m, tile_k);
    }
}
```

## 常见错误

### 错误 1：Tile 尺寸超过 Buffer 容量

```cpp
// ❌ 错误：Tile 太大，无法放入 L0A
constexpr size_t M_TILE = 512;   // 512×256×2 = 256KB > 64KB (L0A)
constexpr size_t K_TILE = 256;

// ✅ 正确：Tile 适配 L0A 容量
constexpr size_t M_TILE = 128;   // 128×64×2 = 16KB << 64KB ✅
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

## 总结

### 核心要点

1. **Coord**：定位张量元素或分块的坐标
2. **Tile**：定义分块的尺寸
3. **Tile 操作**：
   - `MakeTile`：构造 Tile
   - `ZippedDivided`：切分 Global Tensor
   - `InnerPartition`：内层切分
   - `LocalTile`：Local Tensor 的 Tile 视图

4. **性能优化**：
   - Tile 尺寸足够大
   - 对齐到分形大小（16）
   - 负载均衡多核并行

---

**相关文档**：
- [Shape 和 Stride 定义](shape_and_stride.md)
- [Tile 操作接口](../03_tiling_partitioning/tile_operations.md)
- [返回目录](../README.md)
