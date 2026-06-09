---
title: AscendC 高阶杂项数学API
ID: wiki_static_ascendc_guide_api_high_misc
tags: [ascendc, api, cumsum, fma, erf, xor]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/CumSum.md", "raw/static/ascendc/asc-devkit/docs/api/context/Fma接口.md", "raw/static/ascendc/asc-devkit/docs/api/context/SinCos接口.md", "raw/static/ascendc/asc-devkit/docs/api/context/Digamma.md", "raw/static/ascendc/asc-devkit/docs/api/context/Erf.md", "raw/static/ascendc/asc-devkit/docs/api/context/Erfc.md", "raw/static/ascendc/asc-devkit/docs/api/context/Lgamma.md", "raw/static/ascendc/asc-devkit/docs/api/context/Xor-83.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 高阶杂项数学API

杂项高阶数学API涵盖累加、融合乘加、三角联合计算、特殊函数等运算。所有接口共享 sharedTmpBuffer 调用模式。

## API 总览

| 接口 | 运算 | 说明 |
|------|------|------|
| CumSum | 行/列累加 | 按行或按列依次累加 |
| Fma | `dst = src0*src1 + src2` | 融合乘加（三元运算） |
| SinCos | 正弦+余弦联合 | 同时输出 sin 和 cos |
| Digamma | gamma函数对数导数 | ψ(x) = d/dx ln Γ(x) |
| Erf | 误差函数 | 高斯误差函数 erf(x) |
| Erfc | 互补误差函数 | erfc(x) = 1 - erf(x) |
| Lgamma | gamma函数绝对值对数 | ln |Γ(x)| |
| Xor（高阶版） | 按位异或 | 高阶版与基础版Xor同名但调用模式不同 |

## 调用模式

所有接口共享4种调用模式：

```cpp
// sharedTmpBuffer + calCount
template <typename T, bool isReuseSource = false>
void Xxx(dst, src..., sharedTmpBuffer, calCount);

// 框架申请 + calCount
template <typename T, bool isReuseSource = false>
void Xxx(dst, src..., calCount);
```

### CumSum 特殊参数

CumSum 需指定累加方向：

```cpp
template <typename T, bool isReuseSource = false>
void CumSum(dstTensor, srcTensor, sharedTmpBuffer, calCount, bool isRowScan);
```

- **isRowScan=true**：按行累加（每行内从左到右累加）
- **isRowScan=false**：按列累加（每列内从上到下累加）

### Fma 特殊参数

Fma 是三元运算（融合乘加）：

```cpp
template <typename T, bool isReuseSource = false>
void Fma(dstTensor, src0Tensor, src1Tensor, src2Tensor, sharedTmpBuffer, calCount);
```

### SinCos 特殊参数

SinCos 同时输出两个结果：

```cpp
template <typename T, bool isReuseSource = false>
void SinCos(sinDstTensor, cosDstTensor, srcTensor, sharedTmpBuffer, calCount);
```

## 数据类型支持

| 接口 | half | float |
|------|------|-------|
| CumSum | Yes | Yes |
| Fma | Yes | Yes |
| SinCos | Yes | Yes |
| Digamma | — | Yes |
| Erf/Erfc | Yes | Yes |
| Lgamma | — | Yes |
| Xor | int16_t | int32_t |

> Digamma/Lgamma 仅支持 float。Xor 支持整数类型。

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- **CumSum**：isRowScan 控制累加方向，结果维度与输入相同
- **Fma**：`dst = src0 * src1 + src2`，isReuseSource=true 时 dst 可与 src2 相同
- **SinCos**：两个目的操作数分别存储 sin 和 cos 结果
- **Erf/Erfc**：Erf 为高斯误差函数，Erfc 为互补误差函数，erfc(x) = 1 - erf(x)
- **Digamma**：输入为正实数时结果稳定，负值或零附近可能溢出
- **Lgamma**：输入为正实数，负整数输入结果未定义

## 与其他API的关系

- 三角/指数/对数见 [[wiki/static/ascendc/guide/api/high_math_trig_exp.md]]
- 取整/判断类见 [[wiki/static/ascendc/guide/api/high_math_round.md]]
- 基础融合运算 AddRelu/MulAddDst 见 [[wiki/static/ascendc/guide/api/vector_fusion.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/CumSum.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Erf.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Erfc.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Lgamma.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Digamma.md]]