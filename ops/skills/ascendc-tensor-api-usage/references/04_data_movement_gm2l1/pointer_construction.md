# 指针构造接口（Pointer Construction）

## 总体作用

Pointer 构造接口用于创建指向不同 Buffer 位置的迭代器指针，配合 Tensor API 的高级操作（如 ZippedDivided、LocalTile 等）使用。

## 指针类型

### 1. GlobalPointer（GM 指针）

```cpp
template <typename TensorType>
__aicore__ inline auto MakeGlobalPtr(const TensorType& tensor);
```

**作用**：构造指向 Global Memory 的迭代器指针

**适用场景**：
- GM 上的 Tensor
- 配合 ZippedDivided 切分
- 多核并行处理

**示例**：
```cpp
using namespace AscendC;

// GM Tensor
auto gmLayout = MakeRowMajorLayout<half>(1024, 512);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);

// 构造 Global Pointer
auto gmPtr = MakeGlobalPtr(gmTensor);

// 使用 Pointer 切分
auto tile = MakeTile<128, 64>();
auto coord = MakeCoord(2, 3);
auto gmTile = ZippedDivided(gmPtr, tile, coord);
```

### 2. L1Pointer（L1 Buffer 指针）

```cpp
template <typename TensorType>
__aicore__ inline auto MakeL1Ptr(const TensorType& tensor);
```

**作用**：构造指向 L1 Buffer 的迭代器指针

**适用场景**：
- L1 上的 Tensor（A1/B1/C1）
- 配合 LocalTile 切分
- L1 内部数据访问

**示例**：
```cpp
// L1 Tensor
auto l1Layout = MakeNZLayout<half>(512, 256);
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);
LocalTensor<decltype(l1Trait)> l1Tensor;

// 构造 L1 Pointer
auto l1Ptr = MakeL1Ptr(l1Tensor);

// 使用 Pointer 切分
auto tile = MakeTile<128, 64>();
auto coord = MakeCoord(1, 2);
auto l1Tile = LocalTile(l1Ptr, tile, coord);
```

### 3. L0APointer（L0A Buffer 指针）

```cpp
template <typename TensorType>
__aicore__ inline auto MakeL0APtr(const TensorType& tensor);
```

**作用**：构造指向 L0A Buffer 的迭代器指针

**适用场景**：
- L0A 上的 Tensor（A2）
- L0A 内部数据访问

**示例**：
```cpp
// L0A Tensor
auto l0aLayout = MakeNZLayout<half>(128, 64);
auto l0aTrait = MakeTensorTrait<half, TPosition::A2>(l0aLayout);
LocalTensor<decltype(l0aTrait)> l0aTensor;

// 构造 L0A Pointer
auto l0aPtr = MakeL0APtr(l0aTensor);
```

### 4. L0BPointer（L0B Buffer 指针）

```cpp
template <typename TensorType>
__aicore__ inline auto MakeL0BPtr(const TensorType& tensor);
```

**作用**：构造指向 L0B Buffer 的迭代器指针

**适用场景**：
- L0B 上的 Tensor（B2）
- L0B 内部数据访问

**示例**：
```cpp
// L0B Tensor
auto l0bLayout = MakeNZLayout<half>(64, 256);
auto l0bTrait = MakeTensorTrait<half, TPosition::B2>(l0bLayout);
LocalTensor<decltype(l0bTrait)> l0bTensor;

// 构造 L0B Pointer
auto l0bPtr = MakeL0BPtr(l0bTensor);
```

### 5. L0CPointer（L0C Buffer 指针）

```cpp
template <typename TensorType>
__aicore__ inline auto MakeL0CPtr(const TensorType& tensor);
```

**作用**：构造指向 L0C Buffer 的迭代器指针

**适用场景**：
- L0C 上的 Tensor（CO1）
- L0C 内部数据访问
- 累加操作

**示例**：
```cpp
// L0C Tensor
auto l0cLayout = MakeNZLayout<float>(128, 256);
auto l0cTrait = MakeTensorTrait<float, TPosition::CO1>(l0cLayout);
LocalTensor<decltype(l0cTrait)> l0cTensor;

// 构造 L0C Pointer
auto l0cPtr = MakeL0CPtr(l0cTensor);
```

### 6. RecastPtr（指针类型转换）

```cpp
template <typename DstType, typename SrcType>
__aicore__ inline auto RecastPtr(const SrcType& ptr);
```

**作用**：指针强制类型转换

**适用场景**：
- 数据类型转换（half ↔ float）
- 指针类型适配

**示例**：
```cpp
// 原始 Pointer（half）
auto l0cPtrHalf = MakeL0CPtr(l0cTensorHalf);

// 转换为 float Pointer
auto l0cPtrFloat = RecastPtr<float*>(l0cPtrHalf);
```

## 完整示例

### 示例 1：GM 多 Tile 切分

```cpp
using namespace AscendC;

// 全局矩阵：1024×512
auto gmLayout = MakeRowMajorLayout<half>(1024, 512);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> gmTensor;
gmTensor.SetGlobalBuffer((__gm__ half*)gm_addr);

// 构造 Global Pointer
auto gmPtr = MakeGlobalPtr(gmTensor);

// Tile 尺寸：128×64
auto tile = MakeTile<128, 64>();

// 切分多个 Tile
for (size_t i = 0; i < 8; i++) {
    for (size_t j = 0; j < 8; j++) {
        auto coord = MakeCoord(i, j);
        auto gmTile = ZippedDivided(gmPtr, tile, coord);
        
        // 处理当前 Tile
        ProcessTile(gmTile);
    }
}
```

### 示例 2：L1 双缓冲切分

```cpp
// L1 Tensor：512×256
auto l1Layout = MakeNZLayout<half>(512, 256);
auto l1Trait = MakeTensorTrait<half, TPosition::A1>(l1Layout);
LocalTensor<decltype(l1Trait)> l1Tensor[2];  // 双缓冲

// 构造 L1 Pointer
auto l1Ptr0 = MakeL1Ptr(l1Tensor[0]);
auto l1Ptr1 = MakeL1Ptr(l1Tensor[1]);

// Tile 尺寸：128×64
auto tile = MakeTile<128, 64>();

// 双缓冲切分
for (size_t i = 0; i < 4; i++) {
    auto coord = MakeCoord(i, 0);
    
    auto l1Tile0 = LocalTile(l1Ptr0, tile, coord);
    auto l1Tile1 = LocalTile(l1Ptr1, tile, MakeCoord(i+1, 0));
    
    // LoadData 双缓冲
    LoadData(l0aTensor[0], l1Tile0);
    LoadData(l0aTensor[1], l1Tile1);
}
```

### 示例 3：指针配合 DataCopy

```cpp
// GM Pointer
auto gmPtr = MakeGlobalPtr(gmTensor);

// 切分 GM Tile
auto tile = MakeTile<128, 64>();
auto coord = MakeCoord(2, 3);
auto gmTile = ZippedDivided(gmPtr, tile, coord);

// L1 Pointer
auto l1Ptr = MakeL1Ptr(l1Tensor);

// L1 Tile
auto l1Tile = LocalTile(l1Ptr, tile, MakeCoord(0, 0));

// DataCopy
DataCopy(l1Tile, gmTile);
```

## 指针操作

### 1. 指针偏移

```cpp
// Pointer 偏移
auto ptr = MakeGlobalPtr(gmTensor);
auto offsetPtr = ptr + 1024;  // 偏移 1024 个元素
```

### 2. 指针解引用

```cpp
// Pointer 解引用
auto ptr = MakeL1Ptr(l1Tensor);
auto value = *ptr;  // 获取当前元素值
```

### 3. 指针迭代

```cpp
// Pointer 迭代
auto ptr = MakeGlobalPtr(gmTensor);
for (size_t i = 0; i < size; i++) {
    auto value = *(ptr + i);
    // 处理 value
}
```

## 性能建议

### 1. 优先使用 Pointer

```cpp
// ✅ 推荐：使用 Pointer 切分
auto gmPtr = MakeGlobalPtr(gmTensor);
auto gmTile = ZippedDivided(gmPtr, tile, coord);

// ❌ 不推荐：直接操作地址
// 手动计算地址偏移，容易出错
```

### 2. 缓存 Pointer

```cpp
// ✅ 推荐：缓存 Pointer
auto gmPtr = MakeGlobalPtr(gmTensor);
for (size_t i = 0; i < N; i++) {
    auto tile = ZippedDivided(gmPtr, tileA, MakeCoord(i, 0));
    Process(tile);
}

// ❌ 不推荐：重复构造 Pointer
for (size_t i = 0; i < N; i++) {
    auto gmPtr = MakeGlobalPtr(gmTensor);  // 重复构造
    auto tile = ZippedDivided(gmPtr, tileA, MakeCoord(i, 0));
    Process(tile);
}
```

### 3. 使用正确的 Pointer 类型

```cpp
// ✅ 推荐：使用对应的 Pointer 类型
auto gmPtr = MakeGlobalPtr(gmTensor);  // GM → GlobalPointer
auto l1Ptr = MakeL1Ptr(l1Tensor);      // L1 → L1Pointer

// ❌ 不推荐：类型不匹配
// 不要混用不同 Buffer 的 Pointer
```

## 常见错误

### 错误 1：Pointer 类型不匹配

```cpp
// ❌ 错误：Pointer 类型与 Buffer 不匹配
auto gmPtr = MakeGlobalPtr(gmTensor);
auto l1Tile = LocalTile(gmPtr, tile, coord);  // Global Pointer 用于 L1！

// ✅ 正确：使用对应的 Pointer
auto l1Ptr = MakeL1Ptr(l1Tensor);
auto l1Tile = LocalTile(l1Ptr, tile, coord);
```

### 错误 2：Pointer 越界

```cpp
// ❌ 错误：Pointer 偏移越界
auto ptr = MakeGlobalPtr(gmTensor);
auto value = *(ptr + 1000000);  // 越界！

// ✅ 正确：检查偏移范围
size_t offset = 1024;
if (offset < gmTensor.GetSize()) {
    auto value = *(ptr + offset);
}
```

### 错误 3：未初始化 Pointer

```cpp
// ❌ 错误：使用未初始化的 Pointer
decltype(MakeGlobalPtr(gmTensor)) ptr;  // 未初始化
auto value = *ptr;  // 错误！

// ✅ 正确：初始化 Pointer
auto ptr = MakeGlobalPtr(gmTensor);
auto value = *ptr;
```

## 指针与 Tensor 对比

| 特性 | Tensor | Pointer |
|-----|--------|---------|
| 类型安全 | ✅ 高 | ✅ 高 |
| 地址管理 | 自动 | 自动 |
| 切分操作 | ✅ 支持 | ✅ 支持 |
| 迭代访问 | ❌ 不支持 | ✅ 支持 |
| 偏移操作 | ❌ 不支持 | ✅ 支持 |
| 适用场景 | 数据搬运和计算 | 高级切分和访问 |

## 总结

### 核心要点

1. **Pointer 类型**：
   - `MakeGlobalPtr`：GM 指针
   - `MakeL1Ptr`：L1 指针
   - `MakeL0APtr`/`MakeL0BPtr`/`MakeL0CPtr`：L0 指针

2. **主要用途**：
   - 配合 Tile 切分
   - 指针迭代访问
   - 多核并行处理

3. **性能建议**：
   - 缓存 Pointer
   - 使用正确的类型
   - 避免越界访问

### 最佳实践

- ✅ 优先使用 Pointer 进行切分操作
- ✅ 缓存 Pointer 避免重复构造
- ✅ 使用正确的 Pointer 类型
- ✅ 检查偏移范围防止越界

---

**相关文档**：
- [Tile 操作接口](../03_tiling_partitioning/tile_operations.md)
- [ZippedDivided 切分](../03_tiling_partitioning/zipped_divided.md)
- [LocalTile 切分](../03_tiling_partitioning/local_tile.md)
