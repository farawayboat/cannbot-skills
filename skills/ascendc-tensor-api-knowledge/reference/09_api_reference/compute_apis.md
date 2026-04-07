# Compute 相关 API 列表

## 矩阵计算接口

### 1. Mmad（矩阵乘加）

```cpp
// 无 Bias
template <typename DstTensor, typename SrcATensor, typename SrcBTensor>
__aicore__ inline void Mmad(
    const DstTensor& dst, 
    const SrcATensor& srcA, 
    const SrcBTensor& srcB
);

// 带 Bias
template <typename DstTensor, typename SrcATensor, typename SrcBTensor, typename BiasTensor>
__aicore__ inline void Mmad(
    const DstTensor& dst, 
    const SrcATensor& srcA, 
    const SrcBTensor& srcB,
    const BiasTensor& bias
);
```

**作用**：矩阵乘加运算

**计算公式**：
- `dst = srcA × srcB`（无 Bias）
- `dst = srcA × srcB + bias`（带 Bias）

**Buffer 要求**：
- srcA: L0A（NZ Layout）
- srcB: L0B（NZ/ZN Layout）
- dst: L0C（NZ Layout）
- bias: BiasTable（RowMajor Layout）

---

## L0C 操作接口

### 2. Duplicate

```cpp
template <typename T, typename TensorType>
__aicore__ inline void Duplicate(
    const TensorType& dst, 
    const T& value, 
    const uint32_t count
);
```

**作用**：用指定值初始化 L0C

**示例**：
```cpp
Duplicate(cL0C, half(0), cL0C.GetSize());  // 初始化为 0
```

---

## 详细文档

- [Mmad 详解](../06_cube_compute/mmad_interface.md)
- [L0C Buffer 详解](../06_cube_compute/l0c_buffer.md)
- [累加操作](../06_cube_compute/accumulator.md)
- [返回目录](../README.md)
