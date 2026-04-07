# Layout 相关 API 列表

## Layout 构造接口

### 1. MakeLayout

```cpp
template <typename ShapeType, typename StrideType>
__aicore__ inline constexpr auto MakeLayout(
    const ShapeType& shape, 
    const StrideType& stride
);
```

**作用**：根据 Shape 和 Stride 手动构造 Layout

**返回值**：Layout 对象

---

### 2. MakeRowMajorLayout

```cpp
template <typename T>
__aicore__ inline constexpr auto MakeRowMajorLayout(
    size_t row, 
    size_t column
);
```

**作用**：快速构造连续的行优先 Layout

**返回值**：RowMajor Layout 对象

---

### 3. MakeColumnMajorLayout

```cpp
template <typename T>
__aicore__ inline constexpr auto MakeColumnMajorLayout(
    size_t row, 
    size_t column
);
```

**作用**：快速构造连续的列优先 Layout

**返回值**：ColumnMajor Layout 对象

---

### 4. MakeNZLayout

```cpp
template <typename T>
__aicore__ inline constexpr auto MakeNZLayout(
    size_t row, 
    size_t column
);
```

**作用**：快速构造连续的 NZ 分形 Layout

**返回值**：NZ Layout 对象

---

### 5. MakeZNLayout

```cpp
template <typename T>
__aicore__ inline constexpr auto MakeZNLayout(
    size_t row, 
    size_t column
);
```

**作用**：快速构造连续的 ZN 分形 Layout

**返回值**：ZN Layout 对象

---

## Layout 查询接口

### 6. GetShape

```cpp
template <typename LayoutType>
__aicore__ inline constexpr auto GetShape(const LayoutType& layout);
```

**作用**：从 Layout 提取 Shape

**返回值**：Shape 对象

---

### 7. GetStride

```cpp
template <typename LayoutType>
__aicore__ inline constexpr auto GetStride(const LayoutType& layout);
```

**作用**：从 Layout 提取 Stride

**返回值**：Stride 对象

---

### 8. Size

```cpp
template <typename LayoutType>
__aicore__ inline constexpr auto Size(const LayoutType& layout);
```

**作用**：返回 Layout 的总元素个数

**返回值**：size_t

---

### 9. Rank

```cpp
template <typename LayoutType>
__aicore__ inline constexpr auto Rank(const LayoutType& layout);
```

**作用**：返回 Layout 的维度数

**返回值**：size_t

---

## Shape 构造接口

### 10. MakeShape

```cpp
template <typename... Integrals>
__aicore__ inline constexpr auto MakeShape(const Integrals&... dims);
```

**作用**：构造 Shape 对象

**返回值**：Shape 对象

---

## Stride 构造接口

### 11. MakeStride

```cpp
template <typename... Integrals>
__aicore__ inline constexpr auto MakeStride(const Integrals&... strides);
```

**作用**：构造 Stride 对象

**返回值**：Stride 对象

---

## 详细文档

- [Layout 构造接口](../02_tensor_definition/layout_construction.md)
- [Shape 和 Stride 定义](../02_tensor_definition/shape_and_stride.md)
- [返回目录](../README.md)
