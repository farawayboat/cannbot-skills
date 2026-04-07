# Tensor 相关 API 列表

## TensorTrait 构造接口

### 1. MakeTensorTrait

```cpp
template <typename T, TPosition position, typename LayoutType>
__aicore__ inline constexpr auto MakeTensorTrait(const LayoutType& layout);
```

**作用**：构造 TensorTrait 对象

**模板参数**：
- `T`：数据类型
- `position`：Buffer 位置
- `LayoutType`：Layout 类型

**返回值**：TensorTrait 对象

---

## GlobalTensor 接口

### 2. GlobalTensor

```cpp
template <typename TensorTraitType>
class GlobalTensor {
public:
    void SetGlobalBuffer(__gm__ void* buffer);
    auto GetLayout() const;
};
```

**作用**：GM 上的张量对象

**主要方法**：
- `SetGlobalBuffer`：设置 GM 地址

---

## LocalTensor 接口

### 3. LocalTensor

```cpp
template <typename TensorTraitType>
class LocalTensor {
public:
    void SetTensorTrait(const TensorTraitType& trait);
    auto GetLayout() const;
    size_t GetSize() const;
};
```

**作用**：Local Buffer 上的张量对象

**主要方法**：
- `SetTensorTrait`：设置 TensorTrait
- `GetSize`：获取总元素数

---

## 辅助接口

### 4. MakeGlobalPtr

```cpp
template <typename TensorType>
__aicore__ inline auto MakeGlobalPtr(const TensorType& tensor);
```

**作用**：构造 GM 指针迭代器

**返回值**：Global Pointer 对象

---

### 5. MakeL1Ptr

```cpp
template <typename TensorType>
__aicore__ inline auto MakeL1Ptr(const TensorType& tensor);
```

**作用**：构造 L1 指针迭代器

**返回值**：L1 Pointer 对象

---

### 6. MakeL0APtr

```cpp
template <typename TensorType>
__aicore__ inline auto MakeL0APtr(const TensorType& tensor);
```

**作用**：构造 L0A 指针迭代器

**返回值**：L0A Pointer 对象

---

## 详细文档

- [Tensor 构造接口](../02_tensor_definition/tensor_construction.md)
- [NPU 存储层次](../01_fundamentals/memory_hierarchy.md)
- [返回目录](../README.md)
