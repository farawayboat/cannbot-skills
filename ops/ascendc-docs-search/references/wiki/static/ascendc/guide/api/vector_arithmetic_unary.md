---
title: AscendC 矢量算术运算API（一元）
ID: wiki_static_ascendc_guide_api_vector_arithmetic_unary
tags: [ascendc, api, vector, arithmetic, exp, ln, abs, sqrt, relu]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/Exp.md", "raw/static/ascendc/asc-devkit/docs/api/context/Ln.md", "raw/static/ascendc/asc-devkit/docs/api/context/Abs.md", "raw/static/ascendc/asc-devkit/docs/api/context/Reciprocal.md", "raw/static/ascendc/asc-devkit/docs/api/context/Sqrt.md", "raw/static/ascendc/asc-devkit/docs/api/context/Rsqrt.md", "raw/static/ascendc/asc-devkit/docs/api/context/Relu.md", "raw/static/ascendc/asc-devkit/docs/api/context/LeakyRelu.md"]
created: 2026-06-02
updated: 2026-06-02
---

# AscendC 矢量算术运算API（一元）

一元矢量算术运算API对 LocalTensor 逐元素执行数学变换（指数、对数、绝对值、倒数、开方、激活），结果写入目的操作数。所有接口均为 `__aicore__` 内联函数，在 AI Core Vector 计算单元上执行。

## API 总览

| 接口 | 运算 | 精度配置 | 额外参数 |
|------|------|----------|----------|
| Exp | `dst = e^src` | ExpConfig (3种算法) | 无 |
| Ln | `dst = ln(src)` | LnConfig (3种算法) | 无 |
| Abs | `dst = |src|` | 无 | 无 |
| Reciprocal | `dst = 1/src` | ReciprocalConfig (3种算法) | 无 |
| Sqrt | `dst = √src` | SqrtConfig (5种算法) | 无 |
| Rsqrt | `dst = 1/√src` | RsqrtConfig (5种算法) | 无 |
| Relu | `dst = max(0, src)` | 无 | 无 |
| LeakyRelu | `dst = max(α·src, src)` | 无 | scalarValue(α) |

## 调用模式

所有一元接口共享 3 种调用模式（无 whole tensor 运算符重载）：

### First N Elements

```cpp
template <typename T, const XxxConfig& config = DEFAULT_CONFIG>
void Xxx(dst, src, count);
```

- Exp/Ln/Reciprocal/Sqrt/Rsqrt 有 Config 参数
- Abs/Relu 无 Config 参数
- LeakyRelu 无 Config 但有 scalarValue 参数

### High-Dimensional Mask（逐bit / 连续）

```cpp
template <typename T, bool isSetMask = true, const XxxConfig& config = DEFAULT_CONFIG>
void Xxx(dst, src, mask[], repeatTime, UnaryRepeatParams);  // mask逐bit

template <typename T, bool isSetMask = true, const XxxConfig& config = DEFAULT_CONFIG>
void Xxx(dst, src, mask, repeatTime, UnaryRepeatParams);    // mask连续
```

- `isSetMask=true`：接口内部设置 mask；`isSetMask=false`：外部设置，mask 参数传 MASK_PLACEHOLDER

## 数据类型支持

### 通用平台（Atlas A2/A3、Kirin X90/9030）

| 接口 | half | float | int32_t |
|------|------|-------|---------|
| Exp/Ln | Yes | Yes | — |
| Abs | Yes | Yes | — |
| Reciprocal/Sqrt/Rsqrt | Yes | Yes | — |
| Relu | Yes | Yes | Yes |
| LeakyRelu | Yes | Yes | — |

### Ascend 950PR/Ascend 950DT 扩展

| 接口 | 扩展类型 | 限制 |
|------|----------|------|
| Abs | int8_t, int16_t, int64_t, complex32, complex64 | int8_t/int64_t 仅 first-n |
| Reciprocal | int64_t, uint64_t | uint64_t 仅 first-n |
| Relu | int64_t | 仅 first-n |
| LeakyRelu | — | — |

> Abs 在 950PR/DT 上支持 complex→real 转换：`Abs<half, complex32>` 和 `Abs<float, complex64>`。

## 精度配置详解

### ExpConfig / LnConfig / ReciprocalConfig

共享 3 种算法：

| Algo | 说明 | 精度 |
|------|------|------|
| INTRINSIC（默认） | 单指令 | 1 ulp |
| PRECISION_1ULP_FTZ_TRUE | 同 INTRINSIC | 1 ulp，Subnormal→0 |
| PRECISION_1ULP_FTZ_FALSE | 支持 Subnormal | 1 ulp |

### SqrtConfig / RsqrtConfig

5 种算法：

| Algo | 说明 | 适用类型 | 精度 |
|------|------|----------|------|
| INTRINSIC（默认） | 单指令 | half/float | 1 ulp |
| PRECISION_1ULP_FTZ_TRUE | Subnormal→0 | half/float | 1 ulp |
| FAST_INVERSE | 快速逆算法 | **float only** | 0 ulp（输入∈[0, ~8.5e37]） |
| PRECISION_0ULP_FTZ_FALSE | 同 FAST_INVERSE | **float only** | 0 ulp |
| PRECISION_1ULP_FTZ_FALSE | 支持 Subnormal | half | 1 ulp |

> FAST_INVERSE/0ULP 模式仅支持 float，超范围输入 Sqrt→0, Rsqrt→inf。

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- src 与 dst 数据类型必须一致（Abs 的 complex 形式除外）
- **Exp/Ln**：输入范围无特殊约束
- **Reciprocal**：src=0 时结果未定义；精度低于 Div，需高精度场景用 Div 替代
- **Sqrt/Rsqrt**：非正输入结果未定义；Rsqrt 精度低于 Div+Sqrt 组合
- **Relu**：负值→0，正值不变
- **LeakyRelu**：scalarValue 为负区域斜率α；isSetMask=false 时需外部设置 mask

## 与其他API的关系

- 二元算术 Add/Sub/Mul/Div 见 [[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]]
- 标量算术 Adds/Muls/Subs/Divs/Axpy 见 [[wiki/static/ascendc/guide/api/vector_arithmetic_scalar.md]]
- 融合运算 AddRelu/MulAddDst 等组合了算术与激活，见后续 B9 批次
- 高阶数学 API（表14）提供更丰富的三角/指数/特殊函数，见 B20-B24
- [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]] 定义了 LocalTensor 数据结构

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/Exp.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Ln.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Abs.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Reciprocal.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Sqrt.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Rsqrt.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Relu.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/LeakyRelu.md]]