# Conversion 族 Source Mapping

本文档记录 Conversion 族所有设计文档与 evolution 源文件的溯源关系。

## datacopy_optimization_design.md

| 章节 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| 1. 优化目标 | perf_10_vectorized_copy.md, perf_66_gm_512b_alignment.md, memory_coalescing.md | 向量化数据搬运、GM 512B 对齐、内存合并访问 |
| 2. 架构概览 | perf_24_nd2nz_format_copy.md, perf_25_datacopy_pad_alignment.md, perf_32_scatter_block_stride.md, perf_33_gather_offset_table.md, perf_56_datacopy_batch_output.md | ND2NZ、DataCopyPad、Scatter、Gather、批量输出 |
| 3. 关键参数 | perf_25_datacopy_pad_alignment.md, perf_66_gm_512b_alignment.md, perf_07_data_alignment.md | DataCopyExtParams、PadExtParams、对齐参数 |
| 4. 核心计算循环 | perf_10_vectorized_copy.md, perf_24_nd2nz_format_copy.md, perf_32_scatter_block_stride.md, perf_56_datacopy_batch_output.md | 优化前后对照 |
| 5. 关键修改点 | 各策略 Benefit/Trade-off 汇总 | 各 Variant 收益与代价 |
| 6. 注意事项 | perf_25_datacopy_pad_alignment.md, perf_66_gm_512b_alignment.md, memory_coalescing.md | 对齐约束、padding 限制、DMA 效率阈值 |
| 7. 常见问题 | 各策略 Trade-off | stride 超限、非对齐处理、批量计数管理 |
| 8. 选型决策 | 各策略 When to Use | 适用场景判断 |

## transpose_fusion_design.md

| 章节 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| 1. 优化目标 | perf_26_stride_fused_transpose.md, perf_59_output_transpose_fusion.md | 步长融合转置、输出转置融合 |
| 2. 架构概览 | perf_26_stride_fused_transpose.md, perf_44_transpose_buffer_resident.md, perf_59_output_transpose_fusion.md | srcStride=0 连读+dstStride 跳写、buffer 常驻、头尾块处理 |
| 3. 关键参数 | perf_26_stride_fused_transpose.md, perf_59_output_transpose_fusion.md | DataCopyExtParams stride、blockCount、blockLen |
| 4. 核心计算循环 | perf_26_stride_fused_transpose.md, perf_59_output_transpose_fusion.md | 优化前后对照 |
| 5. 关键修改点 | 各策略 Benefit/Trade-off 汇总 | 各 Variant 收益与代价 |
| 6. 注意事项 | perf_26_stride_fused_transpose.md, perf_44_transpose_buffer_resident.md | stride uint16_t 限制、buffer 大小、迭代次数 |
| 7. 常见问题 | 各策略 Trade-off | 头尾块边界、变长序列、多维度重排 |
| 8. 选型决策 | 各策略 When to Use | 适用场景判断 |

## 溯源索引

- `perf_10_vectorized_copy.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_10_vectorized_copy.md`
- `perf_24_nd2nz_format_copy.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_24_nd2nz_format_copy.md`
- `perf_25_datacopy_pad_alignment.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_25_datacopy_pad_alignment.md`
- `perf_26_stride_fused_transpose.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_26_stride_fused_transpose.md`
- `perf_32_scatter_block_stride.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_32_scatter_block_stride.md`
- `perf_33_gather_offset_table.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_33_gather_offset_table.md`
- `perf_44_transpose_buffer_resident.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_44_transpose_buffer_resident.md`
- `perf_56_datacopy_batch_output.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_56_datacopy_batch_output.md`
- `perf_59_output_transpose_fusion.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_59_output_transpose_fusion.md`
- `perf_66_gm_512b_alignment.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_66_gm_512b_alignment.md`
- `perf_07_data_alignment.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_07_data_alignment.md`
- `memory_coalescing.md` → `/home/w30031530/Z-Search-main/evolution/knowledge_base/optimization_patterns/memory_coalescing.md`
