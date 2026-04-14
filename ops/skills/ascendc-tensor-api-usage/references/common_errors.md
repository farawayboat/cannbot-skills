# Tensor API 常见错误速查

本文档集中管理所有常见错误模式，各专题文档应引用本文而非重复内容。

## 1. Shape 和 Stride 维度不匹配

```cpp
// ❌ 错误：Shape 是 2D，Stride 是 1D
auto shape = MakeShape(128, 64);
auto stride = MakeStride(1);  // 维度不匹配！
auto layout = MakeLayout(shape, stride);  // 编译错误

// ✅ 正确：维度匹配
auto shape = MakeShape(128, 64);
auto stride = MakeStride(64, 1);  // 2D Stride
auto layout = MakeLayout(shape, stride);
```

详见：[Shape 和 Stride 定义](02_tensor_definition/shape_and_stride.md#常见错误)

---

## 2. Stride 过大导致地址越界

```cpp
// ❌ 错误：Stride 过大
auto shape = MakeShape(128, 64);
auto stride = MakeStride(1000000, 1);  // 行步长过大！
// 访问元素 (127, 0) 时地址 = 127 * 1000000 = 越界！

// ✅ 正确：合理 Stride
auto stride = MakeStride(64, 1);  // 行步长 = 列数
```

---

## 3. 数据类型不匹配

```cpp
// ❌ 错误：Layout 数据类型与 Tensor 数据类型不一致
auto layout = MakeNZLayout<half>(128, 64);
auto trait = MakeTensorTrait<float, TPosition::A1>(layout);  // half vs float

// ✅ 正确
auto layout = MakeNZLayout<half>(128, 64);
auto trait = MakeTensorTrait<half, TPosition::A1>(layout);
```

详见：[Tensor 构造接口](02_tensor_definition/tensor_construction.md#常见错误)

---

## 4. Buffer 位置不匹配

```cpp
// ❌ 错误：LocalTensor 使用 GM 位置
auto trait = MakeTensorTrait<half, TPosition::GM>(layout);
LocalTensor<decltype(trait)> localTensor;  // 错误！

// ✅ 正确
auto trait = MakeTensorTrait<half, TPosition::A1>(layout);
LocalTensor<decltype(trait)> localTensor;
```

---

## 5. 忘记设置 GM 地址

```cpp
// ❌ 错误：未调用 SetGlobalBuffer
GlobalTensor<TraitType> gmTensor;
DataCopy(l1Tensor, gmTensor);  // 运行时地址错误！

// ✅ 正确
GlobalTensor<TraitType> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);
DataCopy(l1Tensor, gmTensor);
```

---

## 6. L0C 未初始化导致累加错误

```cpp
// ❌ 错误：L0C 未初始化，累加结果错误
Mmad(cL0C, a2Local, b2Local);  // L0C 初始值不确定
Mmad(cL0C, a2Local2, b2Local2);  // 累加错误

// ✅ 正确：初始化 L0C
Duplicate(cL0C, half(0), cL0C.GetSize());  // 初始化为 0
Mmad(cL0C, a2Local, b2Local);
Mmad(cL0C, a2Local2, b2Local2);  // 正确累加
```

详见：[L0C Buffer 详解](06_cube_compute/l0c_buffer.md#常见错误)

---

## 7. L0 Layout 不是分形格式

```cpp
// ❌ 错误：L0A 使用 RowMajor
auto l0Layout = MakeRowMajorLayout<half>(128, 64);
auto l0Trait = MakeTensorTrait<half, TPosition::A2>(l0Layout);  // 编译错误！

// ✅ 正确：L0A 使用 NZ
auto l0Layout = MakeNZLayout<half>(128, 64);
auto l0Trait = MakeTensorTrait<half, TPosition::A2>(l0Layout);
```

---

## 8. 矩阵尺寸未对齐

```cpp
// ❌ 错误：尺寸不是 16 的倍数
auto layout = MakeNZLayout<half>(120, 60);  // 运行时错误或结果错误

// ✅ 正确：对齐到 16 的倍数
auto layout = MakeNZLayout<half>(128, 64);
```

详见：[分形布局详解](01_fundamentals/fractal_layouts.md#常见错误)

---

## 9. Buffer 容量超限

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

详见：[NPU 存储层次](01_fundamentals/memory_hierarchy.md#常见错误)

---

## 10. BiasTable 容量超限

```cpp
// ❌ 错误：Bias 长度超过 BiasTable 容量
auto biasLayout = MakeRowMajorLayout<half>(1, 1024);  // 1024 > 512

// ✅ 正确：分批处理 Bias
// Batch 1: Bias[0:512]
// Batch 2: Bias[512:1024]
```

---

## 11. Tile 尺寸超过 Buffer 容量

```cpp
// ❌ 错误：Tile 太大，无法放入 L0A（64KB）
constexpr size_t M_TILE = 512;   // 512×256×2 = 256KB > 64KB
constexpr size_t K_TILE = 256;

// ✅ 正确：Tile 适配 L0A 容量
constexpr size_t M_TILE = 128;   // 128×64×2 = 16KB << 64KB
constexpr size_t K_TILE = 64;
```

详见：[Tile 操作接口](03_tiling_partitioning/tile_operations.md#常见错误)

---

## 12. Tile 坐标越界

```cpp
// ❌ 错误：坐标超出范围
auto tile = MakeTile<128, 64>();
auto coord = MakeCoord(10, 10);  // 超出矩阵范围

// ✅ 正确：检查坐标范围
size_t max_tile_m = M_GLOBAL / M_TILE;
size_t max_tile_k = K_GLOBAL / K_TILE;
if (coord_m < max_tile_m && coord_k < max_tile_k) {
    auto coord = MakeCoord(coord_m, coord_k);
    auto tileTensor = ZippedDivided(gmTensor, tile, coord);
}
```

---

## 13. Fixpipe Buffer 容量超限

```cpp
// ❌ 错误：单次搬运 > 4KB
// 128×256×4 = 128KB >> 4KB
FixPipe(cGlobal, cL0C);  // 可能失败或性能差

// ✅ 正确：分块写回
for (size_t i = 0; i < NUM_BLOCKS; i++) {
    FixPipe(cGlobalBlock[i], cL0CBlock[i]);
}
```

详见：[FixPipe 接口详解](07_data_movement_l0c2gm/fixpipe.md#常见错误)
