# 阶段 6：L0C 到 Global Memory 写回

## 总体作用

L0C 到 GM 写回是 Cube 核计算的最后阶段，将 L0C Buffer 中的矩阵计算结果搬运回 Global Memory，完成整个矩阵乘法流程。支持格式转换（NZ → RowMajor）和量化/反量化操作。

**核心任务**：
- 将 L0C Buffer 的结果写回 GM
- 自动格式转换（NZ → RowMajor/ND）
- 可选：量化/反量化操作
- 确保数据完整性和正确性

## 数据流动路径

```
L0C Buffer (CO1)
    ↓ FixPipe
Global Memory (GM)
```

## 关键概念

### 1. FixPipe 接口

- **作用**：L0C → GM 的专用搬运接口
- **支持**：格式转换、量化、反量化
- **单次搬运限制**：4KB（通过 Fixpipe Buffer 中转）
- **数据类型转换**：half ↔ float, int8 ↔ float 等

### 2. 格式转换

```
L0C (NZ 分形)  →  GM (RowMajor)

例如：
L0C: Shape ((16, 8), (16, 16))  [NZ 分形]
      ↓ FixPipe
GM:  Shape ((1, 128), (1, 256)) [RowMajor]
```

### 3. Fixpipe Buffer

- **容量**：~4KB/次
- **作用**：L0C → GM 的中转站
- **位置**：`TPosition::C2PIPE2GM`
- **对齐**：128 字节

## 可用接口

### 1. FixPipe（标准写回）

**作用**：将 L0C 结果写回 GM，自动格式转换

**使用场景**：
- L0C → GM
- NZ → RowMajor/ND
- 标准 matmul 输出

**详细文档**：[FixPipe 接口详解](fixpipe.md)

### 2. FixPipe with Quantization（量化写回）

**作用**：写回时执行量化操作（float → int8/half）

**使用场景**：
- 量化推理
- 降低存储和传输开销
- INT8 加速

**详细文档**：[量化功能](quantization.md)

## 开发流程

### 标准流程

```cpp
// Step 1: Mmad 计算完成，结果在 L0C
Mmad(cL0C, a2Local, b2Local);

// Step 2: 构造 GM Tensor
auto gmLayoutC = MakeRowMajorLayout<float>(128, 256);
auto gmTraitC = MakeTensorTrait<float, TPosition::GM>(gmLayoutC);
GlobalTensor<decltype(gmTraitC)> cGlobal;
cGlobal.SetGlobalBuffer((__gm__ float*)c_gm_addr);

// Step 3: FixPipe 写回
FixPipe(cGlobal, cL0C);
// 自动转换：NZ → RowMajor
```

### 带分块的流程

```cpp
// 大矩阵：C(1024×1024)，分块 128×256

// K 方向累加
Duplicate(cL0C, half(0), cL0C.GetSize());
for (size_t k = 0; k < 8; k++) {
    LoadData(a2Local, a1Tile[k]);
    LoadData(b2Local, b1Tile[k]);
    Mmad(cL0C, a2Local, b2Local);
}

// FixPipe 写回当前 tile
auto coordC = MakeCoord(tile_m, tile_n);
auto cTile = ZippedDivided(cGlobal, tileC, coordC);
FixPipe(cTile, cL0C);
```

### 量化流程

```cpp
// Mmad 输出：float（高精度）
// FixPipe 量化：float → int8

Mmad(cL0C, a2Local, b2Local);

// FixPipe with Quantization
auto gmLayoutInt8 = MakeRowMajorLayout<int8_t>(128, 256);
auto gmTraitInt8 = MakeTensorTrait<int8_t, TPosition::GM>(gmLayoutInt8);
GlobalTensor<decltype(gmTraitInt8)> cGlobalInt8;

FixPipe<QuantizationParams>(cGlobalInt8, cL0C);
// float → int8 量化
```

## 性能优化

### 1. L0C 双缓冲（计算和写回并行）

```cpp
// L0C 双缓冲
LocalTensor<decltype(l0cTrait)> cL0CBuffer[2];

for (size_t i = 0; i < NUM_TILES; i++) {
    int cur = i % 2;
    
    // 计算当前块
    Mmad(cL0CBuffer[cur], a2Local, b2Local);
    
    // 写回上一个块（并行）
    if (i > 0) {
        FixPipe(cGlobal[i-1], cL0CBuffer[1-cur]);
    }
}

// 写回最后一个块
FixPipe(cGlobal[NUM_TILES-1], cL0CBuffer[(NUM_TILES-1) % 2]);
```

### 2. 分块写回（避免 Fixpipe Buffer 限制）

```cpp
// ✅ 推荐：分块写回（每块 ≤ 4KB）
// 128×256×4 = 128KB，需要分 32 次写回

constexpr size_t M_TILE = 128;
constexpr size_t N_TILE = 256;
constexpr size_t FIXPIPE_BLOCK = 1024;  // 4KB / 4 = 1024 元素

// 分块写回
for (size_t offset = 0; offset < M_TILE * N_TILE; offset += FIXPIPE_BLOCK) {
    // 写回一小块
    // ...
}
```

### 3. 量化减少数据传输

```cpp
// ✅ 推荐：使用 int8 量化
// 4 bytes (float) → 1 byte (int8)
// 传输量减少 75%

FixPipe<QuantParams>(cGlobalInt8, cL0C);
```

## 常见错误

### 错误 1：Fixpipe Buffer 容量超限

```cpp
// ❌ 错误：单次搬运 > 4KB
// 128×256×4 = 128KB >> 4KB
FixPipe(cGlobal, cL0C);  // 可能失败或性能差

// ✅ 正确：分块写回
for (size_t i = 0; i < NUM_BLOCKS; i++) {
    FixPipe(cGlobalBlock[i], cL0CBlock[i]);
}
```

### 错误 2：数据类型不匹配

```cpp
// ❌ 错误：L0C float，GM half
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
FixPipe(cGlobal, cL0C);  // 类型不匹配！

// ✅ 正确：类型一致或使用量化
auto gmTrait = MakeTensorTrait<float, TPosition::GM>(gmLayout);  // float
// 或
FixPipe<QuantParams>(cGlobalHalf, cL0C);  // 量化
```

### 错误 3：未对齐

```cpp
// ❌ 错误：GM 地址未对齐
__gm__ float* c_gm = (__gm__ float*)0x1001;  // 未 128 字节对齐

// ✅ 正确：128 字节对齐
__gm__ float* c_gm = (__gm__ float*)0x10000;  // 128 字节对齐
```

## 完整示例

参见：
- [FixPipe 接口详解](fixpipe.md) - 详细用法示例
- [量化功能](quantization.md) - 量化/反量化示例
- [完整 matmul 示例](../10_examples/basic_matmul.md) - 完整流程

## 总结

**L0C→GM 写回** 核心要点：
- **FixPipe**：专用写回接口
- **格式转换**：NZ → RowMajor 自动
- **分块写回**：每块 ≤ 4KB
- **量化优化**：减少传输量

---

**相关文档**：
- [上一阶段：Cube 计算](../06_cube_compute/mmad_overview.md)
- [FixPipe 接口详解](fixpipe.md)
- [返回目录](../README.md)
