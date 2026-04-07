# 累加操作（Accumulator）

## 总体作用

L0C Buffer 支持累加操作，可以将多次 Mmad 的结果累加到同一个 L0C Buffer，实现大矩阵的 K 方向切分计算，是矩阵乘法优化的核心技术。

## 累加原理

### 计算公式

```
大矩阵乘法：
C = A × B

切分为 K 方向的小块：
A = [A0, A1, ..., A7]  (M×K = M×(k0+k1+...+k7))
B = [B0; B1; ...; B7]  (K×N = (k0+k1+...+k7)×N)

累加计算：
C = A0×B0 + A1×B1 + ... + A7×B7

在 L0C 中：
L0C = 0
L0C += A0×B0
L0C += A1×B1
...
L0C += A7×B7
C = L0C
```

### 内存流程

```
初始：L0C = 0

Iter 0:
  L0A ← A0, L0B ← B0
  Mmad(L0C, L0A, L0B)  → L0C = A0×B0

Iter 1:
  L0A ← A1, L0B ← B1
  Mmad(L0C, L0A, L0B)  → L0C = A0×B0 + A1×B1

...

Iter 7:
  L0A ← A7, L0B ← B7
  Mmad(L0C, L0A, L0B)  → L0C = A0×B0 + ... + A7×B7

最终：C = L0C
```

## 使用示例

### 示例 1：基本 K 方向累加

```cpp
using namespace AscendC;

// 大矩阵：A(1024×512), B(512×1024), C(1024×1024)
// Tile 尺寸：128×64, 64×256, 128×256

constexpr size_t M_TILE = 128;
constexpr size_t K_TILE = 64;
constexpr size_t N_TILE = 256;
constexpr size_t NUM_K_TILES = 8;  // 512 / 64 = 8

// L0C Tensor
auto l0cLayout = MakeNZLayout<float>(M_TILE, N_TILE);
auto l0cTrait = MakeTensorTrait<float, TPosition::CO1>(l0cLayout);
LocalTensor<decltype(l0cTrait)> cL0C;

// Step 1: 初始化 L0C 为 0
Duplicate(cL0C, half(0), cL0C.GetSize());

// Step 2: K 方向累加
for (size_t k = 0; k < NUM_K_TILES; k++) {
    // LoadData A 和 B 的第 k 个分块
    auto coordA = MakeCoord(tile_m, k);
    auto a1Tile = LocalTile(a1Local, tileA, coordA);
    LoadData(a2Local, a1Tile);
    
    auto coordB = MakeCoord(k, tile_n);
    auto b1Tile = LocalTile(b1Local, tileB, coordB);
    LoadData(b2Local, b1Tile);
    
    // 累加到 L0C
    Mmad(cL0C, a2Local, b2Local);
    // cL0C += A_k × B_k
}

// Step 3: 写回结果
FixPipe(cGlobal, cL0C);
```

### 示例 2：带 Bias 的累加

```cpp
// C = A × B + Bias

// Step 1: 初始化 L0C 为 0
Duplicate(cL0C, half(0), cL0C.GetSize());

// Step 2: 第一次 Mmad（带 Bias）
LoadData(a2Local, a1Tile[0]);
LoadData(b2Local, b1Tile[0]);
Mmad(cL0C, a2Local, b2Local, biasTable);  // cL0C = A0×B0 + Bias

// Step 3: 后续累加（不带 Bias）
for (size_t k = 1; k < NUM_K_TILES; k++) {
    LoadData(a2Local, a1Tile[k]);
    LoadData(b2Local, b1Tile[k]);
    Mmad(cL0C, a2Local, b2Local);  // cL0C += Ak×Bk
}

// Step 4: 写回结果
FixPipe(cGlobal, cL0C);
```

### 示例 3：完整 matmul Tiling

```cpp
// 大矩阵：A(1024×512), B(512×1024), C(1024×1024)
// Tile 尺寸：128×64, 64×256, 128×256

constexpr size_t M_GLOBAL = 1024;
constexpr size_t K_GLOBAL = 512;
constexpr size_t N_GLOBAL = 1024;

constexpr size_t M_TILE = 128;
constexpr size_t K_TILE = 64;
constexpr size_t N_TILE = 256;

constexpr size_t NUM_M = M_GLOBAL / M_TILE;  // 8
constexpr size_t NUM_K = K_GLOBAL / K_TILE;  // 8
constexpr size_t NUM_N = N_GLOBAL / N_TILE;  // 4

// L0C Tensor
auto l0cLayout = MakeNZLayout<float>(M_TILE, N_TILE);
auto l0cTrait = MakeTensorTrait<float, TPosition::CO1>(l0cLayout);
LocalTensor<decltype(l0cTrait)> cL0C;

// 多核并行：处理不同的 (tile_m, tile_n)
size_t tile_m = GetBlockIdx() / NUM_N;
size_t tile_n = GetBlockIdx() % NUM_N;

// K 方向累加
Duplicate(cL0C, half(0), cL0C.GetSize());

for (size_t k = 0; k < NUM_K; k++) {
    // LoadData A(tile_m, k) and B(k, tile_n)
    auto coordA = MakeCoord(tile_m, k);
    auto a1Tile = LocalTile(a1Local, tileA, coordA);
    LoadData(a2Local, a1Tile);
    
    auto coordB = MakeCoord(k, tile_n);
    auto b1Tile = LocalTile(b1Local, tileB, coordB);
    LoadData(b2Local, b1Tile);
    
    // Mmad
    Mmad(cL0C, a2Local, b2Local);
}

// FixPipe
auto coordC = MakeCoord(tile_m, tile_n);
auto cTile = ZippedDivided(cGlobal, tileC, coordC);
FixPipe(cTile, cL0C);
```

## 性能优化

### 1. K 方向累加（减少写回）

```cpp
// ✅ 推荐：K 方向累加，只写回一次
Duplicate(cL0C, half(0), cL0C.GetSize());

for (size_t k = 0; k < 8; k++) {
    LoadData(a2Local, a1Tile[k]);
    LoadData(b2Local, b1Tile[k]);
    Mmad(cL0C, a2Local, b2Local);  // 累加
}

FixPipe(cGlobal, cL0C);  // 只写回 1 次

// 性能提升：
// - 减少 7 次 FixPipe（8次 → 1次）
// - FixPipe 是高延迟操作
// - 显著提高性能
```

### 2. L0C 双缓冲 + 累加

```cpp
// L0C 双缓冲
LocalTensor<decltype(l0cTrait)> cL0CBuffer[2];

for (size_t i = 0; i < NUM_TILES; i++) {
    int cur = i % 2;
    
    // 初始化
    Duplicate(cL0CBuffer[cur], half(0), cL0CBuffer[cur].GetSize());
    
    // K 方向累加
    for (size_t k = 0; k < NUM_K; k++) {
        LoadData(a2Local, a1Tile[i][k]);
        LoadData(b2Local, b1Tile[i][k]);
        Mmad(cL0CBuffer[cur], a2Local, b2Local);
    }
    
    // 写回上一个结果（并行）
    if (i > 0) {
        int prev = (i - 1) % 2;
        FixPipe(cGlobal[i-1], cL0CBuffer[prev]);
    }
}

// 写回最后一个结果
FixPipe(cGlobal[NUM_TILES-1], cL0CBuffer[(NUM_TILES-1) % 2]);
```

## 常见错误

### 错误 1：未初始化 L0C

```cpp
// ❌ 错误：L0C 未初始化，累加结果错误
for (size_t k = 0; k < 8; k++) {
    Mmad(cL0C, a2Local, b2Local);  // L0C 初始值不确定
}

// ✅ 正确：初始化 L0C 为 0
Duplicate(cL0C, half(0), cL0C.GetSize());
for (size_t k = 0; k < 8; k++) {
    Mmad(cL0C, a2Local, b2Local);  // 正确累加
}
```

### 错误 2：Bias 重复累加

```cpp
// ❌ 错误：每次 Mmad 都带 Bias
for (size_t k = 0; k < 8; k++) {
    Mmad(cL0C, a2Local, b2Local, biasTable);  // Bias 累加 8 次！
}
// 结果：C = A×B + 8×Bias（错误）

// ✅ 正确：只在第一次加 Bias
Mmad(cL0C, a2Local, b2Local, biasTable);  // 第一次：cL0C = A0×B0 + Bias
for (size_t k = 1; k < 8; k++) {
    Mmad(cL0C, a2Local, b2Local);  // 后续：cL0C += Ak×Bk
}
// 结果：C = A×B + Bias（正确）
```

### 错误 3：L0C 容量不足

```cpp
// ❌ 错误：L0C 容量不足
auto l0cLayout = MakeNZLayout<float>(256, 256);  // 256×256×4 = 256KB > 64KB

// ✅ 正确：适配容量
auto l0cLayout = MakeNZLayout<float>(128, 256);  // 128×256×4 = 128KB（双缓冲）
```

## 总结

### 核心要点

1. **累加原理**：L0C += A×B
2. **K 方向切分**：减少写回次数
3. **初始化**：`Duplicate(cL0C, 0, ...)`
4. **Bias 处理**：只在第一次加 Bias

### 性能提升

- ✅ K 方向累加（减少 87.5% 写回）
- ✅ L0C 双缓冲（并行）
- ✅ 使用 float 累加（高精度）

---

**相关文档**：
- [Mmad 接口详解](mmad_interface.md)
- [L0C Buffer 详解](l0c_buffer.md)
- [返回目录](../README.md)
