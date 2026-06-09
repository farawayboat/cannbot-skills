---
title: AscendC SIMT 数学函数API
ID: wiki_static_ascendc_guide_api_simt_math
tags: [ascendc, api, simt, math, sinf, cosf, expf, sqrtf]
sources: ["raw/static/ascendc/asc-devkit/docs/api/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC SIMT 数学函数API

SIMT 数学函数提供三角、指数/对数、平方根/幂等运算，支持 float（f后缀）和 half（h/h2前缀）两种精度。

## 三角函数

| 接口 | 功能 |
|------|------|
| sinf / hsin / h2sin | 正弦值 |
| cosf / hcos / h2cos | 余弦值 |
| sincosf | 同时获取正弦和余弦 |
| tanf | 正切值 |
| sinpif / cospif / tanpif / sincospif | 输入×π的三角函数 |
| asinf / acosf / atanf / atan2f | 反三角函数 |
| asinhf / acoshf / atanhf | 反双曲函数 |
| sinhf / coshf / tanhf / htanh / h2tanh | 双曲函数 |

## 指数与对数

| 接口 | 功能 |
|------|------|
| expf / hexp / h2exp | e^x |
| exp2f / hexp2 / h2exp2 | 2^x |
| exp10f / hexp10 / h2exp10 | 10^x |
| expm1f | e^x - 1 |
| logf / hlog / h2log | 自然对数 ln(x) |
| log2f / hlog2 / h2log2 | log₂(x) |
| log10f / hlog10 / h2log10 | log₁₀(x) |
| log1pf | ln(x+1) |
| logbf / ilogbf | 以2为底对数取整（浮点/整数） |
| frexpf / ldexpf | 浮点数分解与组合 |

## 平方根与幂运算

| 接口 | 功能 |
|------|------|
| sqrtf / hsqrt / h2sqrt | 平方根 |
| rsqrtf / hrsqrt / h2rsqrt | 平方根倒数 |
| hrcp / h2rcp | 倒数 |
| powf | x^y |
| cbrtf / rcbrtf | 立方根 / 立方根倒数 |
| hypotf / rhypotf | √(x²+y²) / 其倒数 |
| norm3df / rnorm3df | √(a²+b²+c²) / 其倒数 |
| norm4df / rnorm4df | √(a²+b²+c²+d²) / 其倒数 |
| normf / rnormf | 前n元素平方和平方根 / 其倒数 |

## 比较与算术

| 接口 | 功能 |
|------|------|
| fabsf / __habs | 绝对值 |
| fmaf / __hfma | x×y+z |
| fmaxf / __hmax | 最大值 |
| fminf / __hmin | 最小值 |
| fdimf | 差值（小于0返回0） |
| remquof / fmodf / remainderf | 取余 |
| copysignf | 组合数值与符号 |
| nearbyIntf / nextafterf / scalbnf / scalblnf | 近邻整数 / 下一个浮点值 / 缩放 |

参考文档