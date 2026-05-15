# Evolution 最佳实践 → ascendc-performance-best-practices 归类映射表

> 本表记录所有 evolution 文件到目标 skill 的映射关系，逐条溯源。

## 一、Phase 1：新建 6 个"规划中"族（优先）

### 1.1 Elementwise 逐元素类

| Worktree 名称 | 目标文件 | 来源 evolution 文件 | 说明 |
|---|---|---|---|
| `cannbot-skills-elementwise-guide` | `reference/elementwise/guide.md` | strategy-index.md (Element-wise 行) | 策略索引，无直接 evolution 文件 |
| `cannbot-skills-elementwise-double-buffer` | `reference/elementwise/double_buffer_design.md` | perf_01_double_buffer.md, perf_19~22_custom_buffer.md, knowledge_base/optimization_patterns/double_buffering.md | 双缓冲通用优化，Elementwise 是 memory-bound 典型场景 |
| `cannbot-skills-elementwise-vector-efficiency` | `reference/elementwise/vector_efficiency_design.md` | perf_67_vector_counter.md, perf_69_ub_fused_vector.md, perf_84_vector_compute_patterns.md, knowledge_base_a5/optimization_patterns/loop_unrolling.md | Vector 计算效率优化 |
| `cannbot-skills-elementwise-ub-resident` | `reference/elementwise/ub_resident_design.md` | perf_81_resident_ub_tbuf_reuse.md, perf_85_on_chip_buffer_zone.md, perf_65_ub_bank_conflict.md | UB 常驻复用与 bank 冲突规避 |

### 1.2 Broadcast 广播类

| Worktree 名称 | 目标文件 | 来源 evolution 文件 | 说明 |
|---|---|---|---|
| `cannbot-skills-broadcast-guide` | `reference/broadcast/guide.md` | strategy-index.md (Broadcast/Mask 行) | 策略索引 |
| `cannbot-skills-broadcast-mask` | `reference/broadcast/broadcast_mask_design.md` | perf_12_broadcast_mask.md, perf_64_gm_address_conflict.md | 广播与掩码操作优化 |

### 1.3 Conversion 数据转换类

| Worktree 名称 | 目标文件 | 来源 evolution 文件 | 说明 |
|---|---|---|---|
| `cannbot-skills-conversion-guide` | `reference/conversion/guide.md` | strategy-index.md (Index/Scatter 行) | 策略索引 |
| `cannbot-skills-conversion-datacopy` | `reference/conversion/datacopy_optimization_design.md` | perf_10_vectorized_copy.md, perf_24_nd2nz.md, perf_25_datacopy_pad.md, perf_32_scatter.md, perf_33_gather.md, perf_56_datacopy_batch.md, perf_66_gm_512b_alignment.md, knowledge_base/optimization_patterns/memory_coalescing.md | 数据搬运与格式转换优化 |
| `cannbot-skills-conversion-transpose` | `reference/conversion/transpose_fusion_design.md` | perf_26_stride_fused_transpose.md, perf_44_transpose_buffer.md, perf_59_output_transpose.md | 转置融合优化 |

### 1.4 Convolution 卷积类

| Worktree 名称 | 目标文件 | 来源 evolution 文件 | 说明 |
|---|---|---|---|
| `cannbot-skills-convolution-guide` | `reference/convolution/guide.md` | strategy-index.md (Pooling/Gather 行) | 策略索引 |
| `cannbot-skills-convolution-tail` | `reference/convolution/tail_block_design.md` | perf_11_tail_block.md, perf_07_data_alignment.md | 尾块处理与对齐优化 |

### 1.5 NN 神经网络类

| Worktree 名称 | 目标文件 | 来源 evolution 文件 | 说明 |
|---|---|---|---|
| `cannbot-skills-nn-guide` | `reference/nn/guide.md` | strategy-index.md (Flash Attention, CV FFN, CV Matmul 行) | 策略索引 |
| `cannbot-skills-nn-fa-pipeline` | `reference/nn/flash_attention_pipeline_design.md` | perf_14_cv_pipeline_preload.md, perf_18_l1_7buf.md, perf_29_crosscore_sync.md, perf_80_sink_task.md, perf_05_pipeline_sync.md, perf_28_hardevent_producer_consumer.md, perf_30_dense_pipebarrier.md, knowledge_base/optimization_patterns/pipeline_overlap.md, knowledge_base_a5/vf_programming/vf_fusion_rules.md, knowledge_base_a5/vf_programming/simd_vf_basics.md, knowledge_base_a5/vf_programming/simd_simt_hybrid.md | FlashAttention/CV 融合流水线 |
| `cannbot-skills-nn-fa-partition` | `reference/nn/flash_attention_partition_design.md` | perf_16_cost_driven.md, perf_17_cv_parallel.md, perf_51_dynamic_aic_aiv.md, perf_57_flashdecode.md, perf_58_tnd.md, perf_75_dual_aiv.md, perf_04_load_balance.md, knowledge_base/optimization_patterns/causal_block_skip.md, knowledge_base/algorithm_insights/attention_family.md | 分区分核与负载均衡 |
| `cannbot-skills-nn-fa-memory` | `reference/nn/flash_attention_memory_design.md` | perf_53_l1_resident.md, perf_60_kv_nz.md, perf_61_l2_cache.md, perf_62_sparse_dense.md, perf_76_v_template.md, perf_77_l1_chunk.md, perf_08_ub_memory_mgmt.md, knowledge_base_a5/vf_programming/hardware_loop.md | 内存优化与 KV Cache |
| `cannbot-skills-nn-moe-fusion` | `reference/nn/moe_fusion_design.md` | perf_50_swiglu.md, perf_73_cv_parallel.md, perf_88_multiphase.md, perf_09_deterministic_output.md, perf_37_grad_accumulator.md, perf_40_workspace_double_buffer.md, perf_42_workspace_zone.md, perf_43_grad_pingpong.md | MoE FFN 融合与 Workspace 管理 |

### 1.6 Random 随机类

| Worktree 名称 | 目标文件 | 来源 evolution 文件 | 说明 |
|---|---|---|---|
| `cannbot-skills-random-guide` | `reference/random/guide.md` | strategy-index.md | 策略索引 |
| `cannbot-skills-random-launch` | `reference/random/launch_overhead_design.md` | perf_54_launch_overhead.md, perf_13_special_algorithms.md | 小 kernel 合并与 launch 开销优化 |

---

## 二、Phase 2：已有 3 个族补充

### 2.1 MatMul 矩阵乘类

| Worktree 名称 | 目标文件 | 来源 evolution 文件 | 说明 |
|---|---|---|---|
| `cannbot-skills-matmul-advanced-api` | `reference/matmul/advanced_api_design.md` | perf_46_matmulimpl.md, perf_63_iterate_async.md, perf_71_ibshare.md, perf_78_onchip_cache.md, perf_86_transport.md, perf_87_manual_mmad.md, knowledge_base_a5/optimization_patterns/register_reuse.md, knowledge_base_a5/optimization_patterns/instruction_dual_issue.md, knowledge_base_a5/regbase_api/*.md, knowledge_base_a5/translation_rules/*.md | Matmul API 高级用法与 A5 优化 |
| `cannbot-skills-matmul-tiling` | `reference/matmul/tiling_partition_design.md` | perf_02_adaptive_tiling.md, perf_03_small_d_optimization.md, perf_47_diagonal.md, perf_72_split_k.md, perf_83_l1_resident.md, knowledge_base/optimization_patterns/tiling_strategies.md | 高级分块与分区策略 |
| `cannbot-skills-matmul-l2-cache` | `reference/matmul/l2_cache_design.md` | perf_52_l2_cache_hint.md, perf_74_selective_l2.md | L2 Cache 优化 |
| `cannbot-skills-matmul-quant` | `reference/matmul/quantization_design.md` | perf_48_multi_quant.md, perf_49_hw_dequant.md, perf_70_fp_inline_quant.md, perf_34_weight_load_once.md, perf_35_tbuf_resident.md | 量化相关优化 |

### 2.2 Reduction 归约类（Softmax）

| Worktree 名称 | 目标文件 | 来源 evolution 文件 | 说明 |
|---|---|---|---|
| `cannbot-skills-reduction-opt` | `reference/softmax/reduction_optimization_design.md` | perf_38_softmax_state.md, perf_55_block_reduce.md, perf_68_low_latency.md, perf_41_gamma_scale_resident.md, perf_06_multi_algo_selection.md, knowledge_base/algorithm_insights/reduction_ops.md, knowledge_base_a5/optimization_patterns/low_latency_reduce.md | 归约与 Softmax 优化 |

### 2.3 RadixSort 基数排序类

| Worktree 名称 | 目标文件 | 来源 evolution 文件 | 说明 |
|---|---|---|---|
| `cannbot-skills-sort-topk` | `reference/sort/topk_index_cache_design.md` | perf_45_topk_index.md | TopK 索引缓存优化 |

---

## 三、Phase 3：acc_ / dtype_ 系列（放最后）

### 3.1 精度优化（acc_）

| Worktree 名称 | 目标文件 | 来源 evolution 文件 | 归属族 |
|---|---|---|---|
| `cannbot-skills-acc-fp32` | `reference/softmax/fp32_intermediate_design.md` | acc_01_fp32_intermediate.md | Reduction |
| `cannbot-skills-acc-welford` | `reference/softmax/welford_design.md` | acc_02_welford_algorithm.md | Reduction |
| `cannbot-skills-acc-rounding` | `reference/elementwise/rounding_mode_design.md` | acc_03_rounding_mode.md | Elementwise |
| `cannbot-skills-acc-softmax-stability` | `reference/softmax/softmax_stability_design.md` | acc_05_softmax_stability.md | Reduction |
| `cannbot-skills-acc-rsqrt` | `reference/softmax/high_precision_rsqrt_design.md` | acc_06_high_precision_rsqrt.md | Reduction |
| `cannbot-skills-acc-index` | `reference/conversion/index_boundary_design.md` | acc_07_index_boundary.md | Conversion |
| `cannbot-skills-acc-quant` | `reference/matmul/quant_precision_design.md` | acc_08_quant_precision.md | MatMul |

### 3.2 数据类型（dtype_）

| Worktree 名称 | 目标文件 | 来源 evolution 文件 | 归属族 |
|---|---|---|---|
| `cannbot-skills-dtype-mixed` | `reference/elementwise/mixed_precision_design.md` | dtype_01_mixed_precision.md | Elementwise |
| `cannbot-skills-dtype-template` | `reference/elementwise/template_kernel_design.md` | dtype_02_template_kernel.md | Elementwise |
| `cannbot-skills-dtype-tilingkey` | `reference/elementwise/tilingkey_dispatch_design.md` | dtype_03_tilingkey_dispatch.md | Elementwise |
| `cannbot-skills-dtype-fp8` | `reference/matmul/fp8_int4_conversion_design.md` | dtype_04_fp8_int4_conversion.md | MatMul |
| `cannbot-skills-dtype-bf16` | `reference/elementwise/bf16_handling_design.md` | dtype_05_bf16_special_handling.md | Elementwise |

---

## 四、未归类/通用策略分配

以下 omni-ops 通用策略已按适用性分配到上述各 design.md 中：

| 策略 ID | 原始文件 | 分配目标 design.md |
|---|---|---|
| P5 | perf_05_pipeline_sync.md | nn/flash_attention_pipeline_design.md (流水同步核心) |
| P6 | perf_06_multi_algo_selection.md | softmax/reduction_optimization_design.md (归约多算法) |
| P7 | perf_07_data_alignment.md | convolution/tail_block_design.md (对齐约束) |
| P8 | perf_08_ub_memory_mgmt.md | nn/flash_attention_memory_design.md (UB 内存管理) |
| P13 | perf_13_special_algorithms.md | random/launch_overhead_design.md (特殊算法调度) |
| P28 | perf_28_hardevent_producer_consumer.md | nn/flash_attention_pipeline_design.md (事件同步) |
| P30 | perf_30_dense_pipebarrier_vector.md | nn/flash_attention_pipeline_design.md (密集同步) |
| P64 | perf_64_gm_address_conflict.md | broadcast/broadcast_mask_design.md (GM 冲突) |
| P82 | perf_82_manual_multi_buffer_pipeline_policy.md | elementwise/double_buffer_design.md (手动 BufferPolicy) |
