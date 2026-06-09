---
title: DeepSeek-R1 Prefill 并行
ID: wiki_static_model_parallelism_r1_prefill_parallel
tags: [mla, dp, sp-tp-sp, double-routing, eplb, micro-batch]
sources: ["raw/static/model/cann-recipes-infer/docs/models/deepseek-r1/deepseek_r1_prefill_optimization.md"]
created: 2026-06-03
updated: 2026-06-03
---

# DeepSeek-R1 Prefill 并行

基于 Atlas A3 集群的 DeepSeek-R1 prefill 阶段并行部署和性能优化策略，采用混合切分、Double-Routing、micro-batch 等关键技术，在 perfect EPLB 下实现 6.5k tokens/卡/s 吞吐。

## MLA DP 切分策略

Prefill MLA 部分采用纯 DP 计算：每卡部署完整模型权重，不做切分。

优点：(1) 避免多卡冗余 KV-Cache；(2) MLA 无通信算子，prefill 阶段易用满算力，请求数据量大时易获高吞吐。

缺点：(1) 计算负载不均——输入序列长度参差不齐，短序列卡提前完成需等待；(2) TTFT 被延长——请求数低于卡数时部分卡空闲，凑齐批次则延迟处理。

## SP-TP-SP 混合切分

对输入序列采用 batch + seq_len 合轴转换为 token 数量，对 token 进行 SP 切分均匀分发到各卡：

1. 多个请求序列拼接后 padding 到卡数最小整数倍，SP 切分，每卡 token 数相同
2. FlashAttention 采用 TP 策略，Attention head 均匀分布到每卡
3. FA 计算完成后 AlltoAll 将 TP 转为 SP 切分（通信量更小）；此时 o_proj 需全载权重，内存更高

优势：(1) TTFT 更短，长序列可均匀分布到各卡；(2) MLA 计算负载均匀，padding 仅到卡数倍数，几乎无冗余计算。

代价：(1) 每卡需存完整 KV-Cache，存在冗余（可分卡存储规避）；(2) MLA 引入 AllGather/AlltoAll 通信（可通过 micro-batch 优化）。

总结：请求量大/KV-Cache 内存占用高时用 DP 策略提升吞吐；请求数少/分布不均/单次请求序列长时用 SP-TP-SP 策略降低时延。

## MoE Double-Routing

MoE 部分采用 EP 切分策略，路由专家采用 Double-Routing 计算，每卡完成 2 次 init-routing 和 finalize-routing：

1. `npu_moe_init_routing_v2` 对本卡 token expand 排序，获取 tokens_per_expert 和 expanded_row_idx
2. tokens_per_expert 做 AlltoAll + ReduceSum 获得 input_splits / output_splits
3. AlltoAll 通信交互 token，每卡专家获取对应 token
4. `npu_moe_re_routing` 完成二次路由，得到排序后的 hidden_states_ordered_by_experts、gathered_ids_unsort、tokens_per_local_expert
5. 完成路由专家和共享专家计算
6. `torch.index_select` 恢复 token 顺序（与二次 routing 对应的 finalize-routing）
7. AlltoAll 把 token 获取回本卡
8. `npu_moe_finalize_routing` 恢复原始排序并完成路由专家和共享专家加权求和

优势：(1) 峰值内存较低，每卡只获取对应专家 token；(2) 通信量更低。

## TND / NTD 格式

常规 FA 采用 BNSD 格式，不定长场景需 padding 导致计算浪费。TND 格式对 batch + seq_len 合轴为 token 数，无需 padding。

NTD 格式优势：(1) FA 计算效率提升 15%（相对 TND）；(2) 配合 matmul 权重拆分及 FA 支持独立 NoPE/RoPE 输入，消除 split/concat/transpose 开销。

## micro-batch 优化

Prefill 计算bound但有30%通信占比。将输入拆为2个 micro-batch，双流构造两条流水线，计算和通信并行：

1. 计算划分为6阶段：atten、init_routing、dispatch、mlp、combine、finalize_routing
2. 两个 micro-batch 处理（每卡2个4K请求则每个 micro-batch 处理1个）
3. 通信不能用 HCCL_OP_EXPANSION_MODE 的 AIV 模式，用默认 SDMA
4. 创建通信流：`torch.npu.Stream()`，计算在 current_stream，通信在 stream1
5. 通过 `record_event` / `wait_event` 同步两条流

性能结果（Atlas A3 16卡，64×4K输入，perfect EPLB）：

| 切分策略 | 时延(ms) | 总吞吐(tokens/s) | 平均吞吐(tokens/卡/s) |
|---------|---------|-----------------|---------------------|
| MLA-DP32 + MoE-EP32 | 3128 | 83805 | 5237 |
| MLA-DP32 + MoE-EP32 + micro-batch | 2512 | 104356 | 6522 |

micro-batch 特性带来 25% 性能提升。需注意：(1) 计算和通信线性度较好；(2) 未出现 host bound。

## weightNZ 格式

Matmul 类算子使能 weightNZ 格式（512Bytes 对齐），提升带宽访问效率。int8 [16384, 7168] 转 NZ 格式为 [224, 1024, 16, 32]。

## 参考文档

- [DeepSeek-R1 Prefill 优化（原始文档）](raw/static/model/cann-recipes-infer/docs/models/deepseek-r1/deepseek_r1_prefill_optimization.md)
- 相关框架页面：[[wiki/static/model/parallelism/online_split_weight.md]]（权重在线切分机制）
- 相关框架页面：[[wiki/static/model/parallelism/cann_shmem.md]]（SHMEM 通算融合）
- 相关框架页面：[[wiki/static/model/models/deepseek_r1.md]]（DeepSeek-R1 模型实现）