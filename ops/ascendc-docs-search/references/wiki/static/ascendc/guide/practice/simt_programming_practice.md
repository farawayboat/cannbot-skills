---
title: SIMT编程实战
ID: wiki_static_ascendc_guide_practice_simt_programming_practice
tags: [practice, simt, gather, thread-model, cpu-debug, profiling]
sources: ["raw/static/ascendc/asc-devkit/examples/03_simt_api/00_introduction/01_add/README.md lines 1-83", "raw/static/ascendc/asc-devkit/examples/03_simt_api/02_features/00_resource_management/README.md lines 1-10", "raw/static/ascendc/asc-devkit/examples/03_simt_api/02_features/00_resource_management/basic_gather/README.md lines 1-50", "raw/static/ascendc/asc-devkit/examples/03_simt_api/02_features/00_resource_management/general_gather/README.md lines 1-100"]
created: 2026-06-03
updated: 2026-06-03
---

# SIMT编程实战

本页面介绍 SIMT 编程实战，涵盖 Add 入门、Gather（简化/泛化场景）、线程模型、CPU 调试和性能调优。

## SIMT Add 入门

最简 SIMT 示例：shape `[48, 256]`，dtype float。

**数据切分**：48核 × 256线程 × 1元素 = 12288。每线程通过 `threadIdx/blockIdx` 计算数据索引，从 Global Memory 直接读取并计算。

SIMT 方式无需搬运到 UB，直接操作 Global Memory 指针，适合简单标量计算和离散内存访问。

## SIMT Gather（简化场景）

固定 shape 的 Gather：从 `[100000, 128]` 输入中采集 12288 行指定索引数据。

**数据切分**：48核 × 256线程 × 1行（128列）。线程计算索引后通过赋值操作将一行数据存到 Global Memory。

## SIMT Gather（泛化场景）

支持泛化 shape 的 Gather + gather_v2：

**gather**：从 `[M, N]` 二维输入采集 m 行。gridDim 最大 65535，blockDim 最大 2048，单线程处理1行。最大处理能力 65535×2048=134215680行。

**gather_v2**：从多维输入按指定维度 axis 收集数据，支持 batch_dims 批量处理模式。

**约束**：
- `indices.shape[0:batch_dims] = input.shape[0:batch_dims]`
- `batch_dims <= axis < input.rank`
- `0 <= batch_dims <= min(input.rank, indices.rank)`
- 输出 shape：`input.shape[:axis] + indices.shape[batch_dims:] + input.shape[axis+1:]`

**数据切分策略**：线程以步长 stride=gridDim×blockDim 遍历元素，负载均衡（线程工作量差异最多1个元素），相邻线程访问连续内存地址利于合并访存。

## SIMT 与 SIMD 混合编程

SIMT 单元和 SIMD 单元共享 UB，可通过 UB 完成数据交换：
- SIMT 负责离散内存访问（gather 类操作）
- SIMD 负责连续内存访问（adds/vector 计算）

详见 [[wiki/static/ascendc/guide/practice/fusion_operator_practice.md]] 中的 SIMT Gather+SIMD Adds 融合样例。

## CPU 调试与性能调优

**CPU 调试**：`cmake -DRUN_MODE=cpu ..` 编译后用 GDB 调试（设置断点、查看寄存器、单步执行）。

**上板调优**：`msprof op ./demo` → 生成 OPPROF_ 目录，含 ArithmeticUtilization.csv、ResourceConflictRatio.csv、visualize_data.bin。

**仿真调优**：`cmake -DRUN_MODE=sim -DSOC_VERSION=${SOC_VERSION} ..` + `msprof op simulator ./demo` → 生成仿真性能数据（代码行耗时、指令详情、流水图）。

## 交叉引用

- SIMT核函数API：[[wiki/static/ascendc/guide/api/simt_core.md]]
- SIMT数学函数：[[wiki/static/ascendc/guide/api/simt_math.md]]
- Add算子实战：[[wiki/static/ascendc/guide/practice/vector_add_end_to_end.md]]
- 融合算子实战：[[wiki/static/ascendc/guide/practice/fusion_operator_practice.md]]
- 编程模型概念：[[wiki/static/ascendc/guide/concepts/hardware_and_programming_model.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/examples/03_simt_api/00_introduction/01_add/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/03_simt_api/02_features/00_resource_management/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/03_simt_api/02_features/00_resource_management/basic_gather/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/03_simt_api/02_features/00_resource_management/general_gather/README.md]]