# L0C Buffer 详解

## 总体作用

L0C Buffer 是 Cube 核的输出缓冲区，用于存储矩阵乘加的结果，支持累加操作和双缓冲，容量为 64KB×2（双缓冲）。

## Buffer 特性

| 属性 | 值 |
|-----|---|
| **容量** | 64KB × 2（双缓冲）= 128KB |
| **位置** | `TPosition::CO1` |
| **延迟** | ~1 cycle |
| **对齐** | 64 字节 |
| **用途** | Cube 核输出缓冲区 |
| **Layout** | NZ 分形格式（自动生成） |
| **数据类型** | 通常为 float（累加高精度） |
| **访问** | Cube 核硬件自动管理 |

## 容量规划

### float 类型（4 字节，累加精度）

```cpp
// L0C 容量：64KB（单缓冲）= 65536 字节
// 最大元素数：65536 / 4 = 16384 元素

// ✅ 合理尺寸
// 128×128 = 16384 ✅（刚好 64KB）
// 64×256 = 16384 ✅
// 256×64 = 16384 ✅

// ❌ 超出容量
// 256×128 = 32768 ❌（需要 128KB）
```

### half 类型（2 字节，低精度）

```cpp
// 最大元素数：65536 / 2 = 32768 元素

// ✅ 合理尺寸
// 128×256 = 32768 ✅（刚好 64KB）
// 256×128 = 32768 ✅

// ❌ 超出容量
// 256×256 = 65536 ❌（需要 128KB）
```

## Layout 要求

### 自动 NZ Layout

L0C 的 Layout 由 Mmad 自动生成，通常是 NZ 分形格式。

```cpp
// ✅ 正确：L0C 使用 NZ Layout
auto l0cLayout = MakeNZLayout<float>(128, 256);
auto l0cTrait = MakeTensorTrait<float, TPosition::CO1>(l0cLayout);
LocalTensor<decltype(l0cTrait)> cL0C;

// Mmad 后，cL0C 自动包含 NZ 格式的结果
Mmad(cL0C, a2Local, b2Local);
```

### 累加精度

```cpp
// ✅ 推荐：使用 float 累加（高精度）
// 输入：half，输出：float
auto l0aLayout = MakeNZLayout<half>(128, 64);
auto l0cLayout = MakeNZLayout<float>(128, 256);  // float 输出

// ❌ 不推荐：使用 half 累加（低精度）
auto l0cLayout = MakeNZLayout<half>(128, 256);  // half 输出，精度差
```

## 使用示例

### 示例 1：基本 L0C 使用

```cpp
using namespace AscendC;

// 矩阵尺寸：A(128×64), B(64×256), C(128×256)
constexpr size_t M = 128;
constexpr size_t K = 64;
constexpr size_t N = 256;

// L0C Tensor
auto l0cLayout = MakeNZLayout<float>(M, N);
auto l0cTrait = MakeTensorTrait<float, TPosition::CO1>(l0cLayout);
LocalTensor<decltype(l0cTrait)> cL0C;

// 初始化 L0C 为 0
Duplicate(cL0C, half(0), cL0C.GetSize());

// Mmad
LoadData(a2Local, a1Local);
LoadData(b2Local, b1Local);
Mmad(cL0C, a2Local, b2Local);

// FixPipe 写回
FixPipe(cGlobal, cL0C);
```

### 示例 2：L0C 累加

```cpp
// L0C Tensor
auto l0cLayout = MakeNZLayout<float>(128, 256);
auto l0cTrait = MakeTensorTrait<float, TPosition::CO1>(l0cLayout);
LocalTensor<decltype(l0cTrait)> cL0C;

// 初始化 L0C 为 0
Duplicate(cL0C, half(0), cL0C.GetSize());

// K 方向累加
for (size_t k = 0; k < 8; k++) {
    LoadData(a2Local, a1Tile[k]);
    LoadData(b2Local, b1Tile[k]);
    Mmad(cL0C, a2Local, b2Local);  // 累加到 cL0C
}

// 写回最终结果
FixPipe(cGlobal, cL0C);
```

### 示例 3：L0C 双缓冲

```cpp
// L0C 双缓冲：2 个 buffer
LocalTensor<decltype(l0cTrait)> cL0CBuffer[2];

// Pipeline：计算和写回并行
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

## L0C 操作接口

### 1. Duplicate（初始化）

```cpp
template <typename T, typename TensorType>
__aicore__ inline void Duplicate(
    const TensorType& dst, 
    const T& value, 
    const uint32_t count
);
```

**作用**：用指定值初始化 L0C

**示例**：
```cpp
// 初始化 L0C 为 0
Duplicate(cL0C, half(0), cL0C.GetSize());

// 初始化 L0C 为 1
Duplicate(cL0C, half(1), cL0C.GetSize());
```

### 2. FixPipe（写回）

```cpp
template <typename DstTensor, typename SrcTensor>
__aicore__ inline void FixPipe(
    const DstTensor& dst, 
    const SrcTensor& src
);
```

**作用**：将 L0C 写回 GM

**示例**：
```cpp
// L0C → GM
FixPipe(cGlobal, cL0C);
```

## 性能优化

### 1. L0C 双缓冲

```cpp
// ✅ 推荐：L0C 双缓冲，计算和写回并行
LocalTensor<decltype(l0cTrait)> cL0CBuffer[2];

for (size_t i = 0; i < N; i++) {
    int cur = i % 2;
    
    Mmad(cL0CBuffer[cur], a2Local, b2Local);
    
    if (i > 0) {
        FixPipe(cGlobal[i-1], cL0CBuffer[1-cur]);  // 并行写回
    }
}
```

### 2. K 方向累加（减少写回）

```cpp
// ✅ 推荐：K 方向累加，只写回一次
Duplicate(cL0C, half(0), cL0C.GetSize());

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

### 3. 使用 float 累加（高精度）

```cpp
// ✅ 推荐：float 累加
auto l0cLayout = MakeNZLayout<float>(128, 256);  // float

// ❌ 不推荐：half 累加（精度差）
auto l0cLayout = MakeNZLayout<half>(128, 256);   // half
```

## 常见错误

### 错误 1：未初始化 L0C

```cpp
// ❌ 错误：L0C 未初始化
LocalTensor<decltype(l0cTrait)> cL0C;
Mmad(cL0C, a2Local, b2Local);  // L0C 初始值不确定

// ✅ 正确：初始化 L0C
Duplicate(cL0C, half(0), cL0C.GetSize());
Mmad(cL0C, a2Local, b2Local);
```

### 错误 2：L0C 容量超限

```cpp
// ❌ 错误：L0C 容量不足
auto l0cLayout = MakeNZLayout<float>(256, 256);  // 256×256×4 = 256KB > 64KB

// ✅ 正确：适配容量
auto l0cLayout = MakeNZLayout<float>(128, 256);  // 128×256×4 = 128KB（双缓冲）
```

### 错误 3：数据类型不匹配

```cpp
// ❌ 错误：L0C half，但 Mmad 输出 float
auto l0cLayout = MakeNZLayout<half>(128, 256);
// Mmad 默认输出 float，类型不匹配！

// ✅ 正确：L0C float
auto l0cLayout = MakeNZLayout<float>(128, 256);
```

## 总结

### 核心要点

1. **L0C 容量**：64KB×2（双缓冲）
2. **Layout**：NZ 分形（自动生成）
3. **数据类型**：推荐 float（累加精度）
4. **操作**：
   - `Duplicate`：初始化
   - `Mmad`：累加
   - `FixPipe`：写回

### 性能建议

- ✅ L0C 双缓冲（并行）
- ✅ K 方向累加（减少写回）
- ✅ 使用 float 累加（高精度）
- ✅ 初始化 L0C（避免脏数据）

---

**相关文档**：
- [Mmad 接口详解](mmad_interface.md)
- [FixPipe 接口](../07_data_movement_l0c2gm/fixpipe.md)
- [返回目录](../README.md)
