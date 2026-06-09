---
title: AscendC 矢量精度转换API
ID: wiki_static_ascendc_guide_api_vector_cast
tags: [ascendc, api, vector, cast, reinterpretcast, precision-conversion]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/Cast.md", "raw/static/ascendc/asc-devkit/docs/api/context/ReinterpretCast.md"]
created: 2026-06-02
updated: 2026-06-02
---

# AscendC 矢量精度转换API

精度转换API提供两种机制：**Cast** 对 LocalTensor 逐元素做数据类型转换（附带舍入模式控制），**ReinterpretCast** 对同一 LocalTensor 重解释内存布局（不改内存内容）。所有接口均为 `__aicore__` 内联函数。

## API 总览

| 接口 | 功能 | 调用方式 |
|------|------|----------|
| Cast | 逐元素数据类型转换（half/float/int32_t/bfloat16_t等互转） | First-n + Mask |
| ReinterpretCast | 重解释内存布局（不改数据，仅改变类型视角） | LocalTensor方法 |

## Cast 详解

### RoundMode 舍入模式

| 值 | 含义 | 适用场景 |
|-----|------|----------|
| CAST_NONE | 无舍入（有精度损失时等同RINT，无损失时不舍入） | 无损转换 |
| CAST_RINT | 四舍六入五成双（银行家舍入） | 默认舍入 |
| CAST_FLOOR | 向负无穷舍入 | 取整 |
| CAST_CEIL | 向正无穷舍入 | 取整 |
| CAST_ROUND | 四舍五入 | 近似 |
| CAST_TRUNC | 向零舍入 | 截断 |
| CAST_ODD | Von Neumann舍入（最近邻奇数） | 特殊需求 |
| CAST_HYBRID | 随机舍入（hif8输出特指） | 950PR/DT |

### 调用模式

```cpp
// First-n
template <typename T, typename U>
void Cast(LocalTensor<T>& dst, LocalTensor<U>& src, const RoundMode& roundMode, uint32_t count);

// Mask逐bit
template <typename T, typename U, bool isSetMask = true>
void Cast(dst, src, roundMode, mask[], repeatTime, UnaryRepeatParams);

// Mask连续
template <typename T, typename U, bool isSetMask = true>
void Cast(dst, src, roundMode, mask, repeatTime, UnaryRepeatParams);
```

- T：目的类型；U：源类型
- src/dst位宽不同时，计算参数以sizeof较大的类型为准

### 数据类型转换矩阵

#### 通用平台（Atlas A2/A3、Kirin X90/9030）

| 源→目的 | 支持的RoundMode |
|---------|-----------------|
| half→int32_t | RINT/FLOOR/CEIL/ROUND/TRUNC |
| half→int16_t | RINT/FLOOR/CEIL/ROUND/TRUNC |
| half→float | NONE |
| half→int8_t | RINT/FLOOR/CEIL/ROUND/TRUNC/NONE |
| half→uint8_t | RINT/FLOOR/CEIL/ROUND/TRUNC/NONE |
| half→int4b_t | RINT/FLOOR/CEIL/ROUND/TRUNC/NONE |
| float→float | RINT/FLOOR/CEIL/ROUND/TRUNC |
| float→int32_t | RINT/FLOOR/CEIL/ROUND/TRUNC |
| float→half | RINT/FLOOR/CEIL/ROUND/TRUNC/ODD/NONE |
| float→int64_t | RINT/FLOOR/CEIL/ROUND/TRUNC |
| float→int16_t | RINT/FLOOR/CEIL/ROUND/TRUNC |
| float→bfloat16_t | RINT/FLOOR/CEIL/ROUND/TRUNC |
| bfloat16_t→float | NONE |
| bfloat16_t→int32_t | RINT/FLOOR/CEIL/ROUND/TRUNC |
| int4b_t→half | NONE |
| uint8_t→half | NONE |
| int8_t→half | NONE |
| int16_t→half | RINT/FLOOR/CEIL/ROUND/TRUNC/NONE |
| int16_t→float | NONE |
| int32_t→float | RINT/FLOOR/CEIL/ROUND/TRUNC/NONE |
| int32_t→int16_t | NONE |
| int32_t→int64_t | NONE |
| int64_t→float | RINT/FLOOR/CEIL/ROUND/TRUNC |

#### Kirin X90/9030 受限RoundMode

| 源→目的 | 仅支持 |
|---------|--------|
| half→uint8_t | CEIL |
| half→int32_t | FLOOR |
| float→bfloat16_t | ROUND |
| int32_t→float | CEIL |
| bfloat16_t→float | NONE |

#### Ascend 950PR/950DT 扩展

额外支持：float→hifloat8_t(HYBRID)、float→fp8_e4m3fn_t(RINT)、float→fp8_e5m2_t(RINT)、half→bfloat16_t、bfloat16_t→fp4x2_e2m1_t/fp4x2_e1m2_t、hifloat8_t→float/half、fp8类型→float、complex32→complex64、double→float/bfloat16_t/int32_t/int64_t(TRUNC only)

> complex32/complex64、double、fp8类型仅支持first-n接口。

### 特殊约束

- **int4b_t**：占半个字节，需先用 ReinterpretCast 转换后再调用 Cast；mask连续模式/count必须为偶数
- **int32_t→half**：roundMode不生效，需配合 `SetDeqScale` 设置量化参数；输出公式：src / 2^17 * scale * 2^17
- **half/uint8_t→uint8_t**：负数输入被视为0
- **int16_t→uint32_t**：负数输入默认转换为0
- 溢出按饱和处理（窄位宽目标类型）
- 地址重叠：窄→宽可能导致结果错误

## ReinterpretCast 详解

```cpp
template <typename CAST_T>
LocalTensor<CAST_T> ReinterpretCast() const;
```

- **功能**：对同一 LocalTensor 重新解释内存布局，不改变实际数据内容
- **CAST_T**：任意 AscendC 支持的数据类型
- **用途**：在 Cast 之前将 int4b_t 重解释为可操作类型；在 And/Or 中将 int32_t/uint32_t 重解释为 int16_t/uint16_t 以绕过 mask 限制
- **平台**：950PR/DT、A3、A2

```cpp
// 典型用法：int4b_t→half
auto dstTmp = dstLocal.ReinterpretCast<AscendC::int4b_t>();
AscendC::Cast<AscendC::int4b_t, half>(dstTmp, srcLocal, AscendC::RoundMode::CAST_CEIL, mask, 1, {1, 1, 2, 8});
```

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- TPosition：VECIN/VECCALC/VECOUT
- isSetMask=false：需外部 SetMaskNorm/SetMaskCount + SetVectorMask
- 950PR/DT 的 first-n 中 isSetMask 不生效

## 与其他API的关系

- 标量Cast（ScalarCast）见 [[wiki/static/ascendc/guide/api/scalar_compute.md]]
- 数据搬运中的随路精度转换见 [[wiki/static/ascendc/guide/api/data_copy.md]]
- 融合运算 CastDequant/AddReluCast/SubReluCast/MulCast 组合了 Cast 与其他运算，见 B9 批次
- [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]] 定义了 LocalTensor

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/Cast.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ReinterpretCast.md]]