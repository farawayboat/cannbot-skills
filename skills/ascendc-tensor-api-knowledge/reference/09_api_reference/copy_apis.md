# Copy 相关 API 列表

## 数据搬运接口

### 1. DataCopy（GM ↔ L1）

```cpp
template <typename DstTensor, typename SrcTensor>
__aicore__ inline void DataCopy(
    const DstTensor& dst, 
    const SrcTensor& src
);
```

**作用**：GM ↔ L1 数据搬运

**支持**：
- GM → A1/B1/C1
- L1 → C2/BiasTable
- 格式转换（RowMajor ↔ NZ）

---

### 2. LoadData（L1 → L0）

```cpp
template <typename DstTensor, typename SrcTensor>
__aicore__ inline void LoadData(
    const DstTensor& dst, 
    const SrcTensor& src
);
```

**作用**：L1 → L0A/L0B 数据搬运

**支持**：
- A1 → A2
- B1 → B2
- 格式保持（NZ ↔ NZ）

---

### 3. FixPipe（L0C → GM）

```cpp
template <typename DstTensor, typename SrcTensor>
__aicore__ inline void FixPipe(
    const DstTensor& dst, 
    const SrcTensor& src
);
```

**作用**：L0C → GM 数据写回

**支持**：
- L0C → GM
- 格式转换（NZ → RowMajor）
- 量化（float → int8/half）

---

## 详细文档

- [DataCopy 详解](../04_data_movement_gm2l1/data_copy_gm2l1.md)
- [LoadData 详解](../05_data_movement_l12l0/load_data.md)
- [FixPipe 详解](../07_data_movement_l0c2gm/fixpipe.md)
- [返回目录](../README.md)
