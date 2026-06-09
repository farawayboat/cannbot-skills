---
id: wiki_static_model_models_longcat_flash_lite_inference
title: LongCat-Flash-Lite推理
created: 2026-06-03
updated: 2026-06-03
tags: [longcat-flash-lite, mla, sparse-moe, n-gram, mla-absorb, ge-graph, mla-prolog-v3, mc2]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/longcat_flash_lite/README.md"
---

# LongCat-Flash-Lite推理

LongCat-Flash-Lite 基于 MLA + Sparse MoE + N-gram Embedding 架构的稀疏专家混合模型。本样例完成 NPU 优化适配，包括 Paged Attention 缓存管理、融合算子替换、GE 图模式加速、EP 并行与多 batch 支持。

## 模型结构

| 参数 | 值 |
|------|-----|
| 架构 | MoE LLM (MLA + Sparse MoE + N-gram Embedding) |
| hidden_size | 3072 |
| num_layers | 14 (dual sub-layer) |
| num_attention_heads | 32 |
| n_routed_experts | 256 |
| zero_expert_num | 128 (identity) |
| moe_topk | 12 |
| vocab_size | 131072 |
| dtype | bfloat16 |

## 环境依赖

| 依赖 | 说明 |
|------|------|
| CANN | 按版本下载对应 cann-toolkit + cann-kernels |
| torch_npu | 按版本下载对应安装包 |
| 硬件 | Atlas A2/A3 |

## 权重准备

下载 [meituan-longcat/LongCat-Flash-Lite](https://huggingface.co/meituan-longcat/LongCat-Flash-Lite)

## 推理执行

YAML 配置：

| YAML | 模式 | 说明 |
|------|------|------|
| `longcat_flash_lite_rank_8_8tp.yaml` | TP ge_graph | BS=1 低延迟 |
| `longcat_flash_lite_rank_8_8tp_4k1k.yaml` | TP | 4K input / 1K output |
| `longcat_flash_lite_rank_8_8ep.yaml` | EP ge_graph + MC2 | BS=2 平衡 |
| `longcat_flash_lite_rank_8_8ep_b8.yaml` | EP | BS=8 高吞吐 |

```bash
cd models/longcat_flash_lite
bash infer.sh                                              # 默认 TP
bash infer.sh offline longcat_flash_lite_rank_8_8ep.yaml   # EP
```

## 优化要点

1. **Paged Attention**：block_size=128，MLA 架构每 token 仅存 `kv_lora_rank + qk_rope_head_dim = 576` 维 latent KV
2. **MLA absorb decode 路径**：`q_b_proj` 投影吸收到 K 方向，避免 decode 显式还原大维度 K
3. **融合算子全量替换**：`rms_norm` / `add_rms_norm` / `moe_gating_top_k` / `init_routing_v2` / `grouped_matmul + swiglu`
4. **GE 图模式 Decode 整图**：含 NgramEmbedding 入图（消除 ~11 ms host dispatch 开销）
5. **A3 npu_mla_prolog_v3 融合**：q_b_proj → split → RoPE 与 KV cache 写入合一
6. **EP MoE 双路径**：Prefill AllToAll，Decode MC2 `dispatch_v2/combine_v2`

> 本样例由 Agent 自动完成，TP/EP 路径分别归档于 `agentic/` 目录。

## 性能基线

A3 8卡（input_len=1024）：

| 配置 | BS | Prefill | Decode/t | 吞吐 |
|------|-----|---------|----------|------|
| TP8 低延迟 | 1 | 50.68 ms | **5.94 ms** | 167 tok/s |
| EP8 高吞吐 | 8 | 129.38 ms | 9.54 ms | 838 tok/s |

## 参考文档

- [LongCat-Flash-Lite 推理原始文档](raw/static/model/cann-recipes-infer/models/longcat_flash_lite/README.md)
- [[NPU 图模式]] — GE graph 模式加速
- [[MLA Prolog]] — npu_mla_prolog_v3 融合
- [[MoE EP并行]] — EP MoE 与 MC2
- [[Paged KV Cache]] — MLA Paged Attention
- [[融合算子]] — 融合算子替换