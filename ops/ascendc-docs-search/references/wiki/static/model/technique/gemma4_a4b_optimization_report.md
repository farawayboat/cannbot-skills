---
title: "Gemma-4-26B-A4B 优化报告"
ID: wiki_static_model_technique_gemma4_a4b_optimization_report
tags: [gemma4, optimization-report, multimodal-moe, ge-graph, npugraph-ex]
sources: ["raw/static/model/cann-recipes-infer/models/gemma4_26b_a4b/agentic/optimization_report.md", "raw/static/model/cann-recipes-infer/models/gemma4_26b_a4b/agentic/progress.md"]
created: 2026-06-03
updated: 2026-06-03
---

# Gemma-4-26B-A4B 优化报告

Gemma-4-26B-A4B（Google 多模态 MoE，仅适配 Language Decoder）在 Atlas A2/A3 8卡 EP=8 部署的端到端优化，Decode 从 98.5 ms/t → **10.2 ms/t**（**9.66x** 加速，A3）。

## 模型架构特点

- 30 层：25 sliding attention + 5 full attention（双模式 GQA）
- sliding：N_kv=8, head_dim=256, window=1024
- full：N_kv=2, head_dim=512, k_eq_v=True（无独立 v_proj）
- Dense MLP + MoE 并行（每层均有），128 experts top-8, GEGLU 激活
- QK RMSNorm → FA scale=1.0
- 大词表 262K，tie_word_embeddings=True

## 并行切分

attn_tp=1 (DP=8), dense_tp=1, EP=8, embed/lmhead_tp=8。最大化吞吐。

## KVCache + Attention

- 异构连续缓存（sliding kv_dim=2048, full kv_dim=1024）
- FA v1 BSH, scale=1.0（QK norm 已归一化）
- sliding Prefill：sparse_mode=4, pre_tokens=1024

## 算子融合

| 算子 | 频率 |
|------|------|
| `npu_add_rms_norm` | 60 次/step |
| `npu_rotary_mul` | 50 次（sliding 全维 RoPE） |
| `npu_moe_gating_top_k_softmax` | 30 次/step |

Decode 97→92 ms（−5.4%）。

不适配项：`npu_gelu_mul`（dim 4224>1024）、`npu_ffn geglu`（不支持 BF16）、`npu_geglu`（未注册图模式 dispatch）。

## 图模式

### ge_graph

fullgraph Decode，Prefill 保持 eager。MoE EP decode 双路径：

- **mc2**：dispatch_v2 + combine_v2
- **local_experts**：每 rank 计算全部 16 local expert + AllReduce

A3 Decode **10.2 ms/t**（−81.5% vs eager）。

### npugraph_ex（备选）

编译快（358s vs 605s），稳态吞吐 ge_graph 更优。

## 累计性能

| 阶段 | Prefill (ms) | Decode (ms/t) | vs baseline |
|------|-------------|---------------|-------------|
| 基线 eager | 312.5 | 98.5 | 1.0x |
| + 并行切分 | 313 | 97 | 1.02x |
| + KVCache+FA | 310 | 97 | 1.02x |
| + 融合算子 | 307 | 92 | 1.07x |
| + ge_graph (A2) | 303 | 18.2 | 5.42x |
| **A3** | **76.4** | **10.2** | **9.66x** |

## 算子需求与未覆盖

- `npu_gelu_mul` dim≤1024 约束、`npu_ffn` geglu 仅 FP16、`npu_geglu` 无图模式 dispatch
- Prefill 图化、Decode GEGLU 精度对齐、Vision Tower、量化、Sliding 环形缓存未做

## 参考文档

- [[wiki/static/model/framework/inference_config.md]]