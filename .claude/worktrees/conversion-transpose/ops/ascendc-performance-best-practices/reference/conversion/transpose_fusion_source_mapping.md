# Transpose Fusion Source Mapping

本文档记录 `transpose_fusion_design.md` 与 evolution 源文件的溯源关系。

## 1. 优化目标

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| 额外算子调用开销 | perf_59_output_transpose_fusion.md | 输出后调用独立 Transpose 算子 |
| 跨步访问效率低 | perf_26_stride_fused_transpose.md | 直接按转置维度访问 GM |
| UB 手动转置复杂 | perf_10_vectorized_copy.md (Variant A) | TransDataTo5HD 向量化转置 |
| 迭代式重复转置 | perf_44_transpose_buffer_resident.md | Sinkhorn 梯度迭代转置 |

## 2. 架构概览

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| DataCopy stride 跳写 | perf_26_stride_fused_transpose.md (Variant A) | `srcStride=0` 连读 + `dstStride` 跳写 |
| 头尾块单独处理 | perf_59_output_transpose_fusion.md (Variant B) | 头块/尾块单独 DataCopy |
| 变长序列转置 | perf_59_output_transpose_fusion.md (Variant C) | 动态 `tSize`/`tBase` 计算 |
| TransDataTo5HD 向量化 | perf_10_vectorized_copy.md (Variant A) | `TransposeBase16M8` / `16M16` |
| Transpose Buffer 常驻 | perf_44_transpose_buffer_resident.md (Variant A) | `gradTransposeBuf_` 迭代复用 |
| Gather 三步法 | perf_10_vectorized_copy.md (Variant K) | Transpose-Gather-ReTranspose |

## 3. 关键参数

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| DataCopyParams / DataCopyExtParams | perf_26_stride_fused_transpose.md, perf_59_output_transpose_fusion.md | blockCount/blockLen/srcStride/dstStride |
| TransDataTo5HDParams | perf_10_vectorized_copy.md (Variant A) | repeatTimes / addrList |
| 对齐参数 | perf_10_vectorized_copy.md (Variant A) | row 对齐 16/8, col 对齐 8/16 |
| 变长序列参数 | perf_59_output_transpose_fusion.md (Variant C) | actualSeqLengthsGmQ / tSize / tBase |

## 4. 核心计算循环

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| stride 转置优化前后 | perf_26_stride_fused_transpose.md (Variant A) | 独立 Transpose vs stride 跳写 |
| 头尾块处理 | perf_59_output_transpose_fusion.md (Variant B) | 统一处理 vs 头尾单独 |
| 变长序列转置 | perf_59_output_transpose_fusion.md (Variant C) | 固定长度 vs 动态 tSize |
| TransDataTo5HD 优化前后 | perf_10_vectorized_copy.md (Variant A) | 标量循环 vs 向量化转置 |
| Buffer 常驻优化前后 | perf_44_transpose_buffer_resident.md (Variant A) | 每迭代转置+DMA vs 首尾各一次 |
| Gather 三步法 | perf_10_vectorized_copy.md (Variant K) | 直接跨步 gather vs 转置后连续 gather |

## 5. 关键修改点

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| 各 Variant 收益与代价 | 各策略 Benefit/Trade-off | A~F 各 Variant 汇总 |
| stride 跳写效率 | perf_26_stride_fused_transpose.md | 零额外拷贝完成布局转换 |
| Buffer 常驻收益 | perf_44_transpose_buffer_resident.md | 迭代过程零 DMA 开销 |

## 6. 注意事项

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| stride uint16_t 限制 | perf_26_stride_fused_transpose.md | 最大 65535，超限用 DataCopyExtParams |
| blockLen 单位 | perf_59_output_transpose_fusion.md | DataCopyParams 为 32B |
| 单维度转置限制 | perf_26_stride_fused_transpose.md | 多维度需组合多次操作 |
| Buffer 常驻 UB 占用 | perf_44_transpose_buffer_resident.md | `tAlign_ × n_ × n_ × 4` 字节 |
| TransDataTo5HD 对齐 | perf_10_vectorized_copy.md (Variant A) | row/col 满足对齐要求 |
| 变长序列 GM 读取 | perf_59_output_transpose_fusion.md (Variant C) | 从 GM 读取 actualSeqLengths |
| stride 效率 | perf_59_output_transpose_fusion.md | 略低于连续搬运 |

## 7. 常见问题

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| DataCopyParams vs DataCopyExtParams | perf_26_stride_fused_transpose.md | stride 大小限制 |
| BNSD→NBSD dstStride 计算 | perf_59_output_transpose_fusion.md (Variant A) | 按目标布局跳写 |
| TransposeBase 选择 | perf_10_vectorized_copy.md (Variant A) | FP32 用 16M8，FP16 用 16M16 |
| Buffer 常驻收益评估 | perf_44_transpose_buffer_resident.md | 迭代次数 ≥ 3 |
| 多维度重排 | perf_26_stride_fused_transpose.md | 组合多次操作或 Gather |

## 8. 选型决策

| 内容 | 来源 evolution 文件 | 说明 |
|------|-------------------|------|
| 适用场景判断 | perf_59_output_transpose_fusion.md (When to Use) | 下游算子要求不同布局 |
| stride 转置场景 | perf_26_stride_fused_transpose.md (When to Use) | 单维度转置可表达为 stride |
| Buffer 常驻场景 | perf_44_transpose_buffer_resident.md (When to Use) | 迭代式算法行列交替访问 |

## 溯源索引

- `perf_10_vectorized_copy.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_10_vectorized_copy.md`
- `perf_26_stride_fused_transpose.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_26_stride_fused_transpose.md`
- `perf_44_transpose_buffer_resident.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_44_transpose_buffer_resident.md`
- `perf_59_output_transpose_fusion.md` → `/home/w30031530/Z-Search-main/evolution/meta_prompts/strategies/perf_59_output_transpose_fusion.md`
