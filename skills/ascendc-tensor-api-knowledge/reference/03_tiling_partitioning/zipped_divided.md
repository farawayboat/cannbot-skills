# ZippedDivided 切分接口

## 总体作用

`ZippedDivided` 接口用于将 Global Tensor 按照 Tile 切分为子 Tensor，返回子 Tensor 的视图（不拷贝数据），是实现多核并行和数据分块的核心接口。

## 函数原型

```cpp
template <typename TensorType, typename TileType, typename... CoordTypes>
__aicore__ inline auto ZippedDivided(
    const TensorType& tensor, 
    const TileType& tile,
    const CoordTypes&... coords
);
```

## 参数说明

| 参数 | 类型 | 说明 |
|------|------|------|
| `tensor` | `GlobalTensor` | 源 Tensor（通常是 GlobalTensor） |
| `tile` | `Tile` | Tile 对象，定义分块尺寸 |
| `coords...` | `Coord` | Tile 坐标，定位具体的分块 |

## 返回值

返回子 Tensor 的视图（View），**不拷贝数据**，指向原 Tensor 的对应区域。

## 使用场景

- ✅ 多核并行：每个核处理不同的 Tile
- ✅ 分块计算：将大矩阵切分为小块适配 Buffer
- ✅ 数据局部性：Tile 在 Cache 中提高性能

## 基本用法

### 示例 1：2D 矩阵切分

```cpp
using namespace AscendC;

// 全局矩阵：1024×512
auto gmLayout = MakeRowMajorLayout<half>(1024, 512);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);

// Tile：128×64
auto tile = MakeTile<128, 64>();

// 切分出第 (2, 3) 个 tile
auto coord = MakeCoord(2, 3);
auto tileTensor = ZippedDivided(gmTensor, tile, coord);

// tileTensor 现在是 128×64 的子张量
// 起始位置：(2*128, 3*64) = (256, 192)
// 等价于 gmTensor[256:384, 192:256]
```

### 示例 2：3D 张量切分

```cpp
// 全局张量：256×128×64
auto gmLayout = MakeRowMajorLayout<half>(256, 128, 64);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);

// Tile：64×64×32
auto tile = MakeTile<64, 64, 32>();

// 切分出第 (1, 2, 1) 个 tile
auto coord = MakeCoord(1, 2, 1);
auto tileTensor = ZippedDivided(gmTensor, tile, coord);

// tileTensor: 64×64×32
// 起始位置：(64, 128, 32)
```

### 示例 3：matmul 多核切分

```cpp
// A 矩阵：1024×512
// B 矩阵：512×1024
// C 矩阵：1024×1024

// Tile 尺寸
auto tileA = MakeTile<128, 64>();
auto tileB = MakeTile<64, 256>();
auto tileC = MakeTile<128, 256>();

// 全局 Tensor
GlobalTensor<...> aGlobal, bGlobal, cGlobal;

// 当前核处理第 (tile_m, tile_n) 个输出 tile
size_t tile_m = 2;
size_t tile_n = 1;

// 切分 C 矩阵
auto coordC = MakeCoord(tile_m, tile_n);
auto cTile = ZippedDivided(cGlobal, tileC, coordC);

// K 方向循环累加
for (size_t tile_k = 0; tile_k < 8; tile_k++) {
    // 切分 A 和 B
    auto coordA = MakeCoord(tile_m, tile_k);
    auto aTile = ZippedDivided(aGlobal, tileA, coordA);
    
    auto coordB = MakeCoord(tile_k, tile_n);
    auto bTile = ZippedDivided(bGlobal, tileB, coordB);
    
    // 搬运到 L1
    DataCopy(a1Local, aTile);
    DataCopy(b1Local, bTile);
    
    // ... 计算并累加到 cTile
}
```

## 性能优化

### 1. 避免重复切分

```cpp
// ✅ 推荐：一次切分，多次使用
auto tileTensor = ZippedDivided(gmTensor, tile, coord);
DataCopy(l1Tensor, tileTensor);
Process(l1Tensor);

// ❌ 不推荐：重复切分（编译器可能优化，但不如显式缓存）
DataCopy(l1Tensor, ZippedDivided(gmTensor, tile, coord));
Process(l1Tensor);
DataCopy(l1Tensor2, ZippedDivided(gmTensor, tile, coord));  // 重复
```

### 2. Tile 对齐

```cpp
// ✅ 推荐：Tile 尺寸对齐到 16
auto tile = MakeTile<128, 64>();  // 128/16=8, 64/16=4 ✅

// ❌ 不推荐：未对齐
auto tile = MakeTile<120, 60>();  // 120/16=7.5 ❌
```

## 常见错误

### 错误 1：坐标越界

```cpp
// ❌ 错误
auto coord = MakeCoord(10, 10);  // 超出范围（假设只有 8×8 个 tile）
auto tileTensor = ZippedDivided(gmTensor, tile, coord);  // 越界！

// ✅ 正确
if (tile_m < NUM_M && tile_n < NUM_N) {
    auto coord = MakeCoord(tile_m, tile_n);
    auto tileTensor = ZippedDivided(gmTensor, tile, coord);
}
```

### 错误 2：Tile 尺寸不匹配

```cpp
// ❌ 错误：Tile 尺寸与 Layout 不兼容
auto gmLayout = MakeRowMajorLayout<half>(1024, 512);
auto tile = MakeTile<100, 100>();  // 1024/100 = 10.24（不是整数）

// ✅ 正确
auto tile = MakeTile<128, 64>();  // 1024/128=8, 512/64=8
```

## 总结

**ZippedDivided** 是实现多核并行和分块计算的核心接口：
- 高效：零拷贝，返回视图
- 灵活：支持任意维度和尺寸
- 类型安全：编译期检查类型和维度

---

**相关文档**：
- [Tile 操作接口](tile_operations.md)
- [返回目录](../README.md)
