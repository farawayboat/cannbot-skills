# Broadcast & Mask Operations Source Mapping

本文档记录 `broadcast_mask_design.md` 与 evolution 源文件的溯源关系。

## 1. 优化目标

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| 标量-向量混合操作问题 | perf_12_broadcast_mask.md (Variant A) | apply_adagrad_d 标量广播优化 |
| 运行时广播模式判断问题 | perf_12_broadcast_mask.md (Variant B) | masked_scatter_with_position BA/AB 模式 |
| float mask 精度与带宽问题 | perf_12_broadcast_mask.md (Variant C, F) | scaled_masked_softmax_grad_v2 / v2 mask 处理 |
| GM 多核地址冲突问题 | perf_64_gm_address_conflict_avoidance.md | 多核并行访问 GM 冲突 |

## 2. 架构概览

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| 标量 Duplicate 广播 | perf_12_broadcast_mask.md (Variant A) | `Vec::Duplicate<U>` 广播标量 |
| BA/AB 编译期模式分发 | perf_12_broadcast_mask.md (Variant B) | `CanBroadcastBAOrAB` + `if constexpr` |
| SelectWithBytesMask 精确 mask | perf_12_broadcast_mask.md (Variant C, F) | bool mask + 高阶 API |
| MaskOffset 偏移管理 | perf_12_broadcast_mask.md (Variant D) | batch/channel 广播偏移 |
| SoftMax 高阶 API | perf_12_broadcast_mask.md (Variant E) | `SoftMax<T, false, false>` |
| GM 地址冲突规避 | perf_64_gm_address_conflict_avoidance.md | 错位访问 + 行切分 |

## 3. 关键参数

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| PATTERN_TYPE / maskMode | perf_12_broadcast_mask.md (Variant B, D) | 广播模式与 mask 模式字段 |
| MaskOffset 结构体 | perf_12_broadcast_mask.md (Variant D) | batchOffset / channelOffset / lineOffset |
| SoftMaxTiling | perf_12_broadcast_mask.md (Variant E) | Host 侧 `SoftMaxTilingFunc` 计算 |
| 对齐参数 | perf_12_broadcast_mask.md (Variant D, Z) | padLineNum / alignedMaskWidth / paddingNum |

## 4. 核心计算循环

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| 标量广播优化前后 | perf_12_broadcast_mask.md (Variant A) | `Muls` vs `Duplicate+Mul` |
| BA/AB 模式优化前后 | perf_12_broadcast_mask.md (Variant B) | 运行时判断 vs 编译期分发 |
| mask 应用优化前后 | perf_12_broadcast_mask.md (Variant C, F) | Add mask vs SelectWithBytesMask |
| SoftMax 优化前后 | perf_12_broadcast_mask.md (Variant E) | 手动 softmax vs 高阶 API |
| GM 冲突规避前后 | perf_64_gm_address_conflict_avoidance.md | 同地址访问 vs 错位访问/行切分 |

## 5. 关键修改点

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| 各 Variant 收益与代价 | perf_12_broadcast_mask.md (Benefit/Trade-off) | A~F 各 Variant 的 Benefit/Trade-off 汇总 |
| GM 冲突规避收益 | perf_64_gm_address_conflict_avoidance.md | 消除串行等待，降低 MTE2/MTE3 时间 |

## 6. 注意事项

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| SelectWithBytesMask 语义 | perf_12_broadcast_mask.md (Variant F) | mask=true 取 value，否则取 src |
| 广播模式识别在 Host 端 | perf_12_broadcast_mask.md (Variant B) | `CanBroadcastBAOrAB` Host 侧识别 |
| 对齐约束 | perf_12_broadcast_mask.md (Variant D, Z) | 32B 对齐要求 |
| SoftMax buffer 复用 | perf_12_broadcast_mask.md (Variant E) | 临时 buffer 与共享 buffer 复用 |
| GM 冲突规避约束 | perf_64_gm_address_conflict_avoidance.md | 需 SyncAll、行切分尾行负载 |

## 7. 常见问题

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| SelectWithBytesMask vs Add mask | perf_12_broadcast_mask.md (Variant F) | bool 1B vs float 4B，语义清晰 |
| 跨 batch/channel mask 广播 | perf_12_broadcast_mask.md (Variant D) | MaskOffset 管理 |
| BA/AB 降级策略 | perf_12_broadcast_mask.md (Variant B) | 通用逐元素或 Host 端展开 |
| GM 冲突诊断 | perf_64_gm_address_conflict_avoidance.md | Profiling aiv_mte2_time / aiv_mte3_time |

## 8. 选型决策

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| 适用场景判断 | perf_12_broadcast_mask.md (When to Use) | mask 输入、广播维度、条件选择 |
| GM 冲突场景 | perf_64_gm_address_conflict_avoidance.md (When to Use) | 多核并行、行宽 ≤ 512B |

## 溯源索引

- `perf_12_broadcast_mask.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_12_broadcast_mask.md`
- `perf_64_gm_address_conflict_avoidance.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_64_gm_address_conflict_avoidance.md`
