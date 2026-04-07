# 张量切片高级用法

## 总体作用

张量切片（Tensor Slicing）用于从大张量中提取子张量，支持多维切片、步长切片等高级操作。

## 切片方法

### 1. Tile 切分（ZippedDivided）

```cpp
// 全局张量：1024×512
auto gmLayout = MakeRowMajorLayout<half>(1024, 512);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> gmTensor;

// Tile：128×64
auto tile = MakeTile<128, 64>();

// 切分出第 (2, 3) 个 tile
auto coord = MakeCoord(2, 3);
auto tileTensor = ZippedDivided(gmTensor, tile, coord);
// tileTensor: 128×64
```

### 2. LocalTile（Local Tensor）

```cpp
// L1 Tensor：512×256
auto l1Layout = MakeNZLayout<half>(512, 256);
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);
LocalTensor<decltype(l1Trait)> l1Tensor;

// Tile：128×64
auto tile = MakeTile<128, 64>();

// 切分
auto coord = MakeCoord(1, 2);
auto l1Tile = LocalTile(l1Tensor, tile, coord);
// l1Tile: 128×64
```

### 3. InnerPartition（内层切分）

```cpp
// NZ Layout: ((16, 8), (16, 4))
auto layout = MakeNZLayout<half>(128, 64);
auto trait = MakeTensorTrait<half, TPosition::A1>(layout);
LocalTensor<decltype(trait)> l1Tensor;

// 内层 Tile：16×16
auto tile = MakeTile<16, 16>();
auto coord = MakeCoord(2, 3);

// 内层切分
auto innerTile = InnerPartition(l1Tensor, tile, coord);
// innerTile: 16×16
```

## 完整示例

### 示例 1：多维切片

```cpp
// 3D 张量：256×128×64
auto gmLayout = MakeRowMajorLayout<half>(256, 128, 64);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> gmTensor;

// 3D Tile：64×64×32
auto tile = MakeTile<64, 64, 32>();

// 切分出第 (1, 2, 1) 个 tile
auto coord = MakeCoord(1, 2, 1);
auto tileTensor = ZippedDivided(gmTensor, tile, coord);
// tileTensor: 64×64×32
// 起始位置：(64, 128, 32)
```

### 示例 2：嵌套切片

```cpp
// 全局矩阵：1024×512
// 大 Tile：256×128
// 小 Tile：128×64

auto macroTile = MakeTile<256, 128>();
auto microTile = MakeTile<128, 64>();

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

## 性能建议

### 1. 避免重复切片

```cpp
// ✅ 推荐：缓存切片结果
auto tileTensor = ZippedDivided(gmTensor, tile, coord);
DataCopy(l1Tensor, tileTensor);
Process(l1Tensor);

// ❌ 不推荐：重复切片
DataCopy(l1Tensor, ZippedDivided(gmTensor, tile, coord));
Process(l1Tensor);
DataCopy(l1Tensor2, ZippedDivided(gmTensor, tile, coord));  // 重复
```

### 2. 对齐 Tile 边界

```cpp
// ✅ 推荐：Tile 尺寸对齐到 16
auto tile = MakeTile<128, 64>();  // 128%16=0, 64%16=0

// ❌ 不推荐：未对齐
auto tile = MakeTile<120, 60>();  // 120%16≠0
```

---

**相关文档**：
- [Tile 操作接口](../03_tiling_partitioning/tile_operations.md)
- [返回目录](../README.md)
