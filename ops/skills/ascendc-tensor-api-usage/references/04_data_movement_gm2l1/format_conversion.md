# 随路格式转换（Format Conversion）

## 总体作用

DataCopy 接口支持在数据搬运时自动进行 Layout 格式转换，无需手动重排数据，这是 Tensor API 的核心优势之一。本节详细说明各种格式转换场景和约束。

## 支持的格式转换路径

### 1. GM → L1 转换（DataCopy）

| 源 Layout | 目标 Layout | 是否支持 | 自动转换 | 说明 |
|----------|-----------|---------|---------|------|
| RowMajor | NZ | ✅ | ✅ | **最常用**，matmul 输入 |
| ColumnMajor | NZ | ✅ | ✅ | 转置矩阵输入 |
| ND | ND | ✅ | ✅ | ND ↔ ND |
| NZ | NZ | ✅ | ✅ | 保持格式，支持非连续 |
| ZN | ZN | ✅ | ✅ | 保持格式 |
| ZZ | ZZ | ✅ | ✅ | 保持格式 |
| RowMajor | ZN | ✅ | ✅ | 特定场景 |
| RowMajor | RowMajor | ✅ | ✅ | 保持格式 |

### 2. L1 → L0 转换（LoadData）

| 源 Layout | 目标 Layout | 是否支持 | 说明 |
|----------|-----------|---------|------|
| NZ | NZ | ✅ | 格式保持 |
| ZN | ZN | ✅ | 格式保持 |
| NZ | ZN | ❌ | **不支持格式转换** |
| NZ | RowMajor | ❌ | **不支持** |

**重要**：LoadData **不支持格式转换**，只支持格式保持。

### 3. L0C → GM 转换（FixPipe）

| 源 Layout | 目标 Layout | 是否支持 | 自动转换 | 说明 |
|----------|-----------|---------|---------|------|
| NZ | RowMajor | ✅ | ✅ | **最常用**，matmul 输出 |
| NZ | ND | ✅ | ✅ | 输出到 ND 格式 |
| NZ | NZ | ✅ | ✅ | 保持格式 |
| NZ | ZN | ❌ | ❌ | 不支持 |

## 转换原理

### 1. RowMajor → NZ 转换

**输入（RowMajor）**：
```
逻辑形状：128×64
内存排布：连续行优先
Shape: ((1, 128), (1, 64))
Stride: ((0, 64), (0, 1))
```

**输出（NZ 分形）**：
```
逻辑形状：128×64
内存排布：分形块排布
Shape: ((16, 8), (16, 4))
Stride: ((16, 128), (1, 2048))
内层分块：16×16
外层分块：8×4 = 32 个分块
```

**转换示意图**：
```
RowMajor (连续):
┌────────────────┐
│ 行0: 连续64个  │
│ 行1: 连续64个  │
│ ...            │
│ 行127: 连续64个│
└────────────────┘

↓ DataCopy 自动转换

NZ 分形 (16×16 分块):
┌────┬────┬────┬────┐
│B00 │B01 │B02 │B03 │  外层第0行 (8个16×16分块)
├────┼────┼────┼────┤
│B10 │B11 │B12 │B13 │  外层第1行
├────┼────┼────┼────┤
│... │... │... │... │
├────┼────┼────┼────┤
│B70 │B71 │B72 │B73 │  外层第7行
└────┴────┴────┴────┘
每个 Bxy 是 16×16 的内层分块
```

### 2. NZ → RowMajor 转换（逆向）

```
NZ 分形 → RowMajor

DataCopy/FixPipe 会自动将分形数据重排为连续的行优先格式。
```

## 转换示例

### 示例 1：GM（RowMajor）→ L1（NZ）

```cpp
using namespace AscendC;

// GM: RowMajor（ND 格式）
constexpr size_t M = 128;
constexpr size_t K = 64;

auto gmLayout = MakeRowMajorLayout<half>(M, K);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);

// L1: NZ（分形格式）
auto l1Layout = MakeNZLayout<half>(M, K);
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);
LocalTensor<decltype(l1Trait)> l1Tensor;
l1Tensor.SetTensorTrait(l1Trait);

// DataCopy：自动转换 RowMajor → NZ
DataCopy(l1Tensor, gmTensor);

// 编译器自动生成：
// 1. 读取 GM 的 128×64 个元素（RowMajor）
// 2. 重排为 8×4 个 16×16 分块（NZ）
// 3. 写入 L1 Buffer（A1）
```

### 示例 2：GM（ColumnMajor）→ L1（NZ）

```cpp
// GM: ColumnMajor（列优先）
auto gmLayout = MakeColumnMajorLayout<half>(M, K);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);

// L1: NZ
auto l1Layout = MakeNZLayout<half>(M, K);
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);
LocalTensor<decltype(l1Trait)> l1Tensor;

// DataCopy：自动转换 ColumnMajor → NZ
DataCopy(l1Tensor, gmTensor);
```

### 示例 3：L0C（NZ）→ GM（RowMajor）

```cpp
// L0C: NZ（matmul 输出）
constexpr size_t M = 128;
constexpr size_t N = 256;

auto l0cLayout = MakeNZLayout<float>(M, N);
auto l0cTrait = MakeTensorTrait<float, TPosition::CO1>(l0cLayout);
LocalTensor<decltype(l0cTrait)> l0cTensor;

// ... Mmad 计算完成，结果在 l0cTensor

// GM: RowMajor（ND 格式）
auto gmLayout = MakeRowMajorLayout<float>(M, N);
auto gmTrait = MakeTensorTrait<float, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ float*)gm_addr);

// FixPipe：自动转换 NZ → RowMajor
FixPipe(gmTensor, l0cTensor);

// 编译器自动生成：
// 1. 读取 L0C 的 NZ 格式数据（8×16 个 16×16 分块）
// 2. 重排为 128×256 的 RowMajor 格式
// 3. 写回 GM
```

### 示例 4：非连续搬运（NZ → NZ）

```cpp
// L1: NZ（非连续）
constexpr size_t M = 128;
constexpr size_t K = 64;
constexpr size_t L1_STRIDE_M = 256;  // L1 上行步长

auto l1Layout = MakeNZLayout<half>(M, K);
// ... 自定义 Stride
auto shape = MakeShape(MakeShape(16, 8), MakeShape(16, 4));
auto stride = MakeStride(
    MakeStride(16, L1_STRIDE_M),  // 外层行步长 > M
    MakeStride(1, L1_STRIDE_M * K / 16)
);
auto l1LayoutNonCont = MakeLayout(shape, stride);

// L0A: NZ（连续）
auto l0Layout = MakeNZLayout<half>(M, K);

// LoadData：保持 NZ 格式，处理非连续步长
LoadData(l0Tensor, l1Tensor);
```

## 格式转换性能

### 转换开销

| 转换路径 | 开销 | 说明 |
|---------|-----|------|
| RowMajor → NZ | 中等 | 需要重排数据 |
| ColumnMajor → NZ | 中等 | 需要重排数据 |
| NZ → NZ（连续） | 低 | 几乎无开销 |
| NZ → NZ（非连续）| 低 | 需处理步长 |
| NZ → RowMajor | 中等 | 需要重排数据 |

### 性能优化建议

#### 1. 减少 Layout 转换次数

```cpp
// ✅ 推荐：最小化转换次数
// GM (RowMajor) → L1 (NZ) → L0 (NZ) → L0C (NZ) → GM (RowMajor)
// 只转换 2 次：GM↔L1, L0C→GM

// ❌ 不推荐：多次转换
// GM (RowMajor) → L1 (NZ) → L1 (RowMajor) → L0 (NZ) ...
// 转换 3+ 次，性能差
```

#### 2. 在正确的阶段转换

```cpp
// ✅ 推荐：在 DataCopy/FixPipe 转换
DataCopy(l1Tensor, gmTensor);  // RowMajor → NZ ✅
FixPipe(gmTensor, l0cTensor);  // NZ → RowMajor ✅

// ❌ 不推荐：在 LoadData 转换
// LoadData 不支持格式转换！
```

#### 3. 优先使用连续 Layout

```cpp
// ✅ 推荐：连续 Layout
auto l1Layout = MakeNZLayout<half>(128, 64);  // 连续

// ❌ 不推荐：非连续 Layout（性能差）
auto stride = MakeStride(MakeStride(16, 256), ...);  // 步长过大
```

## 转换约束

### 1. Shape 必须一致

```cpp
// ❌ 错误：Shape 不匹配
auto gmLayout = MakeRowMajorLayout<half>(128, 64);
auto l1Layout = MakeNZLayout<half>(120, 60);  // Shape 不一致
DataCopy(l1Tensor, gmTensor);  // 错误！

// ✅ 正确：Shape 一致
auto gmLayout = MakeRowMajorLayout<half>(128, 64);
auto l1Layout = MakeNZLayout<half>(128, 64);  // 128×64
DataCopy(l1Tensor, gmTensor);
```

### 2. 分形尺寸对齐

```cpp
// ❌ 错误：矩阵尺寸不是 16 的倍数
auto gmLayout = MakeRowMajorLayout<half>(120, 60);  // 120%16≠0
auto l1Layout = MakeNZLayout<half>(120, 60);  // 需要 padding

// ✅ 正确：矩阵尺寸是 16 的倍数
auto gmLayout = MakeRowMajorLayout<half>(128, 64);  // 128%16=0
auto l1Layout = MakeNZLayout<half>(128, 64);  // ✅
```

### 3. 数据类型一致

```cpp
// ❌ 错误：数据类型不一致
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
auto l1Trait = MakeTensorTrait<float, TPosition::A1>(l1Layout);  // half vs float
DataCopy(l1Tensor, gmTensor);  // 错误！

// ✅ 正确：数据类型一致
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);  // half ↔ half
```

## 常见错误

### 错误 1：在 LoadData 尝试格式转换

```cpp
// ❌ 错误：LoadData 不支持格式转换
auto l1Layout = MakeNZLayout<half>(128, 64);
auto l0Layout = MakeRowMajorLayout<half>(128, 64);  // NZ → RowMajor
LoadData(l0Tensor, l1Tensor);  // 编译错误或运行时错误！

// ✅ 正确：LoadData 只支持格式保持
auto l1Layout = MakeNZLayout<half>(128, 64);
auto l0Layout = MakeNZLayout<half>(128, 64);  // NZ → NZ
LoadData(l0Tensor, l1Tensor);
```

### 错误 2：不支持 NZ → ZN 转换

```cpp
// ❌ 错误：NZ → ZN 不支持
auto gmLayout = MakeNZLayout<half>(128, 64);
auto l1Layout = MakeZNLayout<half>(128, 64);  // NZ → ZN
DataCopy(l1Tensor, gmTensor);  // 编译错误！

// ✅ 正确：使用对应的 Layout
// 如果需要 ZN，直接从 RowMajor 转换
auto gmLayout = MakeRowMajorLayout<half>(128, 64);
auto l1Layout = MakeZNLayout<half>(128, 64);  // RowMajor → ZN
DataCopy(l1Tensor, gmTensor);
```

### 错误 3：Shape 不对齐导致转换失败

```cpp
// ❌ 错误：Shape 未对齐到 16
auto gmLayout = MakeRowMajorLayout<half>(120, 60);
auto l1Layout = MakeNZLayout<half>(120, 60);  // 需要 padding，可能失败

// ✅ 正确：Shape 对齐
auto gmLayout = MakeRowMajorLayout<half>(128, 64);
auto l1Layout = MakeNZLayout<half>(128, 64);
```

## 总结

### 核心要点

1. **自动转换**：DataCopy/FixPipe 自动处理 Layout 转换
2. **支持路径**：
   - RowMajor/ColumnMajor ↔ NZ/ZN
   - NZ ↔ NZ（保持）
3. **不支持**：LoadData 不支持格式转换
4. **性能优化**：减少转换次数，使用连续 Layout

### 转换策略

- ✅ 在 GM↔L1 和 L0C→GM 转换
- ✅ L1↔L0 保持格式
- ✅ 优先使用连续 Layout
- ✅ Shape 对齐到分形尺寸

---

**相关文档**：
- [DataCopy 详解](data_copy_gm2l1.md)
- [FixPipe 详解](../07_data_movement_l0c2gm/fixpipe.md)
- [分形布局详解](../01_fundamentals/fractal_layouts.md)
