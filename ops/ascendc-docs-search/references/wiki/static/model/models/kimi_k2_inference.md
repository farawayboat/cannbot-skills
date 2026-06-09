---
id: wiki_static_model_models_kimi_k2_inference
title: Kimi-K2-Thinking推理
created: 2026-06-03
updated: 2026-06-03
tags: [kimi-k2, w4a16, mla, flash-decode, ep, thinking]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/docs/models/kimi-k2-thinking/kimi_k2_thinking_inference_guide.md"
---

# Kimi-K2-Thinking推理

Moonshot AI 发布的 Kimi-K2-Thinking 思考模型，擅长深度推理。结构与 Kimi-K2 保持一致，原生支持 **MOE W4A16 + Attention BF16** 混合精度模式，兼顾推理性能与效果。基础优化点可平滑继承 DeepSeek-R1。

## Highlights

- 0day 支持 256K 序列推理部署，适配 SGLang
- 原生 W4A16 量化模式：MOE GroupedMatmul W4A16 计算，Attention BF16 精度
- Flash Decode MLA 加速机制降低时延、提升算力利用率
- 最小部署单元单机（4K 序列），支持多机大 EP（256K 序列）

## 并行策略

Atlas A3 推荐 PD 分离部署，Prefill M 个节点，Decode N 个节点，每节点 8 卡，M/N 在 1~24 内动态调整。

### Prefill — CP + EP

长序列 Prefill Attention 选用 **CP (Context Parallel)** 并行，多 rank 均摊长序列计算，降低单 rank 计算量和激活值内存，TTFT 更可控。MoE 沿用 EP 并行兼顾吞吐与时延。

### Decode — DP + EP + 局部TP

沿用 DeepSeek V3.1 部署策略：Attention DP + MoE EP。O_proj 和 LM_Head 权重内存大且为访存瓶颈，采用局部 TP 切分；Embedding 同样 TP 切分降低内存占用；TP 域控制在单机内。

## 融合 Kernel

整网使用 MLAProlog、FusedInferAttentionScore、MoeDistributeDispatch、MoeDistributeCombine、GroupedMatmul 等融合 Kernel，为同类模型昇腾落地提供实践参考。

### MOE W4A16 量化

MOE GroupedMatmul 采用 W4A16 计算（权重 4bit 量化，激活 BF16），Attention 保留 BF16 精度。配套 GroupedMatmul 算子实现已开源。

### Flash Decode MLA

针对小 batch size、长序列生产场景，Decode MLA 实现 Flash Decode 加速机制，有效降低时延并提升算力利用率。配套 FusedInferAttentionScore 算子实现已开源。

## MTP 投机推理

Kimi-K2-Thinking Attention Head 数从 128 精简至 64，计算量显著降低，更利好 MTP 场景：Attention 本身计算负载更轻，MTP 模式下更难触及计算瓶颈。

代码已支持多头 MTP 功能，若具备训练完成的 MTP 权重可直接启用推理加速。

## 参考文档

- [Kimi-K2-Thinking 推理原始文档](raw/static/model/cann-recipes-infer/docs/models/kimi-k2-thinking/kimi_k2_thinking_inference_guide.md)
- [[DeepSeek-R1 Decode优化]] — 基础优化点可平滑继承
- [[Paged KV Cache]] — KV Cache 管理机制
- [[MTP 执行机制]] — MTP 投机推理框架
- [[PD 分离部署]] — Prefill-Decode 分离推理