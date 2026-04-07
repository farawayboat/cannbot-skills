# 阶段 5：Cube 核矩阵计算

## 总体作用

Cube 核是 NPU 的矩阵计算单元，专门用于矩阵乘法和乘加运算。Mmad（Matrix Multiply and Add）接口是 Cube 核的核心接口，实现高效的矩阵乘加操作。

**核心任务**：
- 执行矩阵乘法：C = A × B
- 执行矩阵乘加：C = A × B + Bias
- 支持累加：C += A × B

## 数据流动路径

```
L0A Buffer (左矩阵)
    +
L0B Buffer (右矩阵)
    +
BiasTable (Bias)
    ↓ Mmad
L0C Buffer (输出)
```

## 关键概念

### 1. Cube 核特性

- **专用硬件**：矩阵乘法加速器
- **峰值性能**：高 FLOPS（半精度/单精度/整型）
- **分形要求**：输入必须是 16×16 分块格式（NZ/ZN）
- **累加支持**：L0C 支持多次 Mmad 结果累加

### 2. Mmad 计算模式

```
C = A × B           // 矩阵乘法
C = A × B + Bias    // 矩阵乘加
C += A × B          // 累加
C += A × B + Bias   // 累加 + Bias
```

### 3. L0C Buffer

- **容量**：64KB × 2（双缓冲）
- **位置**：`TPosition::CO1`
- **Layout**：NZ 分形格式（自动生成）
- **数据类型**：通常为 float（累加用高精度）
- **对齐**：64 字节

## 可用接口

### 1. Mmad（矩阵乘加）

**作用**：执行矩阵乘加运算

**使用场景**：
- C = A × B
- C = A × B + Bias
- 累加计算

**详细文档**：[Mmad 接口详解](mmad_interface.md)

### 2. L0C Buffer 操作

**作用**：管理 L0C Buffer 的读写和累加

**详细文档**：[L0C Buffer 详解](l0c_buffer.md)

## 开发流程

### 标准 Mmad 流程

```cpp
// Step 1: LoadData A 和 B
LoadData(a2Local, a1Local);
LoadData(b2Local, b1Local);

// Step 2: Load Bias（可选）
DataCopy(biasTable, biasL1);

// Step 3: Mmad 计算
Mmad(cL0C, a2Local, b2Local, biasTable);
// C = A × B + Bias

// Step 4: FixPipe 写回
FixPipe(cGlobal, cL0C);
```

### 累加 Mmad 流程

```cpp
// 初始化 L0C 为 0
// ...

// K 方向累加
for (size_t k = 0; k < NUM_K_TILES; k++) {
    // LoadData A 和 B 的第 k 个分块
    LoadData(a2Local, a1Tile[k]);
    LoadData(b2Local, b1Tile[k]);
    
    // 累加到 L0C
    Mmad(cL0C, a2Local, b2Local);
    // L0C += A_k × B_k
}

// 写回结果
FixPipe(cGlobal, cL0C);
```

## 性能优化

### 1. 利用双缓冲

```cpp
// L0A/L0B 双缓冲
LocalTensor<...> a2Buffer[2], b2Buffer[2];

// Pipeline：搬运和计算并行
for (size_t i = 0; i < N; i++) {
    int cur = i % 2;
    int next = (i + 1) % 2;
    
    LoadData(a2Buffer[next], a1Tile[i+1]);
    LoadData(b2Buffer[next], b1Tile[i+1]);
    Mmad(cL0C, a2Buffer[cur], b2Buffer[cur]);
}
```

### 2. K 方向累加

```cpp
// ✅ 推荐：K 方向累加，减少 L0C 写回次数
for (size_t k = 0; k < 8; k++) {
    LoadData(a2Local, a1Tile[k]);
    LoadData(b2Local, b1Tile[k]);
    Mmad(cL0C, a2Local, b2Local);  // 累加
}
FixPipe(cGlobal, cL0C);  // 只写回一次

// ❌ 不推荐：每次都写回
for (size_t k = 0; k < 8; k++) {
    LoadData(a2Local, a1Tile[k]);
    LoadData(b2Local, b1Tile[k]);
    Mmad(cL0CTemp, a2Local, b2Local);
    FixPipe(cGlobal[k], cL0CTemp);  // 写回 8 次
}
```

### 3. L0C 双缓冲

```cpp
// L0C 双缓冲：2 个 buffer
LocalTensor<...> cL0CBuffer[2];

for (size_t i = 0; i < N; i++) {
    int cur = i % 2;
    
    Mmad(cL0CBuffer[cur], a2Local, b2Local);
    FixPipe(cGlobal[i], cL0CBuffer[1-cur]);  // 写回上一个结果
}
```

## 常见错误

### 错误 1：输入 Layout 错误

```cpp
// ❌ 错误：L0A 使用 RowMajor
auto l0aLayout = MakeRowMajorLayout<half>(128, 64);
// Mmad 会失败！

// ✅ 正确：L0A 使用 NZ
auto l0aLayout = MakeNZLayout<half>(128, 64);
```

### 错误 2：未初始化 L0C

```cpp
// ❌ 错误：L0C 未初始化，累加结果错误
Mmad(cL0C, a2Local, b2Local);  // L0C 初始值不确定
Mmad(cL0C, a2Local2, b2Local2);  // 累加错误

// ✅ 正确：初始化 L0C
Duplicate(cL0C, half(0), cL0C.GetSize());  // 初始化为 0
Mmad(cL0C, a2Local, b2Local);
Mmad(cL0C, a2Local2, b2Local2);  // 正确累加
```

## 完整示例

参见：
- [Mmad 接口详解](mmad_interface.md) - 详细用法示例
- [累加操作](accumulator.md) - K 方向累加示例
- [完整 matmul 示例](../10_examples/basic_matmul.md) - 完整流程

## 下一阶段

矩阵计算完成，结果在 L0C Buffer。下一阶段将通过 [FixPipe](../07_data_movement_l0c2gm/fixpipe.md) 接口将结果写回 Global Memory。

---

**相关文档**：
- [上一阶段：L1→L0 搬运](../05_data_movement_l12l0/l12l0_overview.md)
- [下一阶段：L0C→GM 写回](../07_data_movement_l0c2gm/l0c2gm_overview.md)
- [返回目录](../README.md)
