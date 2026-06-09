---
title: 架构兼容迁移：910B→950
ID: wiki_static_ascendc_patterns_compatibility_migration
tags: [patterns, compatibility, migration, 910b, 950, fixpipe, loaddata, int4b, scatter, nz2zz]
sources: ["raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/05_compatibility_guide/README.md lines 1-10", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/05_compatibility_guide/data_copy_l1togm_950/README.md lines 1-40", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/05_compatibility_guide/fill_950/README.md lines 1-40", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/05_compatibility_guide/matmul_s4_950/README.md lines 1-40", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/05_compatibility_guide/scatter/README.md lines 1-40"]
created: 2026-06-03
updated: 2026-06-03
---

# 架构兼容迁移：910B→950

本页面介绍 AscendC 算子从 Ascend910B 迁移到 Ascend950 的关键差异和适配方法，涵盖 4 个核心变更。

## 迁移概览

| 变更项 | 910B | 950 | 适配方法 |
|---|---|---|---|
| L1→GM | Fixpipe输出到L1 | Fixpipe输出到GM | 用Fixpipe替代原有L1逻辑 |
| L0初始化 | InitConstValue | LoadData | LoadData替代InitConstValue |
| int4b_t | 专有类型 | 无专有类型 | Cast int8_t→Mmad替代 |
| Scatter | Scatter API | 无Scatter API | 用其他API组合替代 |

## 变更1：L1→GM（Fixpipe 输出目标）

910B 中 Cube 计算结果通过 Fixpipe 写入 L1 Cache，950 中 Fixpipe 直接输出到 Global Memory。

**适配**：MmadLeakyRelu 算子迁移示例：
- 910B：`Fixpipe<L1>` → 再从 L1 DataCopy 到 GM
- 950：`Fixpipe<GM>` → 结果直接在 GM，减少一次搬运

在 MatmulLeakyRelu 中，Fixpipe 输出地址从 L1 改为 GM 后，后续 LeakyReLU 的输入源也相应调整。

## 变更2：L0 初始化（InitConstValue→LoadData）

910B 中 L0A/L0B 初始化使用 `InitConstValue`，950 中改用 `LoadData`。

**适配**：Mmad 算子迁移示例：
- 910B：`InitConstValue<L0A>(xLocal, value, len)` 直接填充常量
- 950：先在 UB 准备常量数据，再 `LoadData<L0A>(xLocal, ubData, len)` 搬入 L0

LoadData 需要显式数据源（UB），InitConstValue 不需要。迁移时需额外分配 UB 空间。

## 变更3：int4b_t 类型兼容

910B 支持 `int4b_t` 4-bit 整数类型，950 无此专有类型。

**适配**：
- 910B：`int4b_t` 数据直接参与 Mmad 计算
- 950：先将 `int8_t` 数据 `Cast` 转换后，再调用 Mmad 计算

Cast 转换增加一次 Vector 计算开销，但保证了数据格式兼容。

## 变更4：Scatter API 替代

910B 支持 `Scatter` API（离散数据搬运），950 无此 API。

**适配**：用其他 API 组合替代 Scatter 功能：
- 连续搬运场景：直接使用 `DataCopy`
- 离散搬运场景：使用 `Gather` + `DataCopy` 组合

具体替代方式需根据数据布局和访问模式确定。

## 910B→910B3 迁移

910B 到 910B3 的迁移相对简单，主要涉及少量 API 参数调整，无上述4个核心架构变更。

## 迁移检查清单

1. 确认 Fixpipe 输出目标（L1→GM）
2. 替换 InitConstValue 为 LoadData（补充 UB 常量源）
3. 替换 int4b_t 为 Cast+Mmad
4. 替换 Scatter 为 DataCopy/Gather 组合
5. 删除 NZ2ZZ 分型变换（950不支持）
6. 删除 SetLoadDataBoundary（950不支持）
7. 更新 SOC_VERSION 编译参数

## 交叉引用

- SIMT编程实战：[[wiki/static/ascendc/guide/practice/simt_programming_practice.md]]
- 融合算子实战：[[wiki/static/ascendc/guide/practice/fusion_operator_practice.md]]
- 计算模式总览：[[wiki/static/ascendc/patterns/computing_patterns.md]]
- 性能优化模式：[[wiki/static/ascendc/patterns/optimization_patterns.md]]
- Matmul编程实战：[[wiki/static/ascendc/guide/practice/matmul_programming.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/05_compatibility_guide/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/05_compatibility_guide/data_copy_l1togm_950/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/05_compatibility_guide/fill_950/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/05_compatibility_guide/matmul_s4_950/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/05_compatibility_guide/scatter/README.md]]