# InnerPartition 切分接口

## 总体作用

`InnerPartition` 接口用于层次化 Layout 的内层切分，保留外层结构，适用于 NZ/ZN 等分形 Layout 的内层分块操作。

## 函数原型

```cpp
template <typename TensorType, typename TileType, typename... CoordTypes>
__aicore__ inline auto InnerPartition(
    const TensorType& tensor, 
    const TileType& tile,
    const CoordTypes&... coords
);
```

## 参数说明

| 参数 | 类型 | 说明 |
|------|------|------|
| `tensor` | `LocalTensor` | 源 Tensor（通常是 LocalTensor） |
| `tile` | `Tile` | 内层 Tile 对象 |
| `coords...` | `Coord` | 内层坐标 |

## 使用场景

- ✅ 层次化 Layout（NZ/ZN）的内层切分
- ✅ 分形格式的小块处理
- ✅ L1 Buffer 的内层分块

## 基本用法

### 示例：NZ Layout 内层切分

```cpp
using namespace AscendC;

// L1 Tensor：NZ Layout (128×64)
auto l1Layout = MakeNZLayout<half>(128, 64);
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);
LocalTensor<decltype(l1Trait)> l1Tensor;

// NZ Layout: ((16, 8), (16, 4))
// 内层分块：16×16

// 内层 Tile：16×16
auto innerTile = MakeTile<16, 16>();
auto innerCoord = MakeCoord(2, 3);

// 切分内层
auto innerTensor = InnerPartition(l1Tensor, innerTile, innerCoord);
// innerTensor: 16×16 的内层分块
```

## 与 ZippedDivided 的区别

| 特性 | ZippedDivided | InnerPartition |
|-----|--------------|---------------|
| 切分层次 | 外层（整块） | 内层（分形内部） |
| 适用 Layout | 任意 | 层次化（NZ/ZN） |
| 保留结构 | 不保留 | 保留外层 |
| 典型用途 | 多核并行 | 分形处理 |

---

**相关文档**：
- [Tile 操作接口](tile_operations.md)
- [返回目录](../README.md)
