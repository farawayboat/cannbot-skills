# LoadData 接口详解

## 总体作用

`LoadData` 接口用于执行 L1 Buffer 到 L0A/L0B Buffer 的数据搬运，是 Cube 核矩阵计算的输入准备接口。

## 函数原型

```cpp
template <typename DstTensor, typename SrcTensor>
__aicore__ inline void LoadData(
    const DstTensor& dst, 
    const SrcTensor& src
);
```

## 参数说明

| 参数 | 输入/输出 | 说明 |
|------|----------|------|
| `dst` | 输出 | 目标 Tensor（L0A/L0B） |
| `src` | 输入 | 源 Tensor（L1） |

## 约束说明

### Buffer 位置

| 源位置 | 目的位置 | 是否支持 | 说明 |
|--------|---------|---------|------|
| A1 | A2 | ✅ | 左矩阵输入 |
| B1 | B2 | ✅ | 右矩阵输入 |
| C1 | C2 | ❌ | 应使用 DataCopy |
| A1 | B2 | ❌ | 位置不匹配 |

### Layout 要求

| 源 Layout | 目标 Layout | 是否支持 | 说明 |
|----------|-----------|---------|------|
| NZ | NZ | ✅ | 格式保持 |
| ZN | ZN | ✅ | 格式保持 |
| NZ | ZN | ❌ | 不支持格式转换 |
| RowMajor | NZ | ❌ | 不支持（应使用 DataCopy） |

### 数据对齐

| Buffer | 起始地址对齐 | 数据长度对齐 |
|--------|------------|------------|
| L1 (A1/B1) | 32 字节 | 32 字节 |
| L0A (A2) | 512 字节 | 512 字节 |
| L0B (B2) | 512 字节 | 512 字节 |

## 基本用法

### 示例 1：A1 → A2

```cpp
using namespace AscendC;

// L1 Tensor
auto l1Layout = MakeNZLayout<half>(128, 64);
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);
LocalTensor<decltype(l1Trait)> a1Local;
// ... 假设 a1Local 已有数据

// L0A Tensor
auto l0Layout = MakeNZLayout<half>(128, 64);
auto l0Trait = MakeTensorTrait<half, TPosition::A2>(l0Layout);
LocalTensor<decltype(l0Trait)> a2Local;

// LoadData
LoadData(a2Local, a1Local);
// 数据从 L1 搬运到 L0A
```

### 示例 2：B1 → B2

```cpp
// L1 Tensor
auto l1Layout = MakeNZLayout<half>(64, 256);
auto l1Trait = MakeTensorTrait<half, TPosition::B1>(l1Layout);
LocalTensor<decltype(l1Trait)> b1Local;

// L0B Tensor
auto l0Layout = MakeNZLayout<half>(64, 256);
auto l0Trait = MakeTensorTrait<half, TPosition::B2>(l0Layout);
LocalTensor<decltype(l0Trait)> b2Local;

// LoadData
LoadData(b2Local, b1Local);
```

## 高级用法

### 示例 3：带 Tile 的 LoadData

```cpp
// L1 Tensor：512×256
auto l1Layout = MakeNZLayout<half>(512, 256);
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);
LocalTensor<decltype(l1Trait)> a1Local;

// L0A Tensor：128×64
auto l0Layout = MakeNZLayout<half>(128, 64);
auto l0Trait = MakeTensorTrait<half, TPosition::A2>(l0Layout);
LocalTensor<decltype(l0Trait)> a2Local;

// Tile 切分 L1
auto tile = MakeTile<128, 64>();
auto coord = MakeCoord(2, 3);
auto a1Tile = LocalTile(a1Local, tile, coord);

// LoadData Tile
LoadData(a2Local, a1Tile);
```

### 示例 4：双缓冲

```cpp
// 双缓冲：2 个 L0A buffer
LocalTensor<decltype(l0Trait)> a2BufferA, a2BufferB;

// Tile 切分 L1
auto tile = MakeTile<128, 64>();

for (size_t i = 0; i < NUM_TILES; i++) {
    auto coord = MakeCoord(i, 0);
    auto a1Tile = LocalTile(a1Local, tile, coord);
    
    if (i % 2 == 0) {
        LoadData(a2BufferA, a1Tile);
        // 使用 a2BufferB 计算
    } else {
        LoadData(a2BufferB, a1Tile);
        // 使用 a2BufferA 计算
    }
}
```

## 性能优化

### 1. 充分利用 L0 容量

```cpp
// ✅ 推荐：充分利用 64KB
auto l0Layout = MakeNZLayout<half>(128, 256);  // 128×256×2 = 64KB

// ❌ 不推荐：浪费空间
auto l0Layout = MakeNZLayout<half>(64, 64);    // 64×64×2 = 8KB
```

### 2. 双缓冲并行

```cpp
// ✅ 推荐：双缓冲
LocalTensor<decltype(l0Trait)> bufferA, bufferB;

// Pipeline：搬运和计算并行
// Iter 1: LoadData bufferA
// Iter 2: Mmad(bufferA), LoadData bufferB
// Iter 3: Mmad(bufferB), LoadData bufferA
```

## 常见错误

### 错误 1：Layout 不匹配

```cpp
// ❌ 错误：L1 和 L0 Layout 不一致
auto l1Layout = MakeNZLayout<half>(128, 64);
auto l0Layout = MakeZNLayout<half>(128, 64);  // NZ vs ZN
LoadData(a2Local, a1Local);  // 运行时错误！

// ✅ 正确：Layout 一致
auto l1Layout = MakeNZLayout<half>(128, 64);
auto l0Layout = MakeNZLayout<half>(128, 64);
```

### 错误 2：Buffer 位置错误

```cpp
// ❌ 错误：源和目标位置不匹配
auto srcTrait = MakeTensorTrait<half, TPosition::A1>(layout);
auto dstTrait = MakeTensorTrait<half, TPosition::B2>(layout);  // A1→B2
LoadData(dstTensor, srcTensor);  // 错误！

// ✅ 正确：A1→A2, B1→B2
auto srcTrait = MakeTensorTrait<half, TPosition::A1>(layout);
auto dstTrait = MakeTensorTrait<half, TPosition::A2>(layout);  // A1→A2
```

---

**相关文档**：
- [L1→L0 搬运总览](l12l0_overview.md)
- [L0A/L0B Buffer](l0a_l0b_buffers.md)
- [返回目录](../README.md)
