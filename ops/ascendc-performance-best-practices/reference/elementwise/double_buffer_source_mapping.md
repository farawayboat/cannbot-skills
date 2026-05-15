# Double Buffer 溯源表

> 本表逐条记录 double_buffer_design.md 内容的来源，用于核对。

| design.md 章节 | 具体内容 | 来源 evolution 文件 | 来源行/章节 | 说明 |
|---------------|---------|-------------------|------------|------|
| 1. 优化目标 | 隐藏内存访问延迟，吞吐量提升 20-50% | perf_01_double_buffer.md | Overview / When to Use | "隐藏内存访问延迟，吞吐量提升20-30%" |
| 1. 优化目标 | UB 内存占用增加一倍 | perf_01_double_buffer.md | Trade-off | "UB占用翻倍" |
| 2.1 存储层级 | UB Ping-Pong 双 buffer 数据流图 | knowledge_base/optimization_patterns/double_buffering.md | Code Template / Pipeline Timeline | 单缓冲 vs 双缓冲时序对比 |
| 2.2 流水线模型 | 单缓冲串行 vs 双缓冲并行时序图 | knowledge_base/optimization_patterns/double_buffering.md | Pipeline Timeline Comparison | 直接引用时序图描述 |
| 2.4 缓冲策略扩展 | Double Buffer / Triple Buffer / 2x2 Matrix / TQueBind / Custom PingPong | perf_01~perf_22 各文件 | Overview / When to Use | 汇总各策略的适用场景 |
| 2.4 缓冲策略扩展 | Triple Buffer 三级流水描述 | perf_20_triple_buffer_rotation.md | Overview | "搬运、Cube、Vector 三级流水" |
| 2.4 缓冲策略扩展 | 2x2 Matrix Buffer 描述 | perf_21_matrix2x2_buffer_policy.md | Overview | "M 和 K 两个维度同时流水" |
| 2.4 缓冲策略扩展 | TQueBind 描述 | perf_22_tquebind_bidirectional_reuse.md | Overview | "VECIN/VECOUT 共享物理 buffer" |
| 2.4 缓冲策略扩展 | Custom PingPong 描述 | perf_19_custom_pingpong_double_buffer.md | Overview | "手写 ping/pong 轮转" |
| 3.1 Tile 大小 | tileSize / bufferNum / ubFactor 选取原则 | knowledge_base/optimization_patterns/double_buffering.md | UB Memory Impact / Feasibility Check | "If UB is tight, halve tile_size" |
| 3.2 自适应双缓冲 | 自适应决策逻辑（UB 足够大时不使用 DB） | perf_01_double_buffer.md | Variant N (Variant N 在原始文件中) | dynamic_quant_update_scatter_v2 的自适应策略 |
| 4.1 naive 版本 | 单缓冲串行代码 | knowledge_base/optimization_patterns/double_buffering.md | Before (Single Buffer) | 原始模板代码 |
| 4.2 optimized 标准双缓冲 | 预取循环代码 | perf_01_double_buffer.md | Critical Implementation Notes | "重构循环为预取模式" 示例代码 |
| 4.2 optimized 标准双缓冲 | CopyIn(i+1); Compute(i); CopyOut(i) 结构 | knowledge_base/optimization_patterns/double_buffering.md | After (Double Buffer) | 双缓冲模板代码 |
| 4.3 事件同步双缓冲 | ping/pong 事件同步代码 | perf_01_double_buffer.md | Variant K (dequant_bias) | "双缓冲流水线 + 事件标志同步" |
| 4.4 三缓冲 | BuffersPolicy3buff 类 | perf_20_triple_buffer_rotation.md | Variant A | 三缓冲独立轮转策略类代码 |
| 5. 关键修改点 | 5 项修改对比 | perf_01_double_buffer.md / knowledge_base/optimization_patterns/double_buffering.md | 各章节汇总 | 综合提炼 |
| 6. 注意事项 | 7 条注意事项 | perf_01_double_buffer.md / knowledge_base/optimization_patterns/double_buffering.md | Critical Implementation Notes / Common Mistakes | 直接引用警告和常见错误 |
| 6. 注意事项 P1 | 仅改 BUFFER_NUM 不够 | perf_01_double_buffer.md | Critical Implementation Notes [WARNING] | 原文警告 |
| 6. 注意事项 P2 | Tiling 联动：ub_factor 减半 | perf_01_double_buffer.md | Critical Implementation Notes [WARNING] | 原文警告 |
| 7. 常见问题 | 5 个问题与解决方案 | knowledge_base/optimization_patterns/double_buffering.md | Common Mistakes | 直接引用常见错误和解决方案 |
| 8.1 选型决策 | 决策树 | knowledge_base/optimization_patterns/double_buffering.md | When to Apply | 综合提炼 |
| 8.2 自检清单 | 6 项检查 | knowledge_base/optimization_patterns/double_buffering.md / perf_01_double_buffer.md | 各章节 | 综合提炼 |
