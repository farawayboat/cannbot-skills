# Matmul 高阶 API 综合优化 — 源文件映射

本文档追踪 `advanced_api_design.md` 中每个章节/section 对应的 evolution 源文件。

## 映射表

| design.md 章节 | 源文件 | 关键内容 |
|---------------|--------|---------|
| 1. 优化目标 | perf_46_matmulimpl_highlevel_api.md | MatmulImpl 高阶 API 概述、代码量减少 70-80% |
| 1. 优化目标 (收益) | perf_63_iterate_async_interface.md | 异步接口减少核间消息 |
| 1. 优化目标 (收益) | perf_71_matmul_ibshare_l1.md | IBShare MTE2 次数减半 |
| 1. 优化目标 (收益) | perf_78_onchip_cache_matmul_acceleration.md | TSCM/L1 Carry 消除 GM→L1 延迟 |
| 1. 优化目标 (收益) | perf_86_matmul_api_transport_efficiency_tuning.md | UnitFlag 细粒度同步、模板调度 |
| 1. 优化目标 (收益) | perf_87_manual_mmad_pipeline_timing_control.md | 手动 Mmad 流水重叠 |
| 2.1 高阶 API 分层架构 | perf_46_matmulimpl_highlevel_api.md (Variant A-D) | MatmulImpl 分层 |
| 2.1 高阶 API 分层架构 | perf_86_matmul_api_transport_efficiency_tuning.md (Variant A-D) | 内部数据通路层 |
| 2.1 高阶 API 分层架构 | perf_87_manual_mmad_pipeline_timing_control.md (Variant A-D) | 手动 Mmad 层 |
| 2.2 数据流与同步模型 | perf_63_iterate_async_interface.md | AIV→AIC 消息同步 |
| 2.2 数据流与同步模型 | perf_87_manual_mmad_pipeline_timing_control.md (Variant A) | HardEvent 同步 |
| 2.3 核心数学 | perf_46_matmulimpl_highlevel_api.md (Variant B) | 硬件反量化数学 |
| 3. 关键参数配置 | perf_46_matmulimpl_highlevel_api.md (Variant C) | depthA1/depthB1/stepKa/stepKb |
| 3. 关键参数配置 | perf_86_matmul_api_transport_efficiency_tuning.md (Variant A) | 模板选择 |
| 3. 关键参数配置 | perf_86_matmul_api_transport_efficiency_tuning.md (Variant C) | enUnitFlag |
| 3. 关键参数配置 | perf_86_matmul_api_transport_efficiency_tuning.md (Variant D) | enableKdimReorderLoad |
| 3.1 模板选择对照表 | perf_86_matmul_api_transport_efficiency_tuning.md (Variant A) | MDL/NBuffer33/Preload 对比 |
| 3.2 基本块配置原则 | perf_86_matmul_api_transport_efficiency_tuning.md (Variant B) | baseM/baseN 放大 |
| 4.1 naive 版本 | perf_46_matmulimpl_highlevel_api.md (vs. baseline) | ~160 行手写流水线 |
| 4.2 optimized 版本 A | perf_46_matmulimpl_highlevel_api.md (Variant A) | MatmulImpl API 调用 |
| 4.2 optimized 版本 A (大 K) | perf_46_matmulimpl_highlevel_api.md (Variant C) | 深度优化配置 |
| 4.3 optimized 版本 B | perf_63_iterate_async_interface.md (Variant A) | Iterate<false> 异步 |
| 4.4 optimized 版本 C | perf_71_matmul_ibshare_l1.md (Variant A) | IBShare B 矩阵共享 |
| 4.5 optimized 版本 D | perf_78_onchip_cache_matmul_acceleration.md (Variant A-B) | TSCM / L1 Carry |
| 4.6 optimized 版本 E | perf_86_matmul_api_transport_efficiency_tuning.md (Variant C-D) | UnitFlag / KdimReorder |
| 4.7 optimized 版本 F | perf_87_manual_mmad_pipeline_timing_control.md (Variant A) | L0 双缓冲 + HardEvent |
| 4.7 optimized 版本 F (多级 K) | perf_87_manual_mmad_pipeline_timing_control.md (Variant B) | kL1/kL0 两级切分 |
| 4.7 optimized 版本 F (unitFlag) | perf_87_manual_mmad_pipeline_timing_control.md (Variant C) | unitFlag Mmad-Fixpipe 融合 |
| 4.7 optimized 版本 F (PipeBarrier) | perf_87_manual_mmad_pipeline_timing_control.md (Variant D) | 条件性 PipeBarrier |
| 5. 关键修改点 | 所有源文件综合 | 对比表 |
| 6. 注意事项 | 所有源文件 Trade-off 部分 | 约束条件 |
| 7.1 选型决策 | 所有源文件 When to Use / Trade-off | 决策树 |
| 7.2 自检清单 | 所有源文件综合 | 检查项 |
