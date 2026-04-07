# L0A/L0B Buffer 详解

## 总体作用

L0A 和 L0B Buffer 是 Cube 核专用的输入缓冲区，分别用于存储矩阵乘法的左矩阵（A）和右矩阵（B），容量各为 64KB，访问延迟极低（~1 cycle）。

## Buffer 特性

### L0A Buffer

| 属性 | 值 |
|-----|---|
| **容量** | 64KB |
| **位置** | `TPosition::A2` |
| **延迟** | ~1 cycle |
| **对齐** | 512 字节 |
| **用途** | Cube 核左矩阵输入 |
| **Layout** | **必须 NZ 分形** |
| **访问** | Cube 核硬件自动管理 |

### L0B Buffer

| 属性 | 值 |
|-----|---|
| **容量** | 64KB |
| **位置** | `TPosition::B2` |
| **延迟** | ~1 cycle |
| **对齐** | 512 字节 |
| **用途** | Cube 核右矩阵输入 |
| **Layout** | NZ 或 ZN 分形 |
| **访问** | Cube 核硬件自动管理 |

## 容量规划

### half 类型（2 字节）

```cpp
// L0A/L0B 容量：64KB = 65536 字节
// 最大元素数：65536 / 2 = 32768 元素

// ✅ 合理尺寸
// 128×256 = 32768 ✅（刚好 64KB）
// 256×128 = 32768 ✅

// ❌ 超出容量
// 256×256 = 65536 ❌（需要 128KB）
```

### float 类型（4 字节）

```cpp
// 最大元素数：65536 / 4 = 16384 元素

// ✅ 合理尺寸
// 128×128 = 16384 ✅（刚好 64KB）

// ❌ 超出容量
// 256×128 = 32768 ❌（需要 128KB）
```

## Layout 要求

### L0A：必须 NZ Layout

```cpp
// ✅ 正确：L0A 使用 NZ
auto l0aLayout = MakeNZLayout<half>(128, 256);
auto l0aTrait = MakeTensorTrait<half, TPosition::A2>(l0aLayout);
LocalTensor<decltype(l0aTrait)> a2Local;

// ❌ 错误：L0A 使用 RowMajor
auto l0aLayout = MakeRowMajorLayout<half>(128, 256);  // 编译错误！
```

### L0B：NZ 或 ZN Layout

```cpp
// ✅ 正确：L0B 使用 NZ（标准 matmul）
auto l0bLayout = MakeNZLayout<half>(64, 256);
auto l0bTrait = MakeTensorTrait<half, TPosition::B2>(l0bLayout);

// ✅ 正确：L0B 使用 ZN（转置场景）
auto l0bLayout = MakeZNLayout<half>(64, 256);
auto l0bTrait = MakeTensorTrait<half, TPosition::B2>(l0bLayout);

// ❌ 错误：L0B 使用 RowMajor
auto l0bLayout = MakeRowMajorLayout<half>(64, 256);  // 编译错误！
```

## 使用示例

### 示例 1：matmul 输入准备

```cpp
using namespace AscendC;

// 矩阵尺寸：A(128×64), B(64×256)
// L0A: 128×64×2 = 16KB << 64KB ✅
// L0B: 64×256×2 = 32KB << 64KB ✅

// L0A Tensor
auto l0aLayout = MakeNZLayout<half>(128, 64);
auto l0aTrait = MakeTensorTrait<half, TPosition::A2>(l0aLayout);
LocalTensor<decltype(l0aTrait)> a2Local;

// L0B Tensor
auto l0bLayout = MakeNZLayout<half>(64, 256);
auto l0bTrait = MakeTensorTrait<half, TPosition::B2>(l0bLayout);
LocalTensor<decltype(l0bTrait)> b2Local;

// LoadData from L1
LoadData(a2Local, a1Local);
LoadData(b2Local, b1Local);

// 准备完毕，可以执行 Mmad
```

### 示例 2：双缓冲

```cpp
// 双缓冲：2 个 L0A buffer, 2 个 L0B buffer
LocalTensor<decltype(l0aTrait)> a2BufferA, a2BufferB;
LocalTensor<decltype(l0bTrait)> b2BufferA, b2BufferB;

// Pipeline：
// Iter 1: LoadData a2BufferA, b2BufferA
// Iter 2: Mmad(a2BufferA, b2BufferA), LoadData a2BufferB, b2BufferB
// Iter 3: Mmad(a2BufferB, b2BufferB), LoadData a2BufferA, b2BufferA
```

### 示例 3：大矩阵分块

```cpp
// 大矩阵：A(512×256), B(256×512)
// Tile 尺寸：128×64, 64×256

// L0A：128×64×2 = 16KB
auto l0aLayout = MakeNZLayout<half>(128, 64);
auto l0aTrait = MakeTensorTrait<half, TPosition::A2>(l0aLayout);
LocalTensor<decltype(l0aTrait)> a2Local;

// L0B：64×256×2 = 32KB
auto l0bLayout = MakeNZLayout<half>(64, 256);
auto l0bTrait = MakeTensorTrait<half, TPosition::B2>(l0bLayout);
LocalTensor<decltype(l0bTrait)> b2Local;

// 分块处理
for (size_t i = 0; i < 4; i++) {
    for (size_t j = 0; j < 4; j++) {
        for (size_t k = 0; k < 4; k++) {
            // 切分 Tile
            auto a1Tile = LocalTile(a1Local, tileA, MakeCoord(i, k));
            auto b1Tile = LocalTile(b1Local, tileB, MakeCoord(k, j));
            
            // LoadData
            LoadData(a2Local, a1Tile);
            LoadData(b2Local, b1Tile);
            
            // Mmad
            Mmad(cL0C, a2Local, b2Local);
        }
    }
}
```

## 性能优化

### 1. 最大化利用 L0 容量

```cpp
// ✅ 推荐：充分利用 64KB
// 目标：接近 64KB
auto l0aLayout = MakeNZLayout<half>(128, 256);  // 64KB ✅

// ❌ 不推荐：浪费空间
auto l0aLayout = MakeNZLayout<half>(64, 64);    // 8KB（太小）
```

### 2. 双缓冲提高并行度

```cpp
// ✅ 推荐：双缓冲
LocalTensor<decltype(l0aTrait)> a2Buffer[2];

// 搬运和计算并行
for (int i = 0; i < N; i++) {
    int cur = i % 2;
    int next = (i + 1) % 2;
    
    LoadData(a2Buffer[next], a1Tile[i+1]);
    Mmad(cL0C, a2Buffer[cur], b2Local);
}
```

### 3. 对齐到分形大小

```cpp
// ✅ 推荐：对齐到 16
auto l0aLayout = MakeNZLayout<half>(128, 64);  // 128/16=8 ✅

// ❌ 不推荐：未对齐
auto l0aLayout = MakeNZLayout<half>(120, 60);  // 120/16=7.5 ❌
```

## 常见错误

### 错误 1：超出容量

```cpp
// ❌ 错误：L0A 容量不足
auto l0aLayout = MakeNZLayout<half>(256, 256);  // 256×256×2 = 128KB > 64KB

// ✅ 正确：适配容量
auto l0aLayout = MakeNZLayout<half>(128, 256);  // 128×256×2 = 64KB
```

### 错误 2：Layout 错误

```cpp
// ❌ 错误：L0A 使用 RowMajor
auto l0aLayout = MakeRowMajorLayout<half>(128, 64);

// ✅ 正确：L0A 使用 NZ
auto l0aLayout = MakeNZLayout<half>(128, 64);
```

---

**相关文档**：
- [LoadData 接口详解](load_data.md)
- [NPU 存储层次](../01_fundamentals/memory_hierarchy.md)
- [返回目录](../README.md)
