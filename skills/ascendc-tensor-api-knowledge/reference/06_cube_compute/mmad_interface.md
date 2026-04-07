# Mmad 接口详解

## 总体作用

`Mmad`（Matrix Multiply and Add）是 Cube 核的核心计算接口，用于执行高效的矩阵乘法和乘加运算，支持 Bias 和累加操作。

## 函数原型

```cpp
// 无 Bias
template <typename DstTensor, typename SrcATensor, typename SrcBTensor>
__aicore__ inline void Mmad(
    const DstTensor& dst, 
    const SrcATensor& srcA, 
    const SrcBTensor& srcB
);

// 带 Bias
template <typename DstTensor, typename SrcATensor, typename SrcBTensor, typename BiasTensor>
__aicore__ inline void Mmad(
    const DstTensor& dst, 
    const SrcATensor& srcA, 
    const SrcBTensor& srcB,
    const BiasTensor& bias
);
```

## 参数说明

| 参数 | 类型 | 说明 |
|------|------|------|
| `dst` | `LocalTensor<CO1>` | 目标 Tensor（L0C Buffer） |
| `srcA` | `LocalTensor<A2>` | 左矩阵（L0A Buffer） |
| `srcB` | `LocalTensor<B2>` | 右矩阵（L0B Buffer） |
| `bias` | `LocalTensor<C2>` | Bias（BiasTable，可选） |

## 计算公式

```
无 Bias:  dst = srcA × srcB
带 Bias:  dst = srcA × srcB + bias
累加:     dst += srcA × srcB
累加+Bias: dst += srcA × srcB + bias
```

## 约束说明

### Buffer 位置

| Tensor | Buffer 位置 | 是否支持 |
|--------|-----------|---------|
| dst (L0C) | `TPosition::CO1` | ✅ 必须 |
| srcA (L0A) | `TPosition::A2` | ✅ 必须 |
| srcB (L0B) | `TPosition::B2` | ✅ 必须 |
| bias (BiasTable) | `TPosition::C2` | ⚠️ 可选 |

### Layout 要求

| Tensor | Layout 要求 | 说明 |
|--------|----------|------|
| srcA (L0A) | **NZ** | 必须 NZ 分形 |
| srcB (L0B) | NZ 或 ZN | NZ 或 ZN 分形 |
| dst (L0C) | NZ | 自动 NZ 分形 |
| bias | RowMajor | 连续向量 |

### 矩阵尺寸约束

```
srcA: M × K
srcB: K × N
dst:  M × N
bias: 1 × N (广播到 M×N)

约束：
- M % 16 == 0
- K % 16 == 0
- N % 16 == 0 (half) 或 N % 8 == 0 (float)
```

### 数据类型

| srcA/srcB | dst (L0C) | bias | 是否支持 |
|----------|----------|------|---------|
| half | float | half | ✅ 推荐 |
| half | float | float | ✅ |
| int8_t | int32_t | int32_t | ✅ |
| half | half | half | ⚠️ 精度低 |

## 基本用法

### 示例 1：矩阵乘法（无 Bias）

```cpp
using namespace AscendC;

// 矩阵尺寸：A(128×64), B(64×256), C(128×256)
constexpr size_t M = 128;
constexpr size_t K = 64;
constexpr size_t N = 256;

// L0A Tensor
auto l0aLayout = MakeNZLayout<half>(M, K);
auto l0aTrait = MakeTensorTrait<half, TPosition::A2>(l0aLayout);
LocalTensor<decltype(l0aTrait)> a2Local;

// L0B Tensor
auto l0bLayout = MakeNZLayout<half>(K, N);
auto l0bTrait = MakeTensorTrait<half, TPosition::B2>(l0bLayout);
LocalTensor<decltype(l0bTrait)> b2Local;

// L0C Tensor
auto l0cLayout = MakeNZLayout<float>(M, N);
auto l0cTrait = MakeTensorTrait<float, TPosition::CO1>(l0cLayout);
LocalTensor<decltype(l0cTrait)> cL0C;

// LoadData A 和 B
LoadData(a2Local, a1Local);
LoadData(b2Local, b1Local);

// Mmad: C = A × B
Mmad(cL0C, a2Local, b2Local);
```

### 示例 2：矩阵乘加（带 Bias）

```cpp
// Bias: 1×256
constexpr size_t N = 256;

// BiasTable Tensor
auto biasLayout = MakeRowMajorLayout<half>(1, N);
auto biasTrait = MakeTensorTrait<half, TPosition::C2>(biasLayout);
LocalTensor<decltype(biasTrait)> biasTable;

// Load Bias
DataCopy(biasTable, biasL1);

// Mmad with Bias: C = A × B + Bias
Mmad(cL0C, a2Local, b2Local, biasTable);
```

### 示例 3：K 方向累加

```cpp
// 大矩阵：A(1024×512), B(512×1024), C(1024×1024)
// Tile 尺寸：128×64, 64×256, 128×256

// 初始化 L0C 为 0
Duplicate(cL0C, half(0), cL0C.GetSize());

// K 方向累加
for (size_t k = 0; k < 8; k++) {
    // LoadData A 和 B 的第 k 个分块
    auto a1Tile = LocalTile(a1Local, tileA, MakeCoord(tile_m, k));
    auto b1Tile = LocalTile(b1Local, tileB, MakeCoord(k, tile_n));
    
    LoadData(a2Local, a1Tile);
    LoadData(b2Local, b1Tile);
    
    // 累加到 L0C
    Mmad(cL0C, a2Local, b2Local);
    // cL0C += A_k × B_k
}

// 写回结果
FixPipe(cGlobal, cL0C);
```

## 高级用法

### 示例 4：双缓冲 Mmad

```cpp
// L0A/L0B 双缓冲
LocalTensor<decltype(l0aTrait)> a2Buffer[2];
LocalTensor<decltype(l0bTrait)> b2Buffer[2];

// L0C
LocalTensor<decltype(l0cTrait)> cL0C;

// Pipeline：搬运和计算并行
for (size_t i = 0; i < NUM_TILES; i++) {
    int cur = i % 2;
    int next = (i + 1) % 2;
    
    // 搬运下一块
    if (i + 1 < NUM_TILES) {
        LoadData(a2Buffer[next], a1Tile[i+1]);
        LoadData(b2Buffer[next], b1Tile[i+1]);
    }
    
    // 计算当前块
    Mmad(cL0C, a2Buffer[cur], b2Buffer[cur]);
}

FixPipe(cGlobal, cL0C);
```

### 示例 5：带 Bias 的累加

```cpp
// 初始化 L0C 为 0
Duplicate(cL0C, half(0), cL0C.GetSize());

// 第一次 Mmad（带 Bias）
LoadData(a2Local, a1Tile[0]);
LoadData(b2Local, b1Tile[0]);
Mmad(cL0C, a2Local, b2Local, biasTable);  // cL0C = A0×B0 + Bias

// 后续累加（不带 Bias）
for (size_t k = 1; k < NUM_K_TILES; k++) {
    LoadData(a2Local, a1Tile[k]);
    LoadData(b2Local, b1Tile[k]);
    Mmad(cL0C, a2Local, b2Local);  // cL0C += Ak×Bk
}

FixPipe(cGlobal, cL0C);
```

## 性能优化

### 1. K 方向累加（减少写回次数）

```cpp
// ✅ 推荐：K 方向累加，只写回一次
for (size_t k = 0; k < 8; k++) {
    LoadData(a2Local, a1Tile[k]);
    LoadData(b2Local, b1Tile[k]);
    Mmad(cL0C, a2Local, b2Local);  // 累加
}
FixPipe(cGlobal, cL0C);  // 只写回 1 次

// ❌ 不推荐：每次都写回
for (size_t k = 0; k < 8; k++) {
    LoadData(a2Local, a1Tile[k]);
    LoadData(b2Local, b1Tile[k]);
    Mmad(cL0CTemp, a2Local, b2Local);
    FixPipe(cGlobal[k], cL0CTemp);  // 写回 8 次
}
```

### 2. 双缓冲并行

```cpp
// ✅ 推荐：搬运和计算并行
LocalTensor<...> a2Buffer[2], b2Buffer[2];

for (size_t i = 0; i < N; i++) {
    int cur = i % 2;
    int next = (i + 1) % 2;
    
    // 并行：搬运下一块 + 计算当前块
    LoadData(a2Buffer[next], a1Tile[i+1]);
    LoadData(b2Buffer[next], b1Tile[i+1]);
    Mmad(cL0C, a2Buffer[cur], b2Buffer[cur]);
}
```

### 3. L0C 双缓冲

```cpp
// ✅ 推荐：L0C 双缓冲，计算和写回并行
LocalTensor<decltype(l0cTrait)> cL0CBuffer[2];

for (size_t i = 0; i < N; i++) {
    int cur = i % 2;
    
    Mmad(cL0CBuffer[cur], a2Local, b2Local);
    
    if (i > 0) {
        FixPipe(cGlobal[i-1], cL0CBuffer[1-cur]);  // 写回上一个结果
    }
}
```

## 常见错误

### 错误 1：矩阵尺寸不对齐

```cpp
// ❌ 错误：M, K, N 不是 16 的倍数
auto l0aLayout = MakeNZLayout<half>(120, 60);  // 120%16≠0
auto l0bLayout = MakeNZLayout<half>(60, 200);  // 60%16≠0

// ✅ 正确：对齐到 16
auto l0aLayout = MakeNZLayout<half>(128, 64);  // 128%16=0
auto l0bLayout = MakeNZLayout<half>(64, 256);  // 64%16=0
```

### 错误 2：Layout 不匹配

```cpp
// ❌ 错误：L0A 使用 RowMajor
auto l0aLayout = MakeRowMajorLayout<half>(128, 64);
Mmad(cL0C, a2Local, b2Local);  // 运行时错误！

// ✅ 正确：L0A 使用 NZ
auto l0aLayout = MakeNZLayout<half>(128, 64);
```

### 错误 3：未初始化 L0C

```cpp
// ❌ 错误：L0C 未初始化，累加结果错误
Mmad(cL0C, a2Local, b2Local);  // L0C 初始值不确定
Mmad(cL0C, a2Local2, b2Local2);  // 累加错误

// ✅ 正确：初始化 L0C
Duplicate(cL0C, half(0), cL0C.GetSize());  // 初始化为 0
Mmad(cL0C, a2Local, b2Local);
Mmad(cL0C, a2Local2, b2Local2);  // 正确累加
```

### 错误 4：Bias 长度不匹配

```cpp
// ❌ 错误：Bias 长度 != N
auto biasLayout = MakeRowMajorLayout<half>(1, 128);  // 128 != 256
Mmad(cL0C, a2Local, b2Local, biasTable);  // 错误！

// ✅ 正确：Bias 长度 = N
auto biasLayout = MakeRowMajorLayout<half>(1, 256);  // 256 == N
```

## 总结

### 核心要点

1. **Mmad 功能**：矩阵乘法 + Bias + 累加
2. **Buffer 要求**：
   - L0A（NZ）× L0B（NZ/ZN） → L0C（NZ）
   - Bias（RowMajor）
3. **性能优化**：
   - K 方向累加（减少写回）
   - 双缓冲（并行）
   - L0C 双缓冲

### 计算公式

```
C = A × B + Bias
C += A × B
```

---

**相关文档**：
- [L0C Buffer 详解](l0c_buffer.md)
- [累加操作](accumulator.md)
- [返回目录](../README.md)
