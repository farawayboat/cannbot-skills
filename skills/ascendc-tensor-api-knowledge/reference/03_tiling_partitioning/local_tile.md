# LocalTile 切分接口

## 总体作用

`LocalTile` 接口专用于 LocalTensor 的 Tile 切分，返回 Local Tensor 的子视图，用于 Local Buffer（L1/L0）的分块处理。

## 函数原型

```cpp
template <typename TensorType, typename TileType, typename... CoordTypes>
__aicore__ inline auto LocalTile(
    const TensorType& tensor, 
    const TileType& tile,
    const CoordTypes&... coords
);
```

## 参数说明

| 参数 | 类型 | 说明 |
|------|------|------|
| `tensor` | `LocalTensor` | 源 LocalTensor |
| `tile` | `Tile` | Tile 对象 |
| `coords...` | `Coord` | Tile 坐标 |

## 使用场景

- ✅ L1 Buffer 的分块处理
- ✅ L0 Buffer 的子块访问
- ✅ 双缓冲切换

## 基本用法

### 示例：L1 Tensor Tile 切分

```cpp
using namespace AscendC;

// L1 Tensor：512×256
auto l1Layout = MakeNZLayout<half>(512, 256);
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);
LocalTensor<decltype(l1Trait)> l1Tensor;

// Tile：128×64
auto tile = MakeTile<128, 64>();
auto coord = MakeCoord(1, 2);

// 获取 Tile 视图
auto l1Tile = LocalTile(l1Tensor, tile, coord);
// l1Tile: 128×64 的子视图
// 起始位置：(128, 128)
```

### 示例：双缓冲

```cpp
// L1 双缓冲：2 个 buffer
LocalTensor<decltype(l1Trait)> l1TensorA, l1TensorB;

// Tile 切分
auto tile = MakeTile<128, 64>();

// Buffer A
auto coordA = MakeCoord(0, 0);
auto l1TileA = LocalTile(l1TensorA, tile, coordA);

// Buffer B
auto coordB = MakeCoord(0, 0);
auto l1TileB = LocalTile(l1TensorB, tile, coordB);

// 流水线：
// Iter 1: 搬运到 l1TileA
// Iter 2: 处理 l1TileA, 同时搬运到 l1TileB
// Iter 3: 处理 l1TileB, 同时搬运到 l1TileA
```

## 性能优化

### 1. 复用 Tile 视图

```cpp
// ✅ 推荐：一次切分，多次使用
auto l1Tile = LocalTile(l1Tensor, tile, coord);
LoadData(l0Tensor, l1Tile);
Process(l0Tensor);

// ❌ 不推荐：重复切分
LoadData(l0Tensor, LocalTile(l1Tensor, tile, coord));
Process(l0Tensor);
```

---

**相关文档**：
- [Tile 操作接口](tile_operations.md)
- [返回目录](../README.md)
