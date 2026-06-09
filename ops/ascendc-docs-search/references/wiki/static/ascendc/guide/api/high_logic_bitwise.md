---
title: AscendC 高阶逻辑与位运算API
ID: wiki_static_ascendc_guide_api_high_logic_bitwise
tags: [ascendc, api, logic, bitwise, where]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/LogicalNot.md", "raw/static/ascendc/asc-devkit/docs/api/context/LogicalAnd.md", "raw/static/ascendc/asc-devkit/docs/api/context/LogicalOr.md", "raw/static/ascendc/asc-devkit/docs/api/context/LogicalXor.md", "raw/static/ascendc/asc-devkit/docs/api/context/LogicalAnds.md", "raw/static/ascendc/asc-devkit/docs/api/context/LogicalOrs.md", "raw/static/ascendc/asc-devkit/docs/api/context/BitwiseNot.md", "raw/static/ascendc/asc-devkit/docs/api/context/BitwiseAnd.md", "raw/static/ascendc/asc-devkit/docs/api/context/BitwiseOr.md", "raw/static/ascendc/asc-devkit/docs/api/context/BitwiseXor.md", "raw/static/ascendc/asc-devkit/docs/api/context/Where.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 高阶逻辑与位运算API

高阶逻辑与位运算API对 LocalTensor 逐元素执行逻辑运算、按位运算和条件选择。**LogicalXxx** 产生逻辑（bool）结果，**BitwiseXxx** 产生整数按位结果，**Where** 根据条件从两个源操作数中选择元素。所有接口共享 sharedTmpBuffer 调用模式。

## API 总览

| 接口 | 运算 | 结果类型 | 平台限制 |
|------|------|----------|----------|
| LogicalNot | `dst = !src` | uint8_t(bool) | 通用 |
| LogicalAnd | `dst = src0 && src1` | uint8_t(bool) | 通用 |
| LogicalOr | `dst = src0 || src1` | uint8_t(bool) | 通用 |
| LogicalXor | `dst = src0 xor src1` | uint8_t(bool) | 通用 |
| LogicalAnds | `dst = src && scalar` | uint8_t(bool) | 通用 |
| LogicalOrs | `dst = src || scalar` | uint8_t(bool) | 通用 |
| BitwiseNot | `dst = ~src` | 整数 | 950PR only |
| BitwiseAnd | `dst = src0 & src1` | 整数 | 950PR only |
| BitwiseOr | `dst = src0 | src1` | 整数 | 950PR only |
| BitwiseXor | `dst = src0 ^ src1` | 整数 | 950PR only |
| Where | 条件选择 | 与源同类型 | 通用 |

## 逻辑运算（LogicalXxx）

逻辑运算将输入视为布尔值（非零→true，零→false），输出为 uint8_t 类型（1=true, 0=false）。

```cpp
// 一元逻辑
template <typename T, bool isReuseSource = false>
void LogicalNot(dstBoolTensor, srcTensor, sharedTmpBuffer, calCount);

// 二元逻辑
template <typename T, bool isReuseSource = false>
void LogicalAnd(dstBoolTensor, src0Tensor, src1Tensor, sharedTmpBuffer, calCount);

// 标量逻辑
template <typename T, bool isReuseSource = false>
void LogicalAnds(dstBoolTensor, srcTensor, scalar, sharedTmpBuffer, calCount);
```

- **dstBoolTensor**：`LocalTensor<uint8_t>`，存储布尔结果
- **srcTensor**：half/float 类型输入
- **LogicalAnds/LogicalOrs**：矢量与标量的逻辑运算，标量可为值或 LocalTensor 单点元素

## 按位运算（BitwiseXxx）

按位运算对整数类型的每个比特执行操作，结果类型与输入相同。

> **BitwiseXxx 仅支持 Ascend 950PR/950DT**，不支持 A2/A3/Kirin。

```cpp
template <typename T, bool isReuseSource = false>
void BitwiseAnd(dstTensor, src0Tensor, src1Tensor, sharedTmpBuffer, calCount);
```

- 数据类型：int16_t/uint16_t/int32_t/uint32_t（部分仅 first-n）
- 输入视为整数，逐比特执行与/或/异或/取反

## Where（条件选择）

```cpp
template <typename T, bool isReuseSource = false>
void Where(dstTensor, conditionTensor, src0Tensor, src1Tensor, sharedTmpBuffer, calCount);
```

- **conditionTensor**：`LocalTensor<uint8_t>`，条件掩码
- condition 为 true(1) → 取 src0；condition 为 false(0) → 取 src1
- src0/src1/dst 数据类型相同（half/float）

## 数据类型支持

| 接口 | half | float | int16_t | uint8_t(dst) |
|------|------|-------|---------|-------------|
| LogicalXxx | src | src | — | dst |
| BitwiseXxx | — | — | src/dst | — |
| Where | src/dst | src/dst | — | condition |

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- LogicalXxx：输入 half/float，输出 uint8_t，不可 isReuseSource（类型不同）
- BitwiseXxx：仅 950PR/DT，输入输出同为整数类型
- Where：condition 为 uint8_t，src0/src1/dst 类型必须一致

## 与其他API的关系

- 基础矢量逻辑/位运算（Not/And/Or/Shift）见 [[wiki/static/ascendc/guide/api/vector_logic_bitwise.md]]
- 基础比较与选择（Compare/Select）见 [[wiki/static/ascendc/guide/api/vector_compare_select.md]]
- 高阶数学API见 [[wiki/static/ascendc/guide/api/high_math_trig_exp.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/LogicalNot.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/LogicalAnd.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/LogicalOr.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/LogicalXor.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/BitwiseNot.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/BitwiseAnd.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/BitwiseOr.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/BitwiseXor.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Where.md]]