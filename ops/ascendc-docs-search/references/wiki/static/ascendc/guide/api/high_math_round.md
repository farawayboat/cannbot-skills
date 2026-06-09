---
title: AscendC 高阶数学API（取整与判断）
ID: wiki_static_ascendc_guide_api_high_math_round
tags: [ascendc, api, math, ceil, floor, round, sign, isfinite]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/Ceil.md", "raw/static/ascendc/asc-devkit/docs/api/context/Floor.md", "raw/static/ascendc/asc-devkit/docs/api/context/Round.md", "raw/static/ascendc/asc-devkit/docs/api/context/Sign.md", "raw/static/ascendc/asc-devkit/docs/api/context/Trunc.md", "raw/static/ascendc/asc-devkit/docs/api/context/Frac.md", "raw/static/ascendc/asc-devkit/docs/api/context/IsFinite.md", "raw/static/ascendc/asc-devkit/docs/api/context/IsNan接口.md", "raw/static/ascendc/asc-devkit/docs/api/context/IsInf接口.md", "raw/static/ascendc/asc-devkit/docs/api/context/Rint接口.md", "raw/static/ascendc/asc-devkit/docs/api/context/Fmod.md", "raw/static/ascendc/asc-devkit/docs/api/context/Hypot.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 高阶数学API（取整与判断）

取整与判断类高阶数学API对 LocalTensor 逐元素执行取整、符号判断、数值特性检测等运算。所有接口共享 **sharedTmpBuffer + calCount** 调用模式，需要临时空间存储中间变量。

## API 总览

| 接口 | 运算 | 说明 |
|------|------|------|
| Ceil | `dst = ceil(src)` | 向正无穷取整 |
| Floor | `dst = floor(src)` | 向负无穷取整 |
| Round | `dst = round(src)` | 四舍五入取整 |
| Trunc | `dst = trunc(src)` | 向零取整 |
| Frac | `dst = frac(src)` | 取小数部分 |
| Sign | `dst = sign(src)` | 返回符号（-1/0/1） |
| Rint | `dst = rint(src)` | 取最接近整数值 |
| IsFinite | `dst = isfinite(src)` | 判断是否非NaN非±INF |
| IsNan | `dst = isnan(src)` | 判断是否为NaN |
| IsInf | `dst = isinf(src)` | 判断是否为±INF |
| Fmod | `dst = fmod(src0, src1)` | 浮点取余 |
| Hypot | `dst = hypot(src0, src1)` | 平方和的平方根 |

## 调用模式

所有接口共享4种调用模式（与三角函数族一致）：

```cpp
// sharedTmpBuffer传入 + 部分元素
template <typename T, bool isReuseSource = false>
void Xxx(dst, src, sharedTmpBuffer, calCount);

// sharedTmpBuffer传入 + 全部元素
template <typename T, bool isReuseSource = false>
void Xxx(dst, src, sharedTmpBuffer);

// 框架申请 + 部分元素
template <typename T, bool isReuseSource = false>
void Xxx(dst, src, calCount);

// 框架申请 + 全部元素
template <typename T, bool isReuseSource = false>
void Xxx(dst, src);
```

- 一元接口（Ceil/Floor/Round/Trunc/Frac/Sign/Rint/IsFinite/IsNan/IsInf）：src → dst
- 二元接口（Fmod/Hypot）：src0、src1 → dst，增加一个源操作数参数
- IsFinite/IsNan/IsInf：输出为 uint8_t 类型的布尔结果

## 临时空间计算

每个接口提供 `GetXxxMaxMinTmpSize` 函数。推荐预留最大值确保性能。

## 数据类型支持

| 接口 | half | float |
|------|------|-------|
| Ceil/Floor/Round/Trunc/Frac/Rint | Yes | Yes |
| Sign | Yes | Yes |
| IsFinite/IsNan/IsInf | Yes | Yes |
| Fmod | Yes | Yes |
| Hypot | Yes | Yes |

> IsFinite/IsNan/IsInf 的 dstTensor 为 `LocalTensor<uint8_t>`，srcTensor 为 half/float。

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- Ceil/Floor/Round/Trunc：结果类型与输入类型相同（浮点截断到整数值，仍为浮点类型）
- Fmod：src1 为0时结果未定义
- Hypot：计算 √(src0² + src1²)，不会中间溢出
- IsFinite：非NaN且非±INF → 输出1，否则输出0
- IsNan：NaN → 输出1，否则输出0
- IsInf：±INF → 输出1，否则输出0

## 与其他API的关系

- 三角/指数/对数/幂运算见 [[wiki/static/ascendc/guide/api/high_math_trig_exp.md]]
- 基础一元算术见 [[wiki/static/ascendc/guide/api/vector_arithmetic_unary.md]]
- 高阶逻辑/位运算见 [[wiki/static/ascendc/guide/api/high_logic_bitwise.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/Ceil.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Floor.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Round.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Sign.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Trunc.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Frac.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/IsFinite.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Fmod.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Hypot.md]]