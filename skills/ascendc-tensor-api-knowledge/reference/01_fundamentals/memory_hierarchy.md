# NPU 存储层次（Memory Hierarchy）

## 总体作用

NPU（Neural Processing Unit）采用多级存储层次结构，不同级别的存储器具有不同的容量、延迟和带宽特性。理解存储层次对于优化算子性能至关重要。

**为什么需要多级存储？**
- GM 容量大但访问延迟高
- Local Buffer 容量小但访问速度快
- 通过数据复用减少 GM 访问次数
- 分级存储平衡容量和性能

## 存储层次架构图

```
┌─────────────────────────────────────────────────────────────┐
│ Global Memory (GM/HBM)                                      │
│ 容量: GB 级别                                                │
│ 带宽: ~1TB/s                                                │
│ 延迟: ~数百 cycles                                          │
│ 对齐: 任意地址                                               │
└────────────┬────────────────────────────────────────────────┘
             │ DataCopy / FixPipe
             ↓
┌─────────────────────────────────────────────────────────────┐
│ AI Core Local Memory                                        │
├─────────────────────────────────────────────────────────────┤
│ L1 Buffer (Cube 核共享)                                     │
│  - 容量: 512KB                                              │
│  - 用途: Cube 核输入缓存                                     │
│  - 位置: A1 (左矩阵), B1 (右矩阵), C1 (Bias)                │
│  - 对齐: 32 字节                                            │
├─────────────────────────────────────────────────────────────┤
│ L0A Buffer (Cube 核专用)                                    │
│  - 容量: 64KB                                               │
│  - 用途: Cube 核左矩阵输入                                   │
│  - 位置: A2                                                 │
│  - 对齐: 512 字节                                           │
├─────────────────────────────────────────────────────────────┤
│ L0B Buffer (Cube 核专用)                                    │
│  - 容量: 64KB                                               │
│  - 用途: Cube 核右矩阵输入                                   │
│  - 位置: B2                                                 │
│  - 对齐: 512 字节                                           │
├─────────────────────────────────────────────────────────────┤
│ BiasTable Buffer                                            │
│  - 容量: 1KB                                                │
│  - 用途: Cube 核 bias 输入                                   │
│  - 位置: C2                                                 │
│  - 对齐: 64 字节                                            │
├─────────────────────────────────────────────────────────────┤
│ L0C Buffer (Cube 核输出)                                    │
│  - 容量: 64KB × 2 (双缓冲)                                   │
│  - 用途: Cube 核输出缓存                                     │
│  - 位置: CO1                                                │
│  - 对齐: 64 字节                                            │
├─────────────────────────────────────────────────────────────┤
│ Fixpipe Buffer                                              │
│  - 容量: ~4KB/次                                            │
│  - 用途: L0C → GM 中转                                       │
│  - 位置: C2PIPE2GM                                          │
│  - 对齐: 128 字节                                           │
├─────────────────────────────────────────────────────────────┤
│ Unified Buffer (UB, Vector 核专用)                          │
│  - 容量: ~128KB                                             │
│  - 用途: Vector 核计算缓冲区                                 │
│  - 位置: VECIN, VECOUT, VECCALC                            │
│  - 对齐: 32 字节                                            │
└─────────────────────────────────────────────────────────────┘
```

## 各级存储详解

### 1. Global Memory (GM)

**特点**：
- **位置**：芯片外部（HBM/DDR）
- **容量**：GB 级别（如 32GB、64GB）
- **带宽**：~1TB/s（HBM2）
- **延迟**：~数百 cycles
- **对齐要求**：无对齐要求
- **访问方式**：所有核共享

**Layout 要求**：
- ✅ RowMajor/ColumnMajor（ND 格式）
- ✅ 任意 Shape 和 Stride
- ❌ 通常不使用分形格式（效率低）

**使用场景**：
- 输入数据存储（权重、激活值）
- 输出结果存储
- 超大张量存储

**性能建议**：
- 尽量减少 GM 访问次数
- 使用连续访问模式
- 利用 L1 Buffer 做缓存

### 2. L1 Buffer

**特点**：
- **位置**：AI Core 内部
- **容量**：512KB（供左/右矩阵、Bias 共享）
- **延迟**：~10 cycles
- **对齐要求**：32 字节
- **访问方式**：Cube 核独享

**子位置**：
- `TPosition::A1`：左矩阵缓冲区
- `TPosition::B1`：右矩阵缓冲区
- `TPosition::C1`：Bias 缓冲区

**Layout 要求**：
- ✅ NZ/ZN 分形格式（推荐）
- ✅ RowMajor（Bias 等小张量）
- ⚠️ 必须满足分形对齐（16×16）

**容量规划示例**：
```cpp
// matmul: C = A × B + Bias
// A: 128×64 (half), B: 64×256 (half), Bias: 1×256 (half)

// A1 Buffer (左矩阵): 128×64×2 = 16KB
// B1 Buffer (右矩阵): 64×256×2 = 32KB
// C1 Buffer (Bias): 1×256×2 = 0.5KB
// 总计: 48.5KB << 512KB ✅
```

**使用场景**：
- Cube 核计算的输入缓存
- 数据复用（多次读取同一块数据）
- 格式转换中间结果

**性能建议**：
- 利用 L1 减少从 GM 的读取次数
- 合理规划 A1/B1 容量分配
- 支持双缓冲（与 L0 并行）

### 3. L0A Buffer

**特点**：
- **位置**：Cube 核内部
- **容量**：64KB
- **延迟**：~1 cycle
- **对齐要求**：512 字节
- **访问方式**：Cube 核硬件自动管理

**Layout 要求**：
- ✅ **必须使用 NZ 分形格式**
- ❌ 不支持 RowMajor/ColumnMajor
- ⚠️ 固定内层分块大小：16 × (32/sizeof(T))

**容量计算**：
```cpp
// L0A 容量: 64KB = 65536 字节
// half 类型: 64KB / 2 = 32768 元素 = 16×2048
// float 类型: 64KB / 4 = 16384 元素 = 16×1024

// 一次最多搬运的矩阵尺寸（half）：
// M_MAX = 16×外层行数, K_MAX = 16×外层列数
// M_MAX × K_MAX ≤ 32768
// 例如: 128×256 (8×16 分块, 16×16 内层) = 32768 ✅
```

**使用场景**：
- Cube 核矩阵乘法的左矩阵
- 从 L1 搬运数据到 Cube 核
- LoadData 的目标位置

**性能建议**：
- 最大化利用 64KB 容量
- 与 L0B 配合使用
- 支持双缓冲

### 4. L0B Buffer

**特点**：
- **位置**：Cube 核内部
- **容量**：64KB
- **延迟**：~1 cycle
- **对齐要求**：512 字节
- **访问方式**：Cube 核硬件自动管理

**Layout 要求**：
- ✅ NZ 或 ZN 分形格式
- ❌ 不支持 RowMajor/ColumnMajor
- ⚠️ 固定内层分块大小

**使用场景**：
- Cube 核矩阵乘法的右矩阵
- 从 L1 搬运数据到 Cube 核
- LoadData 的目标位置

**性能建议**：
- 根据是否转置选择 NZ/ZN
- 与 L0A 配合使用
- 支持双缓冲

### 5. BiasTable Buffer

**特点**：
- **位置**：Cube 核内部
- **容量**：1KB
- **延迟**：~1 cycle
- **对齐要求**：64 字节
- **访问方式**：Cube 核硬件自动管理

**Layout 要求**：
- ✅ RowMajor（连续向量）
- ✅ Shape: (1, N) 或 (N,)
- ⚠️ 长度限制：N ≤ 512（half）

**使用场景**：
- matmul 的 Bias 输入
- 从 L1 搬运 Bias 数据

**容量计算**：
```cpp
// BiasTable 容量: 1KB = 1024 字节
// half 类型: 1024 / 2 = 512 元素
// float 类型: 1024 / 4 = 256 元素

// Bias 最大长度（half）: 512
// Bias 最大长度（float）: 256
```

**性能建议**：
- Bias 长度不超过容量限制
- 使用 RowMajor 连续存储

### 6. L0C Buffer

**特点**：
- **位置**：Cube 核内部
- **容量**：64KB × 2（双缓冲）
- **延迟**：~1 cycle
- **对齐要求**：64 字节
- **访问方式**：Cube 核输出缓冲区

**Layout 要求**：
- ✅ NZ 分形格式（自动生成）
- ❌ 不支持 RowMajor/ColumnMajor
- ⚠️ 支持累加（多次 Mmad）

**使用场景**：
- Cube 核矩阵乘加输出
- 累加计算结果
- FixPipe 的源位置

**容量计算**：
```cpp
// L0C 容量: 64KB（单缓冲）或 128KB（双缓冲）
// 一次最多计算的输出尺寸（half→float）：
// M_MAX × N_MAX ≤ 64KB / 4 = 16384 元素
// 例如: 128×128 (float 输出) = 16384 ✅

// 支持累加：
// 多次 Mmad 的结果累加在 L0C
// C = A1×B1 + A2×B2 + ... + Bias
```

**性能建议**：
- 利用双缓冲提高并行度
- 累加多个分块结果
- 及时通过 FixPipe 写回 GM

### 7. Fixpipe Buffer

**特点**：
- **位置**：Cube 核内部
- **容量**：~4KB/次
- **延迟**：~1 cycle
- **对齐要求**：128 字节
- **访问方式**：L0C → GM 中转

**Layout 要求**：
- ✅ 支持多种数据类型
- ✅ 支持量化/反量化
- ⚠️ 单次搬运限制：4KB

**使用场景**：
- L0C 写回 GM 的中转站
- 量化/反量化操作
- 格式转换（NZ → RowMajor）

**性能建议**：
- 分块写回（每次 ≤ 4KB）
- 利用量化减少数据传输量

### 8. Unified Buffer (UB)

**特点**：
- **位置**：Vector 核专用
- **容量**：~128KB
- **延迟**：~1 cycle
- **对齐要求**：32 字节
- **访问方式**：Vector 核独享

**子位置**：
- `TPosition::VECIN`：输入缓冲区
- `TPosition::VECOUT`：输出缓冲区
- `TPosition::VECCALC`：计算缓冲区

**Layout 要求**：
- ✅ RowMajor/ColumnMajor
- ✅ 支持非连续 Stride
- ❌ 不使用分形格式

**使用场景**：
- Vector 核计算（Add/Mul/Exp/Reduce 等）
- 逐元素操作
- 归约操作

**性能建议**：
- 使用双缓冲/三缓冲
- 连续访问提高带宽利用率
- 避免 Bank Conflict

## 数据流动路径

### Cube 核计算流程

```
1. 输入阶段
   GM (A, B, Bias) 
     → DataCopy 
   L1 (A1, B1, C1)

2. 搬运到 L0
   L1 (A1, B1) 
     → LoadData 
   L0 (L0A, L0B)
   
   L1 (C1) 
     → DataCopy 
   BiasTable (C2)

3. 矩阵计算
   L0A × L0B + BiasTable 
     → Mmad 
   L0C (CO1)

4. 写回结果
   L0C 
     → FixPipe 
   GM (C)
```

### Vector 核计算流程

```
1. 输入阶段
   GM 
     → DataCopy 
   UB (VECIN)

2. 逐元素计算
   UB (VECIN) 
     → Vector Op (Add/Mul/Exp) 
   UB (VECOUT)

3. 写回结果
   UB (VECOUT) 
     → DataCopy 
   GM
```

## Buffer 容量规划

### 示例 1：matmul 算子

```cpp
// C = A × B + Bias
// A: M×K (128×64, half)
// B: K×N (64×256, half)
// C: M×N (128×256, float)
// Bias: 1×N (1×256, half)

// L1 Buffer 分配：
// A1 (左矩阵): 128×64×2 = 16KB
// B1 (右矩阵): 64×256×2 = 32KB
// C1 (Bias): 1×256×2 = 0.5KB
// 总计: 48.5KB << 512KB ✅

// L0 Buffer 分配：
// L0A: 128×64×2 = 16KB << 64KB ✅
// L0B: 64×256×2 = 32KB << 64KB ✅
// BiasTable: 1×256×2 = 0.5KB << 1KB ✅
// L0C: 128×256×4 = 128KB (使用双缓冲) ✅

// Fixpipe Buffer:
// 单次搬运: 4KB (128×256 分 8 次写回)
```

### 示例 2：带 Tiling 的大矩阵

```cpp
// C = A × B + Bias
// A: M×K (1024×512, half)
// B: K×N (512×1024, half)
// C: M×N (1024×1024, float)
// Bias: 1×N (1×1024, half)

// 全矩阵无法一次放入 L1/L0，需要 Tiling
// Tile 尺寸设计：
// TILE_M = 128, TILE_K = 64, TILE_N = 256

// L1 Buffer 分配（单次迭代）：
// A1: 128×64×2 = 16KB
// B1: 64×256×2 = 32KB
// C1 (Bias): 1×256×2 = 0.5KB
// 总计: 48.5KB << 512KB ✅

// L0 Buffer 分配（单次迭代）：
// L0A: 128×64×2 = 16KB
// L0B: 64×256×2 = 32KB
// BiasTable: 1×256×2 = 0.5KB
// L0C: 128×256×4 = 128KB
// 总计: 176.5KB ✅

// 迭代次数：
// M 方向: 1024 / 128 = 8 次
// K 方向: 512 / 64 = 8 次
// N 方向: 1024 / 256 = 4 次
// 总迭代: 8 × 8 × 4 = 256 次
```

## 性能优化策略

### 1. 数据复用

```cpp
// ❌ 不推荐：每次都从 GM 读取
for (int i = 0; i < N; i++) {
    DataCopy(l1Tensor, gmTensor);  // N 次 GM 访问
    Process(l1Tensor);
}

// ✅ 推荐：利用 L1 缓存
DataCopy(l1Tensor, gmTensor);  // 1 次 GM 访问
for (int i = 0; i < N; i++) {
    Process(l1Tensor);  // N 次 L1 访问（快）
}
```

### 2. 双缓冲

```cpp
// L1 双缓冲：并行搬运和计算
LocalTensor<T1> l1TensorA, l1TensorB;  // 2 个 buffer

// Pipeline：
// Iter 1: 搬运 A 到 l1TensorA
// Iter 2: 处理 l1TensorA, 同时搬运 B 到 l1TensorB
// Iter 3: 处理 l1TensorB, 同时搬运 C 到 l1TensorA
// ...
```

### 3. 合理 Tiling

```cpp
// ❌ 不推荐：Tile 太小，GM 访问次数多
constexpr size_t TILE_M = 16;  // 太小

// ✅ 推荐：Tile 足够大，减少 GM 访问
constexpr size_t TILE_M = 128;  // 接近 L0A 容量上限
constexpr size_t TILE_K = 64;
constexpr size_t TILE_N = 256;
```

### 4. 地址对齐

```cpp
// ❌ 不推荐：未对齐，性能差
__gm__ half* ptr = (__gm__ half*)0x1001;  // 未 32 字节对齐

// ✅ 推荐：32 字节对齐
__gm__ half* ptr = (__gm__ half*)0x1020;  // 32 字节对齐 ✅
```

## 常见错误

### 错误 1：Buffer 容量超限

```cpp
// ❌ 错误：L1 Buffer 容量不足
// A1: 512×256×2 = 256KB
// B1: 256×512×2 = 256KB
// 总计: 512KB = L1 总容量，但没有留给 Bias 和 padding

// ✅ 正确：减小矩阵尺寸或分批处理
// A1: 256×128×2 = 64KB
// B1: 128×256×2 = 64KB
// C1: 1×256×2 = 0.5KB
// 总计: 128.5KB << 512KB ✅
```

### 错误 2：对齐不满足

```cpp
// ❌ 错误：L0A 起始地址未 512 字节对齐
__aicore__ void Process() {
    LocalTensor<T> l0aTensor = ...;  // 假设起始地址 0x100
    // LoadData 会失败或性能差
}

// ✅ 正确：编译器自动对齐，无需手动处理
```

### 错误 3：BiasTable 容量超限

```cpp
// ❌ 错误：Bias 长度超过 BiasTable 容量
auto biasLayout = MakeRowMajorLayout<half>(1, 1024);  // 1024 > 512

// ✅ 正确：分批处理 Bias
// Batch 1: Bias[0:512]
// Batch 2: Bias[512:1024]
```

## TPosition 完整列表

| TPosition | 名称 | Buffer | 容量 | 对齐 | 用途 |
|-----------|------|--------|------|------|------|
| `GM` | Global Memory | GM | GB | 无 | 全局存储 |
| `A1` | L1 Buffer (左) | L1 | 512KB 共享 | 32B | 左矩阵输入 |
| `B1` | L1 Buffer (右) | L1 | 512KB 共享 | 32B | 右矩阵输入 |
| `C1` | L1 Buffer (Bias) | L1 | 512KB 共享 | 32B | Bias 输入 |
| `A2` | L0A Buffer | L0A | 64KB | 512B | Cube 左矩阵 |
| `B2` | L0B Buffer | L0B | 64KB | 512B | Cube 右矩阵 |
| `C2` | BiasTable | BiasTable | 1KB | 64B | Cube Bias |
| `CO1` | L0C Buffer | L0C | 64KB×2 | 64B | Cube 输出 |
| `C2PIPE2GM` | Fixpipe | Fixpipe | ~4KB/次 | 128B | L0C→GM |
| `VECIN` | UB 输入 | UB | ~128KB | 32B | Vector 输入 |
| `VECOUT` | UB 输出 | UB | ~128KB | 32B | Vector 输出 |
| `VECCALC` | UB 计算 | UB | ~128KB | 32B | Vector 计算 |

## 总结

### 核心要点

1. **多级存储层次**
   - GM：大容量，慢访问
   - L1：中等容量，快访问
   - L0：小容量，极快访问

2. **数据通路**
   - Cube 核：GM → L1 → L0 → Compute → L0C → GM
   - Vector 核：GM → UB → Compute → UB → GM

3. **容量规划**
   - L1: 512KB 共享
   - L0A/L0B: 64KB 各
   - L0C: 64KB×2（双缓冲）

4. **Layout 要求**
   - GM: RowMajor/ColumnMajor
   - L1/L0: NZ/ZN 分形格式
   - UB: RowMajor/ColumnMajor

### 下一步

- [Tensor 定义阶段](../02_tensor_definition/shape_and_stride.md) - 如何为不同 Buffer 定义 Layout
- [GM→L1 搬运](../04_data_movement_gm2l1/gm2l1_overview.md) - 跨越存储层次的数据搬运
- [性能优化](../08_advanced_topics/performance_optimization.md) - 利用存储层次优化性能

---

**上一页**：[分形布局详解](fractal_layouts.md)  
**下一页**：[Shape 和 Stride 定义](../02_tensor_definition/shape_and_stride.md)  
**返回目录**：[文档导航](../README.md)
