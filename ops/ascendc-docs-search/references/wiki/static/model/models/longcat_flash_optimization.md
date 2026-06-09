---
id: wiki_static_model_models_longcat_flash_optimization
title: LongCat-Flash优化
created: 2026-06-03
updated: 2026-06-03
tags: [longcat, graph-mode, multi-stream, ulysses, ring-attention]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/docs/models/longcat-flash/longcat_flash_optimization.md"
---

# LongCat-Flash优化

基于 Atlas A3 的 LongCat-Flash 模型推理优化，涵盖图模式 + 编译缓存、多流并行 + 控核、权重预取、SuperKernel、MLA 低秩压缩、KVP 切分、MoE EP、MLP TP、AFD 分离等关键技术。

## 图模式与编译缓存

`LongcatFlashRunner` 覆写 `ModelRunner.graph_compile` 将模型编译为静态图（暂不支持 `acl_graph`）。使能图编译缓存缩短首次推理时延：

```python
if self.enable_cache_compile:
    case_name = "compile_cache/" + os.getenv("CASE_NAME")
    cache_model = self.model.decode
    if self.is_mtp:
        case_name += "_spec"
        cache_model = self.model.mtp_compile_decode
    cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), case_name)
    self.model.decode = tng.inference.cache_compile(cache_model, cache_dir=cache_dir,
                        config=compiler_config, dynamic=False, fullgraph=True, ge_cache=True)
```

主模型缓存 `./compile_cache/CASE_NAME`，MTP 模型缓存 `./compile_cache/CASE_NAME_spec`。

## 多流并行与控核

原始 LongCat-Flash 论文提供四阶段并行策略。本实践调整后：将第二段 Attention 和 FFN 专家提前执行，通过控制多流上的 AI Core 和 Vector Core 核数使双流计算时间接近，无明显拖尾。

- Stage1 不控核，默认占用全部核数
- Stage2 stream0 采用 c16v32 控核方案，stream1 采用 c8v16

```python
attn; layernorm
with npu_stream_switch(True, "1"):
    with limit_core_num(True, "8", "16"):
        router; dispatch; gmm; combine
with limit_core_num(True, "16", "32"):
    dense; attn; layernorm; dense
```

## 权重预取 (npu_prefetch)

在算子计算同时利用空闲带宽提前将访存 bound 算子权重从 HBM 搬运到 L2 Cache。最大可预取大小 = `HBM_bandwidth / time_available`。

预取调试流程：分析 profiling → 判断前序算子是否访存密集 → 计算预取理论大小 → 检查性能是否有劣化 → 调小预取大小或调整位置。

本模型针对 QBMM、MLAProlog、Matmul 等访存 bound 算子预取权重，MLAProlog 搬运 bound 较大，提前预取前置 QBMM 权重为其提供更大预取空间。

## SuperKernel

decode `ge_graph` 图模式下，按分流分核范围标定各 SuperKernel scope，减少调度开销。通过 `enable_superkernel` 开关使能。

## MLA 低秩压缩优化

Decode MLA 采用 DP 数据并行，`o_proj` 单独 TP 切分提升性能。

- **MLA 前置计算**：使能 `npu_mla_prolog_v3` 融合 kernel（Q/KV 线性层 + RoPE + RmsNorm + KVCache 更新）
- **Attention 计算**：使能 `npu_fused_infer_attention_score` 加速 MLA

### o_proj TP K轴切分

`o_proj` 输入维度 `num_heads × v_head_dim` 按 `o_proj_tp_size` 切分，`attn_output` 先 AlltoAll 使每 rank 拿到局部输入特征，执行线性变换后 ReduceScatter 求和+batch 维度切分。

## KVP 切分优化

面向长序列推理，将 KV Cache 沿 S 维度切分到多 rank 降低访存压力（暂不支持 MTP）。

- **Prefill**：根据 `kvp_size`/`kvp_rank` 对 slot_mapping 切分，分片轮转写入各 kvp_rank，每 rank 存储 1/kvp_size KVCache；Attention 复用 kvp_size 约束 `attn_tp_size=1`
- **Decode**：使能 `npu_fused_infer_attention_score` 的 `softmax_lse_flag`，每 kvp_rank 拿到部分 KVCache 的 attn_partial/lse_partial，通过 AlltoAll + `npu_attention_update` 归约
- 使能 KVP 时新增约束 `o_proj_tp_size = kvp_size`

## MoE EP 及融合算子

MoE EP 切分，路由/零计算专家均匀分布到每卡。

- **Router**：`torch_npu.npu_moe_gating_top_k` 排序选取 top-k 专家
- **Prefill**：路由专家 Double-Routing 计算策略
- **Decode**：`npu_grouped_matmul` 多专家并行计算 + `npu_moe_distribute_dispatch_v2/combine_v2` 多卡通信路由，`copy_expert_num` 支持零专家处理

## MLP 线性层优化

`gate_proj` + `up_proj` 合并为 `gate_up_proj`。`gate_up_proj` N 轴切分、`down_proj` K 轴切分到 `dense_tp` 域内不同 device（DP→TP→DP 转化，前后 AllGather/ReduceScatter），降低单 device 内存和权重搬运开销。Dense FFN 专家采用 TP8 切分。

## MTP 投机推理

支持 MTP1 和 MTP2，通过 `next_n` 参数使能。

## AFD (Attention-FFN Disaggregation)

将 MoE 模块独立部署在不同节点，Attention/MoE 通过 Send/Recv 跨节点通信。Attention 节点 LN 结果通过 Send 发到 FFN 节点，同时继续本节点计算；Send 完成后 Recv 等待 FFN 结果。Send/Recv 走 SDMA 不占 Vector 核，不再受控核约束。

FFN 侧计算瓶颈时，对 GMM/Matmul 访存 bound 算子在通信间隙预取权重降低整体耗时。

## 参考文档

- [LongCat-Flash 优化原始文档](raw/static/model/cann-recipes-infer/docs/models/longcat-flash/longcat_flash_optimization.md)
- [[NPU 图模式]] — TorchAir 图模式详解
- [[DeepSeek-R1 Decode优化]] — MLA/MoE 基础优化参考
- [[Paged KV Cache]] — KV Cache 管理机制
- [[PD 分离部署]] — Prefill-Decode 分离推理