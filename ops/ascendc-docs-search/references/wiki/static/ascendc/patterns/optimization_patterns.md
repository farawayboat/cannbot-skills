---
title: 性能优化模式：VF优化与内存访问优化
ID: wiki_static_ascendc_patterns_optimization_patterns
tags: [patterns, optimization, vf, bank-conflict, datacopy, pipeline, double-buffer, l2-cache]
sources: ["raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/README.md lines 1-10", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/00_vector_compute_practices/README.md lines 1-8", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/00_vector_compute_practices/add_doublebuffer/README.md lines 1-50", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/00_vector_compute_practices/l2_cache_bypass/README.md lines 1-40", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/02_reg_vector_compute_practices/README.md lines 1-10", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/04_memory_access_practices/bank_conflict/README.md lines 1-50", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/04_memory_access_practices/optimize_datacopy/README.md lines 1-80"]
created: 2026-06-03
updated: 2026-06-03
---

# 性能优化模式：VF优化与内存访问优化

本页面汇总 AscendC 性能优化最佳实践模式，涵盖流水线、缓存、VF 优化和内存访问优化。

## 流水线模式：Double Buffer

将 CopyIn→Compute→CopyOut 三段流水分为 A/B 两组缓冲区，搬运与计算交替重叠执行，消除搬运等待。

详见 [[wiki/static/ascendc/guide/practice/double_buffer_tiling_practice.md]] 中的 Double Buffer 实战。

## 缓存模式：L2 Cache Bypass

数据仅需访问一次时，设置 CacheMode 为 `CACHE_MODE_DISABLED`，绕过 L2 Cache 避免替换已缓存的热数据。

详见 [[wiki/static/ascendc/guide/practice/double_buffer_tiling_practice.md]] 中的 L2 Cache Bypass 实战。

## VF优化1：Bank Conflict 消除

UB 存储被分为多个 Bank，同一时钟周期多个指令访问同一 Bank 时产生冲突，指令串行化导致性能下降。

**问题示例**：ReduceSum 算子中，`ReduceSum(xLocal, yLocal)` 结果写入 yLocal 第0行，后续 `DataCopy(yLocal[0], zLocal, len)` 也访问同一位置，产生 Bank Conflict。

**解决方案**：引入中间 Tensor `tempLocal`，先 ReduceSum→tempLocal，再 DataCopy tempLocal→zLocal，消除同一 Bank 的并发访问冲突。

**检测方法**：通过 `msprof` 的 ResourceConflictRatio.csv 查看 bank conflict 占比。

## VF优化2：DataCopy 优化

### 1. 连续搬运替代循环搬运

**问题**：循环搬运 N 个 [1, 32] 块 → 多次小搬运调用，开销大。
**优化**：单次搬运 [N, 32] 块 → 一次大搬运，减少 API 调用次数。

```c++
// 循环搬运（低效）
for (int i = 0; i < N; i++) {
    DataCopy(zLocal[i * 32], yLocal[i * 32], 32);
}
// 连续搬运（高效）
DataCopy(zLocal, yLocal, N * 32);
```

### 2. ND2NZ / NZ2ND 格式转换

- **ND2NZ**：将 ND 格式数据搬运并转换为 NZ 格式，适配 Cube 计算单元的 NZ 存储布局
- **NZ2ND**：将 NZ 格式结果搬运回 ND 格式，适配后续 Vector 计算

在 AddCustom 算子中展示格式转换的使用方法。

### 3. 3D 数据搬运

3D Tensor 的跨维度搬运优化：源 `[N*C, H]` → 目 `[N, C*H]`。

**ShapeAlign** 模式：地址对齐搬运，提升内存访问效率。
**RepeatStride** 模式：源/目标地址按 repeatStride 间隔跳跃搬运，支持非连续布局。

### 4. 带尾块搬运

总数据量非整块时，主循环搬运完整块，末次搬运尾块：
```c++
for (int i = 0; i < tileNum; i++) {
    DataCopy(zLocal[i * tileLength], yLocal[i * tileLength], tileLength);
}
DataCopy(zLocal[tileNum * tileLength], yLocal[tileNum * tileLength], lastTileLength);
```

## 优化模式总结

| 模式 | 优化目标 | 核心策略 | 适用场景 |
|---|---|---|---|
| Double Buffer | 流水吞吐 | A/B缓冲交替 | 所有CopyIn→Compute→CopyOut算子 |
| L2 Cache Bypass | 缓存效率 | 单次访问绕过L2 | 数据不重复读取场景 |
| Bank Conflict | UB并发 | 中间Tensor隔离 | ReduceSum等Bank冲突场景 |
| 连续搬运 | API开销 | 单次大搬运替代循环小搬运 | 连续数据搬运 |
| ND2NZ/NZ2ND | 格式适配 | Cube→Vector格式桥接 | Cube+Vector融合算子 |
| 3D搬运+ShapeAlign | 跨维搬运 | 地址对齐/RepeatStride | 3D Tensor重排 |
| 带尾块搬运 | 非整块处理 | 主循环+末次尾块 | 数据量非tileLength整数倍 |

## 交叉引用

- 双缓冲实战：[[wiki/static/ascendc/guide/practice/double_buffer_tiling_practice.md]]
- 融合算子实战：[[wiki/static/ascendc/guide/practice/fusion_operator_practice.md]]
- 调测工具实操：[[wiki/static/ascendc/guide/toolchain/debug_tools_practice.md]]
- Transformer核心算子：[[wiki/static/ascendc/operators/transformer/attention_and_grouped_matmul.md]]
- 计算模式总览：[[wiki/static/ascendc/patterns/computing_patterns.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/00_vector_compute_practices/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/02_reg_vector_compute_practices/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/04_memory_access_practices/bank_conflict/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/04_memory_access_practices/optimize_datacopy/README.md]]