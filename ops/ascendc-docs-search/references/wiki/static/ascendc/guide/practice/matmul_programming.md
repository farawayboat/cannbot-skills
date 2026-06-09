---
title: Matmul算子编程实战
ID: wiki_static_ascendc_guide_practice_matmul_programming
tags: [practice, matmul, matrix, tiling, kernel-call, tscm]
sources: ["raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/02_matrix/README.md lines 1-5", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/02_matrix/matmul/README.md lines 1-50", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/00_matrix/README.md lines 1-40"]
created: 2026-06-03
updated: 2026-06-03
---

# Matmul算子编程实战

本页面介绍基于 AscendC 高阶 Matmul API 的核函数直调实战，覆盖入门实现、Tiling 数据初始化和 40+ Matmul 变体概览。

## 入门实现：固定形状 Matmul

最简单的 Matmul 核函数直调样例：固定形状 `[M=512, K=512, N=1024]`，输入 float16，输出 float。

**核函数实现流程**：
1. **Tiling 数据初始化**：构建 TCubeTiling 结构体，设置 M/K/N 等参数
2. **Matmul 对象设置**：基于 Tiling 参数创建 Matmul 计算对象
3. **CalcGMOffset**：计算当前核处理的 GM 偏移量
4. **<<<>>> 调用**：使用内核调用符启动核函数

**TCubeTiling 结构体**是 Matmul 高阶 API 的核心配置参数，包含：
- M/K/N 维度信息
- 单次迭代处理的分块大小
- 多核并行切分策略

详见 [[wiki/static/ascendc/guide/api/high_compute.md]] 和 [[wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md]]。

## 40+ Matmul 变体概览

examples/01_simd_cpp_api/03_libraries/00_matrix/ 提供 40+ Matmul 变体样例，覆盖以下场景：

| 变体类别 | 典型样例 | 说明 |
|---|---|---|
| 基础 | matmul, batch_matmul | 基础矩阵乘、批量矩阵乘 |
| 数据格式 | matmul_nz, matmul_nd_align | NZ格式输入、ND对齐 |
| 量化 | matmul_quant, matmul_int4, matmul_mx_* | int8/int4量化、MX格式量化 |
| 分块策略 | matmul_splitk, matmul_splitm | SplitK/SplitM并行分块 |
| 输出格式 | matmul_vecout, matmul_l0c_extend | VECOUT输出、L0C扩展 |
| TSCM输入 | matmul_tscm, matmul_tscm_mdl | TSCM格式输入、MDL模板 |
| 缓存优化 | matmul_l0cache, matmul_l2cache, matmul_preload | L0/L2缓存、预加载 |
| IB共享 | matmul_ibshareAB, matmul_ibshareB, matmul_a2b2_share | IB共享A/B、A2B2共享 |
| 异步迭代 | matmul_async_iterate, matmul_async_iterate_all | 异步迭代计算 |
| 特殊场景 | matmul_triangle, matmul_partial_output, matmul_unitflag | 三角矩阵、部分输出、UnitFlag |
| 性能 | matmul_perf, matmul_mndb, matmul_mixdualmaster | 性能测试、MNDB、混合双主 |
| 其他 | matmul_callback, matmul_constant, matmul_column_major, matmul_unaligned, matmul_gemv, matmul_b8, matmul_sparse, matmul_channelsplit, matmul_k_reorder_load, matmul_leaky_relu_async, matmul_mx_ub_tscm_nz | 回调、常量Tiling、列优先、非对齐、Gemv、b8数据、稀疏、通道切分、K重排序、LeakyReLU异步、MX UB TSCM NZ |

各变体的核函数实现均遵循：Tiling初始化 → Matmul对象创建 → <<<>>>调用 的统一流程，差异在于 TCubeTiling 参数和 Matmul API 的不同配置选项。

## 交叉引用

- Matmul/矩阵计算API：[[wiki/static/ascendc/guide/api/high_compute.md]]
- Tiling策略与数据流：[[wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md]]
- Add算子实战：[[wiki/static/ascendc/guide/practice/vector_add_end_to_end.md]]
- 融合算子实战：[[wiki/static/ascendc/guide/practice/fusion_operator_practice.md]]
- 神经网络核心算子：[[wiki/static/ascendc/operators/nn/nn_core_operators.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/02_matrix/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/02_matrix/matmul/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/03_libraries/00_matrix/README.md]]