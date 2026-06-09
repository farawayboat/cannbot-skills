---
title: AscendC C API Reg矢量算术、比较与逻辑运算
ID: wiki_static_ascendc_guide_api_c_api_reg_vector_arith_cmp_logic
tags: [ascendc, api, c-api, reg-vector, add, compare, and]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/c_api/reg/reg_vector/", "raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md#Reg矢量计算"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC C API Reg矢量算术、比较与逻辑运算

Reg矢量计算API在矢量数据寄存器上直接执行运算，是C API最核心的计算层。本文覆盖算术运算、比较运算和逻辑/位运算三类接口。

## 算术运算

### 基础双目运算

| 接口 | 功能 |
|------|------|
| asc_add | 按元素加法：dst = src0 + src1 |
| asc_sub | 按元素减法：dst = src0 - src1 |
| asc_mul | 按元素乘法：dst = src0 * src1 |
| asc_div | 按元素除法：dst = src0 / src1 |

### 标量混合运算

| 接口 | 功能 |
|------|------|
| asc_add_scalar | 矢量+标量：dst = src + value |
| asc_mul_scalar | 矢量*标量：dst = src * value |
| asc_madd | 乘加融合：dst = src0 * src1 + dst |
| asc_muls | 乘标量+舍入转half |

### 进位/扩展运算

| 接口 | 功能 |
|------|------|
| asc_addc | 带进位加法 |
| asc_subc | 带借位减法 |
| asc_mull | 乘法（溢出部分写入dst1） |

### 单目/融合运算

| 接口 | 功能 |
|------|------|
| asc_neg | 取相反数：dst = -src |
| asc_abs | 逐元素取绝对值 |
| asc_abs_sub | 差的绝对值：dst = |src0 - src1| |
| asc_exp | 逐元素指数 |
| asc_exp_sub | 指数减：dst = exp(src0 - src1) |
| asc_axpy | 标量乘加：dst = src * value + dst |
| asc_max | 逐元素取最大值 |
| asc_min | 逐元素取最小值 |
| asc_max_scalar | 矢量与标量取最大值 |
| asc_min_scalar | 矢量与标量取最小值 |

## 比较运算

比较运算输出结果到掩码寄存器（bit位1=真，0=假）。

### 双目比较

| 接口 | 功能 |
|------|------|
| asc_lt | 逐元素 src0 < src1 |
| asc_le | 逐元素 src0 <= src1 |
| asc_gt | 逐元素 src0 > src1 |
| asc_ge | 逐元素 src0 >= src1 |
| asc_eq | 逐元素 src0 == src1 |
| asc_ne | 逐元素 src0 != src1 |

### 标量比较

| 接口 | 功能 |
|------|------|
| asc_lt_scalar | src < value |
| asc_le_scalar | src <= value |
| asc_gt_scalar | src > value |
| asc_ge_scalar | src >= value |
| asc_eq_scalar | src == value |
| asc_ne_scalar | src != value |

## 逻辑与位运算

### 按位逻辑

| 接口 | 功能 |
|------|------|
| asc_and | 按位与：dst = src0 & src1 |
| asc_or | 按位或：dst = src0 | src1 |
| asc_not | 按位取反：dst = ~src |
| asc_xor | 按位异或：dst = src0 ^ src1 |

### 位移运算

| 接口 | 功能 |
|------|------|
| asc_shiftleft | 每元素按src1对应值左移 |
| asc_shiftleft_scalar | 每元素左移value位 |
| asc_shiftright | 每元素按src1对应值右移 |
| asc_shiftright_scalar | 每元素右移value位 |

### 选择与交织

| 接口 | 功能 |
|------|------|
| asc_select | 根据mask从src0/src1选择元素 |
| asc_intlv | 交织：src0和src1元素交替存入dst0/dst1 |
| asc_deintlv | 解交织：反向操作 |

### 数据搬运辅助

| 接口 | 功能 |
|------|------|
| asc_copy | 寄存器内数据搬运 |
| asc_duplicate | 将src最低位元素填充到dst |
| asc_duplicate_scalar | 将value填充到dst |
| asc_arange | 以value为起始生成递增索引 |

## 与其他API的关系

- 算术/比较/逻辑运算是reg_vector的核心，需配合 [[wiki/static/ascendc/guide/api/c_api_reg_load_store.md]] 进行数据加载/存储
- 类型转换和归约运算见 [[wiki/static/ascendc/guide/api/c_api_reg_vector_cast_reduce_special.md]]
- 对应的Memory矢量计算见 [[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/reg/reg_vector/]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/c_api/c_api_list.md]]