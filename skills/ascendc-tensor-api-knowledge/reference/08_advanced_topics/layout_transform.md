# Layout 转换技巧

## 总体作用

Layout 转换是通过 DataCopy/FixPipe 等接口在数据搬运时自动进行的格式转换，无需手动重排数据。

## 自动转换路径

### 1. GM → L1（DataCopy）

```
RowMajor (GM)  →  NZ (L1)
支持：RowMajor → NZ/ZN
```

**示例**：
```cpp
auto gmLayout = MakeRowMajorLayout<half>(128, 64);
auto l1Layout = MakeNZLayout<half>(128, 64);

DataCopy(l1Tensor, gmTensor);
// 自动：RowMajor → NZ
```

### 2. L1 → L0（LoadData）

```
NZ (L1)  →  NZ (L0A)
支持：NZ → NZ（保持格式）
不支持：格式转换
```

**示例**：
```cpp
auto l1Layout = MakeNZLayout<half>(128, 64);
auto l0Layout = MakeNZLayout<half>(128, 64);

LoadData(l0Tensor, l1Tensor);
// 保持：NZ → NZ
```

### 3. L0C → GM（FixPipe）

```
NZ (L0C)  →  RowMajor (GM)
支持：NZ → RowMajor/ND
```

**示例**：
```cpp
auto l0cLayout = MakeNZLayout<float>(128, 256);
auto gmLayout = MakeRowMajorLayout<float>(128, 256);

FixPipe(gmTensor, l0cTensor);
// 自动：NZ → RowMajor
```

## 转换矩阵

| 源 Layout | 目标 Layout | DataCopy | LoadData | FixPipe |
|----------|-----------|---------|---------|---------|
| RowMajor | NZ | ✅ | ❌ | ❌ |
| ColumnMajor | NZ | ✅ | ❌ | ❌ |
| NZ | NZ | ✅ | ✅ | ✅ |
| NZ | RowMajor | ❌ | ❌ | ✅ |
| ZN | ZN | ✅ | ✅ | ✅ |

## 性能建议

### 1. 减少 Layout 转换次数

```cpp
// ✅ 推荐：最小化转换次数
// GM (RowMajor) → L1 (NZ) → L0 (NZ) → L0C (NZ) → GM (RowMajor)
// 只转换 2 次（GM↔L1, L0C→GM）

// ❌ 不推荐：多次转换
// GM (RowMajor) → L1 (NZ) → L1 (RowMajor) → L0 (NZ) ...
// 转换 3+ 次
```

### 2. 在正确的阶段转换

```cpp
// ✅ 推荐：在 DataCopy/FixPipe 转换
DataCopy(l1Tensor, gmTensor);  // RowMajor → NZ ✅
FixPipe(gmTensor, l0cTensor);  // NZ → RowMajor ✅

// ❌ 不推荐：在 LoadData 转换
// LoadData 不支持格式转换
```

---

**相关文档**：
- [DataCopy 详解](../04_data_movement_gm2l1/data_copy_gm2l1.md)
- [FixPipe 详解](../07_data_movement_l0c2gm/fixpipe.md)
- [返回目录](../README.md)
