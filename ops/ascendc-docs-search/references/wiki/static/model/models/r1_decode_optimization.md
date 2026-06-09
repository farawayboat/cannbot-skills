---
id: wiki_static_model_models_r1_decode_optimization
title: DeepSeek-R1 Decode优化
created: 2026-06-03
updated: 2026-06-03
tags: [deepseek-r1, mla, mla-prolog-v2, fia, moe-ep, deepep]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/docs/models/deepseek-r1/deepseek_r1_decode_optimization.md"
---

# DeepSeek-R1 Decode优化

基于 Atlas A3 集群的 DeepSeek-R1 模型 decode 阶段推理性能优化，采用大 EP (Expert Parallel) 部署，结合 MLA 低秩压缩、融合算子、图模式等关键技术。

## MLA 低秩压缩优化

参考 DeepSeek 论文的低秩压缩方法，减少 KV Cache 内存占用、提升推理效率。实现位于 `DeepseekV3Attention` 类的 `forward_page_attention_mla_prolog` 函数。

- **MLA 前置计算优化**：使能 `npu_mla_prolog_v2` 融合 kernel，替换 Attention 计算前的 Q/K/V 线性层计算、RoPE、RmsNorm 及 KV Cache 更新等操作
- **Attention 计算优化**：使能 `npu_fused_infer_attention_score` 融合 kernel，加速 MLA 计算

## MoE EP 并行及融合算子

原始 MoE 实现通过 for 循环处理 `expert_num` 个 FFN 专家，效率较低。CANN 提供系列融合算子提升计算效率：

- **Router 计算优化**：`torch_npu.npu_moe_gating_top_k` — 对 router 结果排序并选取 top-k 专家
- **高性能专家计算**：`torch_npu.npu_grouped_matmul` — 同时处理多个专家计算，提高计算和搬运效率
- **多卡间通信路由**：`npu_moe_distribute_dispatch_v2` + `npu_moe_distribute_combine_v2` — 实现 EP 并行下多卡间通信，需检查 `HCCL_BUFFSIZE` 等环境变量配置

## MLP 线性层计算合并

原始 `DeepseekV3MLP` 中 `gate_proj`、`up_proj`、`down_proj` 三个 matmul 运算，合并 `gate_proj` 与 `up_proj` 为 `gate_up_proj` 提升整体计算效率。

## TorchAir 图模式

Decode 场景时延要求高，PyTorch eager_mode 下算子面临 host 下发 bound。TorchAir 提供 `torch.compile` 图模式后端，支持两种实现模式：

- **max-autotune**（`ge_graph`）：全图优化
- **reduce-overhead**（`acl_graph`）：降低调度开销

通过 YAML 配置 `exe_mode` 使能。

## MTP 投机推理

根据 DeepSeek 论文 MTP 方法实现投机推理，在未达到计算 bound 的场景下可实现推理加速。通过 `next_n` 参数使能。

## 集合通信 AIV 展开

利用 Device Vector Core 加速通信操作：

```shell
export HCCL_OP_EXPANSION_MODE=AIV
```

## SuperKernel 优化

decode 使能 `ge_graph` 图模式场景下，支持将所有 decode layers 优化在一个 SuperKernel scope 内，减少任务调度等待时间和调度开销。通过 `enable_superkernel` 开关使能，可在 `modeling_deepseek.py` 中调整 scope 范围。

## Benchmark

Atlas A3, DeepSeek-R1 W8A8C8 量化版本：

| Quant Mode | Global Batch Size | Seq Length | Chips | TPOT (ms) | Throughput (tokens/p/s) |
|------------|-------------------|------------|-------|-----------|--------------------------|
| W8A8C8     | 6144              | 4096       | 64    | 44.9      | 2138                     |

> 性能数据基于 MTP1 与 perfect eplb 配置采集，平均 1 个 draft token 中 accept token 为 0.7 个。

## 参考文档

- [DeepSeek-R1 Decode 优化原始文档](raw/static/model/cann-recipes-infer/docs/models/deepseek-r1/deepseek_r1_decode_optimization.md)
- [[DeepSeek-R1 Prefill 并行]] — Prefill 阶段并行策略
- [[NPU 图模式]] — TorchAir 图模式详解
- [[MTP 执行机制]] — MTP 投机推理框架
- [[Paged KV Cache]] — KV Cache 管理机制