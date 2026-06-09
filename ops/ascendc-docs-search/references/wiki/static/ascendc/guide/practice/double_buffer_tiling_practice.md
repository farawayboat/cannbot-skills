---
title: 双缓冲流水线与Tiling策略实战
ID: wiki_static_ascendc_guide_practice_double_buffer_tiling_practice
tags: [practice, double-buffer, pipeline, tiling, cache, template-programming]
sources: ["raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/00_vector_compute_practices/README.md lines 1-8", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/00_vector_compute_practices/add_doublebuffer/README.md lines 1-50", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/00_vector_compute_practices/l2_cache_bypass/README.md lines 1-40", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/06_template_selector/README.md lines 1-10", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/06_template_selector/tiling_strategy/README.md lines 1-60", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/06_template_selector/tiling_template_programming/README.md lines 1-30"]
created: 2026-06-03
updated: 2026-06-03
---

# 双缓冲流水线与Tiling策略实战

本页面介绍性能优化实操：Double Buffer 流水排布、L2 Cache Bypass、17参数多核并行 Tiling 策略和 Tiling 模板编程。

## Double Buffer 流水排布

Add 算子 Double Buffer 优化样例，shape `[72, 4096]`，dtype float。

**原理**：将 CopyIn→Compute→CopyOut 三段流水中的缓冲区分为 A/B 两组，组 A 搬入数据时组 B 计算上一轮数据，交替执行消除搬运等待。

**实现**：静态 Tensor 方式编程，在 `.asc` 文件中实现 kernel 和 main。<<<>>> 直调执行。

与基础 Add（[[wiki/static/ascendc/guide/practice/vector_add_end_to_end.md]] 方式1）相比，Double Buffer 将搬运与计算重叠，吞吐量提升显著。详见 [[wiki/static/ascendc/patterns/computing_patterns.md]] 中的流水线优化模式。

## L2 Cache Bypass

Add 算子 L2 Cache 优化样例，shape `[5120, 5120]` + `[5120, 15360]`。

**原理**：在 Global Memory 数据访问中，若数据只需访问一次（后续不重复读取），设置 CacheMode 为 `CACHE_MODE_DISABLED`，数据访问不经过 L2 Cache，避免替换已缓存的热数据。

**两个版本对比**：
- `add_custom_v1`：基础版本，列方向切分，40核 × 5120×128
- `add_custom_v2`：在 v1 基础上，设置 y 和 z 的 CacheMode 为 CACHE_MODE_DISABLED

## 17参数 Tiling 策略

VectorAdd 算子精细多核并行 Tiling 样例，支持 bfloat16/int8/float/half/int16/int32 六种数据类型。

**17个 Tiling 参数**：
- `totalLength`：输入数据总长度
- `dataType`：数据类型枚举
- `blockLength/tileNum/tileLength/lastTileLength`：核均分场景切分参数
- `formerNum/formerLength/formerTileNum/formerTileLength/formerLastTileLength`：整核切分参数
- `tailNum/tailLength/tailTileNum/tailTileLength/tailLastTileLength`：尾核切分参数
- `isEvenCore`：是否核均分

核心逻辑：以 `UB_BLOCK_NUM`（32 Bytes 粒度）为最大可用 UB 块数进行 tiling 切分。不支持的数据类型先用 Cast 转换再计算。

## Tiling 模板编程

Tiling 模板编程减少多 TilingKey 的复杂度，具有 C++ 泛型编程、零成本抽象、编译期计算特征。

**5个模板参数**：`D_T_X/D_T_Y/D_T_Z`（输入输出数据类型）、`TILE_NUM`（切分数量）、`IS_SPLIT`（是否分块）。

通过模板参数组合替代传统 TilingKey，执行方式：`./execute_add_template_op [float|float16] [128|2048]`。

详见 [[wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md]] 和 [[wiki/static/ascendc/guide/engineering/api_development_workflow.md]]。

## 交叉引用

- Add算子实战：[[wiki/static/ascendc/guide/practice/vector_add_end_to_end.md]]
- Tiling策略概念：[[wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md]]
- API开发流程：[[wiki/static/ascendc/guide/engineering/api_development_workflow.md]]
- 计算模式总览：[[wiki/static/ascendc/patterns/computing_patterns.md]]
- 性能优化模式：[[wiki/static/ascendc/patterns/optimization_patterns.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/00_vector_compute_practices/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/00_vector_compute_practices/add_doublebuffer/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/00_vector_compute_practices/l2_cache_bypass/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/06_template_selector/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/06_template_selector/tiling_strategy/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/02_features/06_template_selector/tiling_template_programming/README.md]]