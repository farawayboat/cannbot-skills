# Pointer 相关 API 列表

## 指针构造接口

### 1. MakeGlobalPtr

```cpp
template <typename TensorType>
__aicore__ inline auto MakeGlobalPtr(const TensorType& tensor);
```

**作用**：构造指向 GM 的迭代器指针

**返回值**：Global Pointer 对象

---

### 2. MakeL1Ptr

```cpp
template <typename TensorType>
__aicore__ inline auto MakeL1Ptr(const TensorType& tensor);
```

**作用**：构造指向 L1 Buffer 的迭代器指针

**返回值**：L1 Pointer 对象

---

### 3. MakeL0APtr

```cpp
template <typename TensorType>
__aicore__ inline auto MakeL0APtr(const TensorType& tensor);
```

**作用**：构造指向 L0A Buffer 的迭代器指针

**返回值**：L0A Pointer 对象

---

### 4. MakeL0BPtr

```cpp
template <typename TensorType>
__aicore__ inline auto MakeL0BPtr(const TensorType& tensor);
```

**作用**：构造指向 L0B Buffer 的迭代器指针

**返回值**：L0B Pointer 对象

---

### 5. MakeL0CPtr

```cpp
template <typename TensorType>
__aicore__ inline auto MakeL0CPtr(const TensorType& tensor);
```

**作用**：构造指向 L0C Buffer 的迭代器指针

**返回值**：L0C Pointer 对象

---

### 6. RecastPtr

```cpp
template <typename DstType, typename SrcType>
__aicore__ inline auto RecastPtr(const SrcType& ptr);
```

**作用**：指针强制类型转换

**返回值**：转换后的指针对象

---

## 详细文档

- [Tensor 构造接口](../02_tensor_definition/tensor_construction.md)
- [返回目录](../README.md)
