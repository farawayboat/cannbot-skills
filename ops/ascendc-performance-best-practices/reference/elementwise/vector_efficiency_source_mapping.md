# Vector Efficiency 溯源表

> 本表逐条记录 vector_efficiency_design.md 内容的来源，用于核对。

| design.md 章节 | 具体内容 | 来源 evolution 文件 | 来源行/章节 | 说明 |
|---------------|---------|-------------------|------------|------|
| 1. 优化目标 | 三类效率损失：Scalar 控制、归约延迟、GM 搬运 | perf_84_vector_compute_efficiency_patterns.md | Overview | 原文归纳 |
| 1. 优化目标 | Scalar 开销降低 30-50% | perf_67_vector_counter_mode.md | Overview | "大幅减少指令数量和 Scalar 计算量" |
| 1. 优化目标 | 搬运次数 2n → 2 | perf_69_ub_fused_vector_chain.md | Overview | "n 次 Vector 计算从 2n 次 GM 搬运减少到 2 次" |
| 2.1 架构 | 三类优化在 Vector PIPE 中的位置 | perf_84_vector_compute_efficiency_patterns.md | Overview | "三者均作用于单核 UB 内的 Vector 执行路径" |
| 2.2 数据流 | naive vs optimized 数据流对比 | perf_69_ub_fused_vector_chain.md | Variant A | 反例/正例搬运流程 |
| 3. 关键参数 | oneRepeatSize / chainLength / blockSize | perf_67.md / perf_69.md / perf_84.md | 各文件 | 综合提炼 |
| 4.1 naive | Counter 反例代码 | perf_67_vector_counter_mode.md | Variant A (反例) | "手动计算 repeatTimes 和 tail mask" |
| 4.1 naive | UB 融合反例代码 | perf_69_ub_fused_vector_chain.md | Variant A (反例) | "每次 Vector 后搬出 GM" |
| 4.2 optimized | Counter 模式代码 | perf_67_vector_counter_mode.md | Variant A (正例) | SetMaskCount + 一次调用 |
| 4.2 optimized | UB 融合链代码 | perf_69_ub_fused_vector_chain.md | Variant A (正例) | VECCALC 队列链 |
| 4.2 optimized | 低延迟归约代码 | perf_84_vector_compute_efficiency_patterns.md | Variant B | BlockReduceSum + WholeReduceSum |
| 5. 关键修改点 | 5 项修改对比 | perf_67~69, perf_84 | 各文件 | 综合提炼 |
| 6. 注意事项 | 6 条约束 | perf_84_vector_compute_efficiency_patterns.md | Trade-off / 注意事项 | 直接引用 |
| 7. 常见问题 | 4 个问题与解决方案 | perf_67~69, perf_84 | 各文件 | 综合提炼 |
| 8.1 选型决策 | 决策树 | perf_84_vector_compute_efficiency_patterns.md | When to Use | "三个 Variant 对应不同 profiling 瓶颈" |
| 8.2 自检清单 | 6 项检查 | perf_84_vector_compute_efficiency_patterns.md | 综合 | 综合提炼 |
