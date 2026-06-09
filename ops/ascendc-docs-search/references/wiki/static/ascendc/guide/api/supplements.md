---
title: AscendC API补充：贡献指南、归约掩码与摄入总结
ID: wiki_static_ascendc_guide_api_supplements
tags: [ascendc, api, contributing, reduce, mask, summary]
sources: ["raw/static/ascendc/asc-devkit/docs/asc_adv_api_contributing.md", "raw/static/ascendc/asc-devkit/docs/asc_basic_api_contributing.md", "raw/static/ascendc/asc-devkit/docs/asc_c_api_contributing.md", "raw/static/ascendc/asc-devkit/docs/api/README.md", "raw/static/ascendc/asc-devkit/docs/api/context/ReduceMax.md", "raw/static/ascendc/asc-devkit/docs/api/context/ReduceMin.md", "raw/static/ascendc/asc-devkit/docs/api/context/ReduceSum.md", "raw/static/ascendc/asc-devkit/docs/api/context/WholeReduceMax.md", "raw/static/ascendc/asc-devkit/docs/api/context/BlockReduceSum.md", "raw/static/ascendc/asc-devkit/docs/api/context/SetMaskNorm.md", "raw/static/ascendc/asc-devkit/docs/api/context/SetDeqScale.md", "raw/static/ascendc/asc-devkit/docs/api/context/Duplicate.md", "raw/static/ascendc/asc-devkit/docs/api/context/Brcb.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC API补充：贡献指南、归约掩码与摄入总结

本文覆盖三部分补充内容：三类API贡献指南、矢量计算中的归约与掩码操作（B5-B7批次的遗漏部分），以及源码仓库的整体摄入总结。

## API贡献指南

### 高阶API贡献指南

高阶API（Advanced API）基于单核对常见算法的抽象封装，包括数学库、Matmul、量化反量化、归一化等。贡献方式分两种：

1. **自定义开发全新API**：设计API→编写对外接口→编写内部实现→UT测试+单算子测试
2. **修改原有API进阶开发**：基于现有代码进行扩展

开发流程关键步骤：
- **设计API**：确定功能、参数、模板参数、数据类型支持
- **编写接口声明**：放在 `include/adv_api/` 目录
- **编写实现代码**：放在 `impl/adv_api/` 目录
- **编写Tiling接口**：放在 `include/adv_api/` 和 `impl/adv_api/tiling/` 目录
- **测试验证**：UT测试 + 单算子测试

### 基础API贡献指南

基础API直接封装硬件指令，采用C++风格函数接口，核心特点：

- **指令级封装**：每个API对应硬件指令
- **LocalTensor抽象**：使用 `LocalTensor<T>` 操作内存
- **模板化设计**：支持多种数据类型
- **双层接口**：高维切分计算 + 前n个数据计算

开发流程：需求分析→API设计→实现开发→测试验证→文档编写。

### C API贡献指南

C API直接映射硬件指令集，采用C风格函数接口，核心特点：

- **指令级映射**：零开销封装，最大化硬件性能
- **指针式编程**：直接操作内存地址
- **精细控制**：支持流水线、mask、stride等底层控制

开发流程：需求分析→接口设计→实现开发→测试验证→文档编写。

## 归约与掩码操作

### 归约运算

| 接口 | 功能 | 计算模式 |
|------|------|----------|
| ReduceMax | 求最大值 | 前n个/高维切分 |
| ReduceMin | 求最小值 | 前n个/高维切分 |
| ReduceSum | 求和 | 前n个/高维切分 |
| WholeReduceMax | 全量求最大值 | 高维切分 |
| WholeReduceMin | 全量求最小值 | 高维切分 |
| WholeReduceSum | 全量求和 | 高维切分 |
| BlockReduceMax | 分块求最大值 | 高维切分 |
| BlockReduceMin | 分块求最小值 | 高维切分 |
| BlockReduceSum | 分块求和 | 高维切分 |
| PairReduceSum | 相邻奇偶求和 | 高维切分 |
| RepeatReduceSum | 每Repeat求和 | 高维切分 |

### 掩码操作

| 接口 | 功能 |
|------|------|
| SetMaskNorm | 设置Mask为Normal模式 |
| SetMaskCount | 设置Mask为Counter模式 |
| SetVectorMask | 设置Mask值 |
| ResetMask | 重置Mask |

### 量化设置与数据填充

| 接口 | 功能 |
|------|------|
| SetDeqScale | 设置反量化缩放系数 |
| Duplicate | 将变量或立即数填充到矢量 |
| Brcb | 将每个数填充到目的操作数的一个DataBlock |

## 源码仓库摄入总结

本次Wiki摄入覆盖AscendC asc-devkit完整文档仓库，共处理90个批次（B1-B90），涵盖：

- **基础API（B4-B19）**：标量计算、矢量计算（算术/比较/逻辑/转换/融合）、数据搬运、资源管理、同步控制、缓存/系统变量、原子/调试、工具/Tiling、ISASI/Cube分组
- **高阶API（B20-B42）**：数学计算、量化、归一化、激活函数、归约排序、数据过滤、张量变换、索引、矩阵、HCCL、卷积、随机
- **SIMT API（B43-B55）**：核定义/同步、数学（三角/指数/平方根/特殊/比较）、精度转换、比较函数、原子操作、Warp函数、类型转换、向量构造、Cache Hints
- **Utils API（B56-B64）**：类型traits、实用工具、平台信息、Tiling调测/模板、RTC、Log、调测
- **C API（B65-B83）**：概览/数据类型、reg加载/存储/矢量（算术/比较/逻辑/转换/归约/特殊）、标量计算、矩阵计算/搬运、矢量搬运、系统变量、同步、原子、结构体、缓存、初始化
- **Tensor API（B84-B87）**：数据结构、架构接口、算法、工具
- **补充（B88-B90）**：贡献指南、归约掩码、总结

源资料共2097个Markdown文件，分布在 `raw/static/ascendc/asc-devkit/docs/` 下。

## 与其他API的关系

- 归约运算补充了 [[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]] 和 [[wiki/static/ascendc/guide/api/vector_compare_select.md]] 中遗漏的Reduce系列
- 掩码操作与 [[wiki/static/ascendc/guide/api/c_api_overview.md]] 中C API的mask机制对应
- SetDeqScale/Duplicate/Brcb与 [[wiki/static/ascendc/guide/api/vector_arithmetic_scalar.md]] 中的Adds/Muls相关

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/asc_adv_api_contributing.md]]
- [[raw/static/ascendc/asc-devkit/docs/asc_basic_api_contributing.md]]
- [[raw/static/ascendc/asc-devkit/docs/asc_c_api_contributing.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ReduceMax.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ReduceMin.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ReduceSum.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/WholeReduceMax.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/BlockReduceSum.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/SetMaskNorm.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/SetDeqScale.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Duplicate.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Brcb.md]]