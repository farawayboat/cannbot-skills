# 性能优化建议

## 总体作用

本文档总结 Tensor API 算子开发的性能优化技巧，涵盖数据搬运、计算、内存访问等多个方面。

## 核心优化策略

### 1. 数据搬运优化

#### 1.1 减少搬运次数

```cpp
// ✅ 推荐：K 方向累加，减少写回
for (size_t k = 0; k < 8; k++) {
    LoadData(a2Local, a1Tile[k]);
    LoadData(b2Local, b1Tile[k]);
    Mmad(cL0C, a2Local, b2Local);  // 累加
}
FixPipe(cGlobal, cL0C);  // 只写回 1 次

// ❌ 不推荐：每次都写回
for (size_t k = 0; k < 8; k++) {
    Mmad(cL0CTemp, a2Local, b2Local);
    FixPipe(cGlobal[k], cL0CTemp);  // 写回 8 次
}
```

#### 1.2 双缓冲

```cpp
// ✅ 推荐：L0A/L0B 双缓冲
LocalTensor<decltype(l0aTrait)> a2Buffer[2];
LocalTensor<decltype(l0bTrait)> b2Buffer[2];

for (size_t i = 0; i < N; i++) {
    int cur = i % 2;
    int next = (i + 1) % 2;
    
    // 并行：搬运下一块 + 计算当前块
    LoadData(a2Buffer[next], a1Tile[i+1]);
    LoadData(b2Buffer[next], b1Tile[i+1]);
    Mmad(cL0C, a2Buffer[cur], b2Buffer[cur]);
}
```

### 2. 计算优化

#### 2.1 充分利用 L0 容量

```cpp
// ✅ 推荐：充分利用 64KB
auto l0aLayout = MakeNZLayout<half>(128, 256);  // 128×256×2 = 64KB

// ❌ 不推荐：浪费空间
auto l0aLayout = MakeNZLayout<half>(64, 64);    // 64×64×2 = 8KB
```

#### 2.2 L0C 双缓冲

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

### 3. 内存访问优化

#### 3.1 连续访问

```cpp
// ✅ 推荐：连续 Layout
auto layout = MakeRowMajorLayout<half>(128, 64);  // 连续

// ❌ 不推荐：非连续 Layout
auto stride = MakeStride(MakeStride(0, 10000), MakeStride(0, 1));  // 步长过大
```

#### 3.2 对齐访问

```cpp
// ✅ 推荐：地址对齐
__gm__ half* ptr = (__gm__ half*)0x10000;  // 32 字节对齐

// ❌ 不推荐：未对齐
__gm__ half* ptr = (__gm__ half*)0x1001;  // 未对齐
```

### 4. Layout 优化

#### 4.1 矩阵尺寸对齐

```cpp
// ✅ 推荐：对齐到 16
constexpr size_t M = 128;  // 128 % 16 = 0
constexpr size_t K = 64;   // 64 % 16 = 0
constexpr size_t N = 256;  // 256 % 16 = 0

// ❌ 不推荐：未对齐
constexpr size_t M = 120;  // 120 % 16 ≠ 0
```

#### 4.2 减少 Padding

```cpp
// ✅ 推荐：设计对齐的尺寸
constexpr size_t TILE_M = 128;  // 无需 padding

// ❌ 不推荐：需要 padding
constexpr size_t TILE_M = 120;  // padding 到 128
```

### 5. 量化优化

#### 5.1 INT8 量化

```cpp
// ✅ 推荐：INT8 量化
// 压缩比 4:1，传输量减少 75%
FixPipe<QuantParams>(cGlobalInt8, cL0C);
```

### 6. 多核并行

#### 6.1 负载均衡

```cpp
// ✅ 推荐：均匀分配
size_t core_id = GetBlockIdx();
size_t num_cores = GetBlockNum();

for (size_t tile_m = core_id; tile_m < NUM_M; tile_m += num_cores) {
    for (size_t tile_n = 0; tile_n < NUM_N; tile_n++) {
        ProcessTile(tile_m, tile_n);
    }
}
```

## 性能 Checklist

- ✅ K 方向累加（减少写回）
- ✅ L0A/L0B/L0C 双缓冲
- ✅ 充分利用 L0 容量（64KB）
- ✅ 连续 Layout
- ✅ 地址对齐（32 字节）
- ✅ 矩阵尺寸对齐（16）
- ✅ INT8 量化
- ✅ 多核负载均衡
- ✅ 避免 Padding
- ✅ 减少搬运次数

## 性能分析工具

### 1. Profiling

```bash
# 使用 msprof 工具分析性能
msprof --application="./your_kernel" --output=./profiling_data
```

### 2. 性能指标

- **带宽利用率**：实际带宽 / 理论带宽
- **计算利用率**：实际 FLOPS / 峰值 FLOPS
- **流水线效率**：并行度指标

---

**相关文档**：
- [L0C Buffer 详解](../06_cube_compute/l0c_buffer.md)
- [累加操作](../06_cube_compute/accumulator.md)
- [返回目录](../README.md)
