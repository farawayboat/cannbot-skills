---
title: AscendC 矢量融合运算API
ID: wiki_static_ascendc_guide_api_vector_fusion
tags: [ascendc, api, vector, fusion, addrelu, mulcast, fusedmuladd]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/CastDequant.md", "raw/static/ascendc/asc-devkit/docs/api/context/AddRelu.md", "raw/static/ascendc/asc-devkit/docs/api/context/AddReluCast.md", "raw/static/ascendc/asc-devkit/docs/api/context/AddDeqRelu.md", "raw/static/ascendc/asc-devkit/docs/api/context/SubRelu.md", "raw/static/ascendc/asc-devkit/docs/api/context/SubReluCast.md", "raw/static/ascendc/asc-devkit/docs/api/context/MulAddDst.md", "raw/static/ascendc/asc-devkit/docs/api/context/MulCast.md", "raw/static/ascendc/asc-devkit/docs/api/context/FusedMulAdd.md", "raw/static/ascendc/asc-devkit/docs/api/context/MulAddRelu.md"]
created: 2026-06-02
updated: 2026-06-02
---

# AscendC 矢量融合运算API

融合运算API将多个基础运算合并为一条指令，减少中间存储和指令调度开销。包括算术+激活融合（AddRelu/SubRelu）、算术+激活+精度转换融合（AddReluCast/SubReluCast/MulCast）、乘加融合（MulAddDst/FusedMulAdd/MulAddRelu）、量化+精度转换融合（CastDequant/AddDeqRelu）。所有接口均为 `__aicore__` 内联函数。

## API 总览

| 接口 | 融合公式 | src/dst同类型 | 额外设置 |
|------|----------|-------------|---------|
| AddRelu | `dst = max(src0+src1, 0)` | Yes | — |
| SubRelu | `dst = max(src0-src1, 0)` | Yes | — |
| AddReluCast | `dst(T) = max(src0+src1, 0)` | No | — |
| SubReluCast | `dst(T) = max(src0-src1, 0)` | No | — |
| MulCast | `dst(T) = src0*src1` | No | — |
| MulAddDst | `dst = src0*src1 + dst` | 可不同 | — |
| FusedMulAdd | `dst = dst*src0 + src1` | Yes | — |
| MulAddRelu | `dst = max(dst*src0+src1, 0)` | Yes | — |
| CastDequant | `dst(T) = Dequant(src(U))` | No | SetDeqScale |
| AddDeqRelu | `dst = max(Deq(src0+src1), 0)` | No | SetDeqScale |

## 算术+激活融合

### AddRelu / SubRelu

```cpp
// First-n
template <typename T> void AddRelu(dst, src0, src1, count);

// Mask逐bit / 连续
template <typename T, bool isSetMask = true>
void AddRelu(dst, src0, src1, mask/mask[], repeatTime, BinaryRepeatParams);
```

- SubRelu 结构与 AddRelu 相同（Sub 替 Add）
- **数据类型**：int16_t/half/float（通用）；950PR/DT扩展 int64_t/uint64_t（仅first-n）
- src/dst 类型必须一致

### AddReluCast / SubReluCast

```cpp
// First-n
template <typename T, typename U> void AddReluCast(LocalTensor<T>& dst, LocalTensor<U>& src0, LocalTensor<U>& src1, uint32_t count);

// Mask逐bit / 连续
template <typename T, typename U, bool isSetMask = true>
void AddReluCast(dst, src0, src1, mask/mask[], repeatTime, BinaryRepeatParams);
```

- T(目的) ≠ U(源)；Cast规则：float→half、half→int8_t、int16_t→int8_t、int64_t→float/int32_t
- 溢出按饱和处理
- **数据类型**：A2/A3 — dst=int8_t/half, src=int16_t/half/float；950PR/DT扩展 src=int64_t(仅first-n)

## 乘加融合

### MulAddDst

`dst[i] = src0[i] * src1[i] + dst[i]`（dst同时为输入和输出）

- **数据类型**：half/float（通用）；950PR/DT扩展 int64_t/uint64_t（仅first-n）
- 支持 src≠dst：half×half→float（PAR=64），但此组合**不允许**地址重叠

### FusedMulAdd

`dst[i] = dst[i] * src0[i] + src1[i]`

- dst为输入/输出双重角色
- **数据类型**：half/float（通用）；950PR/DT扩展 bfloat16_t/int64_t/uint64_t；Kirin X90/9030支持half/float
- src/dst类型必须一致

### MulAddRelu

`dst[i] = max(dst[i] * src0[i] + src1[i], 0)` — FusedMulAdd + ReLU

- **数据类型**：half/float（950PR/DT + A2/A3）；950PR/DT扩展 int64_t/uint64_t（仅first-n）
- **不支持 Kirin**

## 乘+Cast融合

### MulCast

`dst(T) = src0(U) * src1(U)` — 乘法+随路精度转换

- **数据类型**：A2/A3 — dst=int8_t/uint8_t, src=half；950PR/DT扩展 dst=int32_t/float, src=int64_t
- Cast规则：half→int8_t/uint8_t（CAST_NONE, 饱和）；int64_t→float/int32_t

## 量化融合

### CastDequant

量化+精度转换。int16_t→int8_t/uint8_t/half 或 int32_t→half

```cpp
template <typename T, typename U, bool isVecDeq = true, bool halfBlock = true>
void CastDequant(dst, src, count/mask+repeatParams);
```

- **必须先调用 SetDeqScale** 设置量化参数
- `isVecDeq=true`：向量量化，使用16组scale/offset/signMode
- `isVecDeq=false`：标量量化
- `halfBlock=true`：int8_t/uint8_t存入低半块；`halfBlock=false`：存入高半块
- **数据类型**：dst=int8_t/uint8_t/half, src=int16_t/int32_t

### AddDeqRelu

加+反量化+ReLU：`dst = max(Deq(src0+src1), 0)`

- Deq公式：`round(x * DeqScale / 2^17) * 2^17`
- **必须先调用 SetDeqScale**
- **数据类型**：dst=half, src=int32_t（固定组合）
- **不支持地址重叠**

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- TPosition：VECIN/VECCALC/VECOUT
- src/dst位宽不同时，mask以较大类型为准
- 950PR/DT 的 int64_t/uint64_t 仅支持 first-n（不支持高维mask）
- 950PR/DT 的 first-n 中 isSetMask 不生效
- CastDequant/AddDeqRelu 必须先 SetDeqScale

## 与其他API的关系

- 基础 Add/Sub/Mul/Div 见 [[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]]
- 基础 Relu/LeakyRelu 见 [[wiki/static/ascendc/guide/api/vector_arithmetic_unary.md]]
- 精度转换 Cast 见 [[wiki/static/ascendc/guide/api/vector_cast.md]]
- 数据搬运 DataCopy（含随路量化/激活）见 [[wiki/static/ascendc/guide/api/data_copy.md]]
- [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]] 定义了 LocalTensor

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/CastDequant.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/AddRelu.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/AddReluCast.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/AddDeqRelu.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/SubRelu.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/SubReluCast.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/MulAddDst.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/MulCast.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/FusedMulAdd.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/MulAddRelu.md]]