# DataCopy Optimization Source Mapping

本文档记录 `datacopy_optimization_design.md` 与 evolution 源文件的溯源关系。

## 1. 优化目标

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| 非对齐访问惩罚 | perf_66_gm_512b_alignment.md | 32B 对齐最差时仅为 512B 对齐的 70% |
| 小批量多次搬运 | perf_56_datacopy_batch_output.md | 循环内每次迭代独立 DataCopy |
| 格式转换额外开销 | perf_24_nd2nz_format_copy.md | 独立 TransData 算子增加 L1 读写 |
| 非连续内存访问低效 | perf_32_scatter_block_stride.md, perf_33_gather_offset_table.md | 逐元素访问无法利用 SIMD |
| 内存访问模式未优化 | memory_coalescing.md | 跨步访问导致大量小传输 |

## 2. 架构概览

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| DataCopyPad 自动对齐 | perf_25_datacopy_pad_alignment.md | `DataCopyPadExtParams` 自动补零 |
| ND→NZ 融合格式转换 | perf_24_nd2nz_format_copy.md | `Nd2NzParams` 搬运+格式变换 |
| 批量 DataCopy 合并 | perf_56_datacopy_batch_output.md | 循环内累积，循环外统一写回 |
| 向量化 Gather | perf_33_gather_offset_table.md | 预计算偏移表 + Gather 指令 |
| 向量化 Scatter | perf_32_scatter_block_stride.md | `inputStride0_ / inputStride1_` 非连续寻址 |
| Stride 非连续列提取 | perf_26_stride_fused_transpose.md (Variant B) | `blockLen + srcStride` 一次提取 |
| GM 512B 对齐带宽 | perf_66_gm_512b_alignment.md | `AlignUp(offset, 512)` |
| DMA 效率阈值 | memory_coalescing.md | 传输大小与效率关系 |

## 3. 关键参数

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| DataCopyExtParams | perf_10_vectorized_copy.md (Variant B), perf_26_stride_fused_transpose.md | blockCount/blockLen/srcStride/dstStride |
| DataCopyPadExtParams | perf_25_datacopy_pad_alignment.md | isPad/leftPadding/rightPadding/paddingValue |
| Nd2NzParams | perf_24_nd2nz_format_copy.md | nValue/dValue/srcDValue/dstNzC0Stride |
| 对齐参数 | perf_66_gm_512b_alignment.md, perf_07_data_alignment.md | 32B/512B 对齐计算 |

## 4. 核心计算循环

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| DataCopyPad 优化前后 | perf_25_datacopy_pad_alignment.md (Variant A) | 自动补零对齐搬运 |
| ND2NZ 优化前后 | perf_24_nd2nz_format_copy.md (Variant A) | 独立 TransData vs 融合搬运 |
| 批量输出优化前后 | perf_56_datacopy_batch_output.md (Variant A) | 循环内多次 vs 循环外统一 |
| Gather 优化前后 | perf_33_gather_offset_table.md (Variant A) | 逐元素 vs 偏移表+Gather |
| Scatter 优化前后 | perf_32_scatter_block_stride.md (Variant A) | 逐元素 vs stride 寻址 |
| Stride 列提取 | perf_26_stride_fused_transpose.md (Variant B) | 搬运全部 vs 一次提取 |
| GM 对齐优化前后 | perf_66_gm_512b_alignment.md (Variant A) | 无对齐 vs 512B 对齐 |

## 5. 关键修改点

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| 各 Variant 收益与代价 | 各策略 Benefit/Trade-off | A~F 各 Variant 汇总 |
| DMA 效率提升 | memory_coalescing.md | 大传输 vs 小传输 |

## 6. 注意事项

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| rightPadding 限制 | perf_25_datacopy_pad_alignment.md | uint8_t 最大 255 字节 |
| 补零数据安全性 | perf_25_datacopy_pad_alignment.md | ReduceSum 安全，ReduceMax 可能受影响 |
| ND2NZ 对齐要求 | perf_24_nd2nz_format_copy.md | fp16 为 16，fp8 为 32 |
| stride uint16_t 限制 | perf_26_stride_fused_transpose.md | 最大 65535 |
| Scatter MTE3 效率 | perf_32_scatter_block_stride.md | 逐行写出，适合行数少 |
| Gather 偏移表占用 | perf_33_gather_offset_table.md | 元素数 × 4 字节 |
| GM 512B 对齐 | perf_66_gm_512b_alignment.md | 偏移量保持 512B 对齐 |
| DMA 效率阈值 | memory_coalescing.md | < 256B 效率差，> 4096B 好 |

## 7. 常见问题

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| DataCopyPad padding 值 | perf_25_datacopy_pad_alignment.md | 补零或特定值 |
| ND2NZ 不同数据类型对齐 | perf_24_nd2nz_format_copy.md | fp16/fp8 对齐基数 |
| 批量 DataCopy 尾块 | perf_56_datacopy_batch_output.md | tailSplitSize 处理 |
| Gather 偏移表预计算 | perf_33_gather_offset_table.md | Init 阶段一次计算 |
| DMA 效率诊断 | memory_coalescing.md | Profiling 指标 |

## 8. 选型决策

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| 适用场景判断 | 各策略 When to Use | 数据搬运、格式转换、内存重排 |
| 对齐场景 | perf_66_gm_512b_alignment.md (When to Use) | Atlas A2、GM 搬运、带宽低 |
| 批量合并场景 | perf_56_datacopy_batch_output.md (When to Use) | 循环内多次 UB2GM |

## 溯源索引

- `perf_10_vectorized_copy.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_10_vectorized_copy.md`
- `perf_24_nd2nz_format_copy.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_24_nd2nz_format_copy.md`
- `perf_25_datacopy_pad_alignment.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_25_datacopy_pad_alignment.md`
- `perf_26_stride_fused_transpose.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_26_stride_fused_transpose.md`
- `perf_32_scatter_block_stride.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_32_scatter_block_stride.md`
- `perf_33_gather_offset_table.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_33_gather_offset_table.md`
- `perf_56_datacopy_batch_output.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_56_datacopy_batch_output.md`
- `perf_66_gm_512b_alignment.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_66_gm_512b_alignment.md`
- `perf_07_data_alignment.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_07_data_alignment.md`
- `memory_coalescing.md` → `/home/w30031530/Z-Search-main/evolution/knowledge_base/optimization_patterns/memory_coalescing.md`
