# UB Resident 溯源表

> 本表逐条记录 ub_resident_design.md 内容的来源，用于核对。

| design.md 章节 | 具体内容 | 来源 evolution 文件 | 来源行/章节 | 说明 |
|---------------|---------|-------------------|------------|------|
| 1. 优化目标 | 消除重复搬运 + 规避 bank 冲突 | perf_81.md / perf_85.md / perf_65.md | Overview | 综合提炼 |
| 2.1 常驻 vs 分时 | 两种复用方式对比 | perf_81.md / perf_85.md | Overview | 区分常驻（跨循环）和分时（阶段内） |
| 2.2 UB Bank 结构 | 48 bank × 4KB = 192KB | perf_65_ub_bank_conflict.md | Overview | "UB 划分为 48 个 bank" |
| 4.1 naive | 参数每 tile 重复搬运 | perf_81.md | Variant A (反例) | 循环内重复 DataCopyPad |
| 4.1 naive | 独立分配 buffer | perf_85.md | Variant A (反例) | 各阶段独立 InitBuffer |
| 4.1 naive | Bank 冲突连续分配 | perf_65.md | Variant B (反例) | 连续 InitBuffer 无 padding |
| 4.2 optimized | 常驻复用代码 | perf_81.md | Variant A (正例) | Process 入口搬入 + 循环内只读 |
| 4.2 optimized | 分时复用代码 | perf_85.md | Variant A (正例) | wsLocal 分区 offset |
| 4.2 optimized | Padding 错开 bank | perf_65.md | Variant B (正例) | dataSize + 256 |
| 4.2 optimized | 连续读跳写 | perf_65.md | Variant A (正例) | blk_stride {16,1,16,1} |
| 5. 关键修改点 | 5 项修改对比 | perf_81~85, perf_65 | 各文件 | 综合提炼 |
| 6. 注意事项 | 6 条约束 | perf_81~85, perf_65 | Trade-off / 注意事项 | 直接引用 |
| 7. 常见问题 | 4 个问题与解决方案 | perf_81~85, perf_65 | 各文件 | 综合提炼 |
| 8.1 选型决策 | 决策树 | perf_81~85, perf_65 | When to Use | 综合提炼 |
