---
title: AscendC 高阶数学API（三角函数与指数/对数/幂）
ID: wiki_static_ascendc_guide_api_high_math_trig_exp
tags: [ascendc, api, math, trig, exp, log, power]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/Acos.md", "raw/static/ascendc/asc-devkit/docs/api/context/Acosh.md", "raw/static/ascendc/asc-devkit/docs/api/context/Asin.md", "raw/static/ascendc/asc-devkit/docs/api/context/Asinh.md", "raw/static/ascendc/asc-devkit/docs/api/context/Atan.md", "raw/static/ascendc/asc-devkit/docs/api/context/Atanh.md", "raw/static/ascendc/asc-devkit/docs/api/context/Cos.md", "raw/static/ascendc/asc-devkit/docs/api/context/Cosh.md", "raw/static/ascendc/asc-devkit/docs/api/context/Sin.md", "raw/static/ascendc/asc-devkit/docs/api/context/Sinh.md", "raw/static/ascendc/asc-devkit/docs/api/context/Tan.md", "raw/static/ascendc/asc-devkit/docs/api/context/Tanh.md", "raw/static/ascendc/asc-devkit/docs/api/context/Exp-82.md", "raw/static/ascendc/asc-devkit/docs/api/context/Log-80.md", "raw/static/ascendc/asc-devkit/docs/api/context/Power.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 高阶数学API（三角函数与指数/对数/幂）

高阶数学API对 LocalTensor 逐元素执行三角函数、指数、对数、幂运算，结果写入目的操作数。与基础API（Exp/Ln）不同，高阶版本使用 **sharedTmpBuffer + calCount** 调用模式，需要临时空间存储中间变量。所有接口均为 `__aicore__` 内联函数。

## API 总览

| 接口 | 运算 | 对应表编号 |
|------|------|-----------|
| Acos / Acosh | 反余弦 / 双曲反余弦 | B20 |
| Asin / Asinh | 反正弦 / 双曲反正弦 | B20 |
| Atan / Atanh | 反正切 / 双曲反正切 | B20 |
| Cos / Cosh | 余弦 / 双曲余弦 | B20 |
| Sin / Sinh | 正弦 / 双曲正弦 | B20 |
| Tan / Tanh | 正切 / 双曲正切 | B20 |
| Exp（高阶版） | 自然指数 e^x | B21 |
| Log | 以e/2/10为底对数 | B21 |
| Power | 幂运算 x^n | B21 |

> 高阶版 Exp（表14条目 Exp-82）与基础版 Exp（表3条目）接口名相同但调用模式不同，高阶版使用 sharedTmpBuffer。

## 调用模式

所有高阶数学API共享以下4种调用模式，模板参数 `isReuseSource` 控制是否允许原地复用源操作数：

### 通过 sharedTmpBuffer 传入临时空间

```cpp
// 部分元素参与计算
template <typename T, bool isReuseSource = false>
__aicore__ inline void Xxx(dstTensor, srcTensor, sharedTmpBuffer, calCount);

// 全部元素参与计算
template <typename T, bool isReuseSource = false>
__aicore__ inline void Xxx(dstTensor, srcTensor, sharedTmpBuffer);
```

### 接口框架申请临时空间

```cpp
// 部分元素参与计算
template <typename T, bool isReuseSource = false>
__aicore__ inline void Xxx(dstTensor, srcTensor, calCount);

// 全部元素参与计算
template <typename T, bool isReuseSource = false>
__aicore__ inline void Xxx(dstTensor, srcTensor);
```

- **sharedTmpBuffer**：`LocalTensor<uint8_t>`，用于存储中间变量
- **calCount**：参与计算的元素数量
- **isReuseSource**：true 时允许 src 与 dst 地址相同（原地运算）

## 临时空间计算

每个接口提供对应的 `GetXxxMaxMinTmpSize` 函数计算所需临时空间大小：

```cpp
// 获取最大/最小临时空间
void GetXxxMaxMinTmpSize(int32_t元素个数, uint32_t& maxValue, uint32_t& minValue);
```

- 推荐使用最大值预留空间，确保所有数据量都能处理
- 若临时空间不足，接口内部会自动分批处理（但性能降低）

## 数据类型支持

### 通用平台（Atlas A2/A3、Kirin X90/9030、Ascend 950PR/DT）

| 接口 | half | float |
|------|------|-------|
| 三角函数族（Acos~Tanh） | Yes | Yes |
| Exp（高阶版） | Yes | Yes |
| Log | Yes | Yes |
| Power | Yes | Yes |

> 所有高阶数学API均支持 half 和 float，不支持 int 类型。

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- src 与 dst 数据类型必须一致（isReuseSource=true 时地址相同）
- **Acos/Asin**：输入范围 [-1, 1]，超出范围结果未定义
- **Atan**：输入无范围限制，输出范围 [-π/2, π/2]
- **Tan**：避免输入接近 ±π/2，否则结果溢出
- **Exp**：大输入值可能导致溢出为 inf
- **Log**：非正输入结果未定义
- **Power**：指数为0时结果为1，底数为0且负指数结果未定义

## 与其他API的关系

- 基础一元算术 Exp/Ln/Abs/Sqrt 等见 [[wiki/static/ascendc/guide/api/vector_arithmetic_unary.md]]
- 高阶数学取整/判断类见 [[wiki/static/ascendc/guide/api/high_math_round.md]]
- 高阶逻辑/位运算见 [[wiki/static/ascendc/guide/api/high_logic_bitwise.md]]
- [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]] 定义了 LocalTensor

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/Acos.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Acosh.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Asin.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Asinh.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Atan.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Atanh.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Cos.md]]
- [[raw/ascendc/asc-devkit/docs/api/context/Cosh.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Sin.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Sinh.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Tan.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Tanh.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Exp-82.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Log-80.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Power.md]]