# FixPipe 接口详解

## 总体作用

`FixPipe` 接口用于将 L0C Buffer 的矩阵计算结果写回 Global Memory，支持自动格式转换（NZ → RowMajor）和可选的量化/反量化操作。

## 函数原型

```cpp
// 标准写回
template <typename DstTensor, typename SrcTensor>
__aicore__ inline void FixPipe(
    const DstTensor& dst, 
    const SrcTensor& src
);

// 量化写回
template <typename QuantParams, typename DstTensor, typename SrcTensor>
__aicore__ inline void FixPipe(
    const DstTensor& dst, 
    const SrcTensor& src
);
```

## 参数说明

| 参数 | 类型 | 说明 |
|------|------|------|
| `dst` | `GlobalTensor` | 目标 Tensor（GM） |
| `src` | `LocalTensor<CO1>` | 源 Tensor（L0C） |
| `QuantParams` | 量化参数（可选） | 量化/反量化配置 |

## 约束说明

### Buffer 位置

| Tensor | Buffer 位置 | 是否支持 |
|--------|-----------|---------|
| src (L0C) | `TPosition::CO1` | ✅ 必须 |
| dst (GM) | `TPosition::GM` | ✅ 必须 |

### Layout 转换

| 源 Layout | 目标 Layout | 是否支持 | 说明 |
|----------|-----------|---------|------|
| NZ | RowMajor | ✅ | 自动转换 |
| NZ | ND | ✅ | 自动转换 |
| NZ | NZ | ✅ | 保持格式 |
| NZ | ZN | ❌ | 不支持 |

### 数据对齐

| Buffer | 起始地址对齐 | 数据长度对齐 |
|--------|------------|------------|
| L0C (CO1) | 64 字节 | 64 字节 |
| Fixpipe Buffer | 128 字节 | 128 字节 |
| GM | 无要求 | 128 字节（推荐） |

### 单次搬运限制

```
Fixpipe Buffer 容量：~4KB
单次最大搬运：4KB / sizeof(Dtype)

例如：
- float: 4KB / 4 = 1024 元素
- half: 4KB / 2 = 2048 元素
- int8_t: 4KB / 1 = 4096 元素
```

## 基本用法

### 示例 1：标准写回（L0C → GM）

```cpp
using namespace AscendC;

// Mmad 完成，结果在 L0C
Mmad(cL0C, a2Local, b2Local);

// GM Tensor
auto gmLayout = MakeRowMajorLayout<float>(128, 256);
auto gmTrait = MakeTensorTrait<float, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> cGlobal;
cGlobal.SetGlobalBuffer((__gm__ float*)c_gm_addr);

// FixPipe：L0C → GM（NZ → RowMajor 自动转换）
FixPipe(cGlobal, cL0C);
```

### 示例 2：分块写回（大数据）

```cpp
// L0C: 128×256×4 = 128KB
// Fixpipe Buffer: 4KB
// 需要分块写回

constexpr size_t M = 128;
constexpr size_t N = 256;
constexpr size_t BLOCK_SIZE = 1024;  // 4KB / 4 = 1024 float

// 分块写回
for (size_t offset = 0; offset < M * N; offset += BLOCK_SIZE) {
    // 获取当前块
    auto l0cBlock = /* L0C 的子块 */;
    auto gmBlock = /* GM 的子块 */;
    
    // FixPipe
    FixPipe(gmBlock, l0cBlock);
}
```

### 示例 3：K 方向累加后写回

```cpp
// K 方向累加
Duplicate(cL0C, half(0), cL0C.GetSize());

for (size_t k = 0; k < 8; k++) {
    LoadData(a2Local, a1Tile[k]);
    LoadData(b2Local, b1Tile[k]);
    Mmad(cL0C, a2Local, b2Local);  // 累加
}

// 一次性写回
FixPipe(cGlobal, cL0C);
```

## 高级用法

### 示例 4：L0C 双缓冲

```cpp
// L0C 双缓冲：2 个 buffer
LocalTensor<decltype(l0cTrait)> cL0CBuffer[2];

for (size_t i = 0; i < NUM_TILES; i++) {
    int cur = i % 2;
    
    // 计算当前块
    Mmad(cL0CBuffer[cur], a2Local, b2Local);
    
    // 写回上一个块（并行）
    if (i > 0) {
        int prev = 1 - cur;
        FixPipe(cGlobal[i-1], cL0CBuffer[prev]);
    }
}

// 写回最后一个块
FixPipe(cGlobal[NUM_TILES-1], cL0CBuffer[(NUM_TILES-1) % 2]);
```

### 示例 5：量化写回

```cpp
// L0C: float（高精度）
// GM: int8_t（量化）

// GM Tensor
auto gmLayoutInt8 = MakeRowMajorLayout<int8_t>(128, 256);
auto gmTraitInt8 = MakeTensorTrait<int8_t, TPosition::GM>(gmLayoutInt8);
GlobalTensor<decltype(gmTraitInt8)> cGlobalInt8;
cGlobalInt8.SetGlobalBuffer((__gm__ int8_t*)c_gm_addr);

// Mmad
Mmad(cL0C, a2Local, b2Local);

// FixPipe with Quantization
struct QuantParams {
    float scale = 0.1f;
    int32_t offset = 0;
};

FixPipe<QuantParams>(cGlobalInt8, cL0C);
// float → int8 量化：int8 = float * scale + offset
```

## 性能优化

### 1. L0C 双缓冲（并行）

```cpp
// ✅ 推荐：L0C 双缓冲
LocalTensor<decltype(l0cTrait)> cL0CBuffer[2];

for (size_t i = 0; i < N; i++) {
    int cur = i % 2;
    
    Mmad(cL0CBuffer[cur], a2Local, b2Local);
    
    if (i > 0) {
        FixPipe(cGlobal[i-1], cL0CBuffer[1-cur]);  // 并行写回
    }
}
```

### 2. 分块写回（避免 Fixpipe Buffer 限制）

```cpp
// ✅ 推荐：分块写回
for (size_t block = 0; block < NUM_BLOCKS; block++) {
    FixPipe(cGlobalBlock[block], cL0CBlock[block]);
}
```

### 3. 量化减少传输量

```cpp
// ✅ 推荐：int8 量化
// 4 bytes (float) → 1 byte (int8)
// 传输量减少 75%

FixPipe<QuantParams>(cGlobalInt8, cL0C);
```

## 常见错误

### 错误 1：Fixpipe Buffer 容量超限

```cpp
// ❌ 错误：单次搬运 > 4KB
FixPipe(cGlobal, cL0C);  // 128KB >> 4KB

// ✅ 正确：分块写回
for (size_t block = 0; block < NUM_BLOCKS; block++) {
    FixPipe(cGlobalBlock[block], cL0CBlock[block]);
}
```

### 错误 2：数据类型不匹配

```cpp
// ❌ 错误：L0C float，GM half（未使用量化）
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
FixPipe(cGlobal, cL0C);  // 类型不匹配！

// ✅ 正确：类型一致
auto gmTrait = MakeTensorTrait<float, TPosition::GM>(gmLayout);  // float

// 或使用量化
FixPipe<QuantParams>(cGlobalHalf, cL0C);  // 量化
```

### 错误 3：未对齐

```cpp
// ❌ 错误：地址未对齐
__gm__ float* ptr = (__gm__ float*)0x1001;  // 未 128 字节对齐

// ✅ 正确：128 字节对齐
__gm__ float* ptr = (__gm__ float*)0x10000;  // 对齐
```

## 总结

### 核心要点

1. **FixPipe 功能**：L0C → GM 写回
2. **格式转换**：NZ → RowMajor 自动
3. **分块限制**：单次 ≤ 4KB
4. **量化支持**：float → int8/half

### 性能建议

- ✅ L0C 双缓冲（并行）
- ✅ 分块写回（避免限制）
- ✅ 量化（减少传输）
- ✅ 地址对齐（提高性能）

---

**相关文档**：
- [L0C→GM 总览](l0c2gm_overview.md)
- [量化功能](quantization.md)
- [返回目录](../README.md)
