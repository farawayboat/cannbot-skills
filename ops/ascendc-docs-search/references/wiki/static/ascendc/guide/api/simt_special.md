---
title: AscendC SIMT 特殊函数与判断API
ID: wiki_static_ascendc_guide_api_simt_special
tags: [ascendc, api, simt, erf, gamma, compare, finite]
sources: ["raw/static/ascendc/asc-devkit/docs/api/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC SIMT 特殊函数与判断API

SIMT 特殊函数涵盖误差函数、伽马函数、贝塞尔函数、正态分布等；精度转换提供各种取整方式；比较函数判断浮点数的特殊状态。

## 特殊函数

| 接口 | 功能 |
|------|------|
| erff | 误差函数 |
| erfcf | 互补误差函数 |
| erfinvf | 逆误差函数 |
| erfcinvf | 逆互补误差函数 |
| erfcxf | 缩放互补误差函数 |
| tgammaf | 伽马函数 Γ(x) |
| lgammaf | ln|Γ(x)| |
| cyl_bessel_i0f / cyl_bessel_i1f | 修正圆柱贝塞尔函数I₀/I₁ |
| j0f / j1f / jnf | 第一类贝塞尔函数J₀/J₁/Jₙ |
| y0f / y1f / ynf | 第二类贝塞尔函数Y₀/Y₁/Yₙ |
| normcdff | 标准正态累积分布函数 |
| normcdfinvf | 标准正态累积分布逆函数 |

## 精度转换（取整）

| 接口 | 功能 |
|------|------|
| rintf / hrint / h2rint | 最近整数（偶数优先） |
| lrintf / llrintf | 最近整数（返回 long / long long） |
| roundf | 四舍五入 |
| lroundf / llroundf | 四舍五入（返回 long / long long） |
| floorf / hfloor / h2floor | 向下取整 |
| ceilf / hceil / h2ceil | 向上取整 |
| truncf / htrunc / h2trunc | 截断取整 |

## 比较判断函数

| 接口 | 功能 |
|------|------|
| isfinite | 判断是否为有限数（非inf、非nan） |
| isnan | 判断是否为nan |
| isinf | 判断是否为无穷 |
| __hisnan | 判断half是否为nan |
| __hisinf | 判断half是否为无穷 |

参考文档