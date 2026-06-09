---
title: 调测工具实操
ID: wiki_static_ascendc_guide_toolchain_debug_tools_practice
tags: [toolchain, debug, printf, assert, dumptensor, clock, msprof, ms-sanitizer, ub-size]
sources: ["raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/01_utilities/README.md lines 1-14", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/01_utilities/00_printf/README.md lines 1-50", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/01_utilities/01_assert/README.md lines 1-40", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/01_utilities/02_dumptensor/README.md lines 1-40", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/01_utilities/05_mindstudio_tools/README.md lines 1-10", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/01_utilities/06_clock/README.md lines 1-30", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/01_utilities/07_utility_function/README.md lines 1-10"]
created: 2026-06-03
updated: 2026-06-03
---

# 调测工具实操

本页面介绍 AscendC 调测工具的实操方法：printf/assert/DumpTensor 孪生调试、clock 计时、msProf/msSanitizer 性能分析、UB 大小查询。

## printf — 上板格式化输出

Matmul 算子中嵌入 printf，支持打印无符号整型、整型、字符型、bool、half、float 等变量类型。打印内容保存到输出文件，通过对比文件判断是否执行成功。

以 Matmul `[512, 512, 1024]` 为载体，在核函数中调用 printf 输出中间变量值。

## assert — 上板断言

Matmul 算子中嵌入 assert，断言条件不满足时抛出异常。用于开发调试阶段验证中间计算结果的正确性。

## DumpTensor — Tensor 数据 Dump

支持 Dump 指定 Tensor 内容，打印自定义附加信息。DumpAccChkPoint 支持指定偏移位置的 Tensor 打印。

提供两种场景样例：
- **Cube 场景**：Mmad 算子 `[32, 32, 32]`，基础 API（DataCopy/LoadData/Mmad）+ DumpTensor
- **Vector 场景**：Add 算子 `[8, 2048]`，CopyIn→Compute→CopyOut + DumpTensor

## clock — SIMT 时间戳打点

在 `__simt_vf__` 函数中使用 `clock()` 记录执行前后时钟周期数：

```c++
uint64_t t1 = clock();
// ... 计算逻辑
uint64_t t2 = clock();
printf("simt_vf execute cycle : %lu\n", t2 - t1);
```

输出示例：`simt_vf execute cycle : 22289`。精确量化算子执行耗时。

## msProf — 性能 Profiling

**上板调优**：`msprof op ./demo`
- 生成 OPPROF_ 目录
- OpBasicInfo.csv：算子基础数据
- ArithmeticUtilization.csv：cube/vector 指令 cycle 占比
- ResourceConflictRatio.csv：资源冲突占比
- visualize_data.bin：MindStudio Insight 可视化文件

**仿真调优**（无 NPU 环境）：
```bash
cmake -DRUN_MODE=sim -DSOC_VERSION=${SOC_VERSION} ..
msprof op simulator ./demo
```
- 生成代码行耗时、指令详情、流水图

## msSanitizer — 内存异常检测

检测算子开发中的异常场景（越界访问、未初始化使用等），提前拦截问题。与 Add 算子配合使用。

## UB 大小查询

- **GetUBSizeInBytes**：获取 UB 大小（Byte），用于计算循环次数
- **GetRuntimeUBSize**：获取运行时 UB 大小（Byte），动态适应不同芯片

两者均用于在 Init 中计算 Process 调用次数，适配不同硬件的 UB 容量差异。

## 交叉引用

- 调试工具参考索引：[[wiki/static/ascendc/guide/toolchain/debug_and_profiling.md]]
- SIMT编程实战：[[wiki/static/ascendc/guide/practice/simt_programming_practice.md]]
- 性能优化模式：[[wiki/static/ascendc/patterns/optimization_patterns.md]]
- 测试与代码规范：[[wiki/static/ascendc/guide/engineering/testing_and_code_style.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/01_utilities/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/01_utilities/00_printf/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/01_utilities/01_assert/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/01_utilities/02_dumptensor/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/01_utilities/05_mindstudio_tools/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/01_utilities/06_clock/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/01_utilities/07_utility_function/README.md]]