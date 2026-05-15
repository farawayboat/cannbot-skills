# Broadcast 族 Source Mapping

本文档记录 Broadcast 族所有设计文档与 evolution 源文件的溯源关系。

## broadcast_mask_design.md

| 章节 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| 1. 优化目标 | perf_12_broadcast_mask.md (Overview, When to Use) | 广播与掩码操作优化的整体目标 |
| 2. 架构概览 | perf_12_broadcast_mask.md (Variant A~F) | 标量广播、BA/AB 模式、Mask 处理、Offset 管理、Softmax API、SelectWithBytesMask |
| 3. 关键参数 | perf_12_broadcast_mask.md (Variant B, D) | PATTERN_TYPE、maskMode、MaskOffset 结构体 |
| 4. 核心计算循环 | perf_12_broadcast_mask.md (Variant A~F 代码片段) | 优化前后对照 |
| 5. 关键修改点 | perf_12_broadcast_mask.md (Benefit/Trade-off 汇总) | 各 Variant 收益与代价 |
| 6. 注意事项 | perf_12_broadcast_mask.md (Trade-off)、perf_64_gm_address_conflict.md | 广播模式识别复杂度、GM 冲突规避 |
| 7. 常见问题 | perf_12_broadcast_mask.md (Trade-off) | mask 广播模式处理、offset 计算 |
| 8. 选型决策 | perf_12_broadcast_mask.md (When to Use) | 适用场景判断 |

## GM 地址冲突规避 (附加策略)

| 章节 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| 6. 注意事项 (补充) | perf_64_gm_address_conflict_avoidance.md | 多核 GM 地址 512B 冲突规避 |

## 溯源索引

- `perf_12_broadcast_mask.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_12_broadcast_mask.md`
- `perf_64_gm_address_conflict_avoidance.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_64_gm_address_conflict_avoidance.md`
