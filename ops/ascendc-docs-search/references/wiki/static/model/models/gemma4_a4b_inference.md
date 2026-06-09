---
id: wiki_static_model_models_gemma4_a4b_inference
title: Gemma-4-26B-A4B推理
created: 2026-06-03
updated: 2026-06-03
tags: [gemma4, multimodal-moe, kv-cache, ge-graph, npugraph-ex, ep]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/gemma4_26b_a4b/README.md"
---

# Gemma-4-26B-A4B推理

Gemma-4-26B-A4B 是 Google 2026 年开源的多模态 MoE 大语言模型，包含视觉塔与语言 MoE 解码器。本样例仅适配 Language MoE Decoder 路径（视觉塔暂不适配），完成 NPU 优化适配。

## 模型结构

| 参数 | 值 |
|------|-----|
| 总参数量 | 26.5B |
| 激活参数量 | ~3.8B/token |
| 专家数 | 128 experts, top-8 |
| 权重大小 | ~51.6 GB (BF16) |
| Attention | 双模式：25层 sliding GQA + 5层 full GQA (k_eq_v) |
| FFN | Dense MLP 与 MoE 并联 |

## 环境依赖

| 依赖 | 版本 |
|------|------|
| CANN | 8.5.0 |
| torch_npu | v7.3.0 |
| PyTorch | 2.8.0 |
| 硬件 | Atlas A2/A3 |

## 权重准备

下载 [google/gemma-4-26B-A4B](https://huggingface.co/google/gemma-4-26B-A4B)，并将仓内 `chat_template.jinja` 拷贝到权重目录（transformers 5.0+ 自动加载侧车模板）。

> 权重 51.6 GB，推荐 8 卡部署。

## 推理执行

提供三种图模式 YAML 配置：

| YAML | 模式 |
|------|------|
| `gemma4_rank_8_8ep_gegraph_decode.yaml` | ge_graph + EP=8（默认推荐） |
| `gemma4_rank_8_8ep_decode.yaml` | eager + EP=8 |
| `gemma4_rank_8_8ep_npugraph_decode.yaml` | npugraph_ex + EP=8 |

```bash
cd models/gemma4_26b_a4b
bash infer.sh                                                  # 默认 ge_graph
bash infer.sh offline gemma4_rank_8_8ep_decode.yaml            # eager
bash infer.sh offline gemma4_rank_8_8ep_npugraph_decode.yaml   # npugraph_ex
```

## 优化要点

1. **EP=8**：128 experts / 8 = 16 expert/rank + embed/lmhead_tp=8 + attn_tp=1
2. **KVCache 异构连续缓存**：sliding 层与 full 层 head_dim 不同，FA v1 + sliding sparse_mode=4
3. **融合算子全量替换**：`add_rms_norm`（60处/step）、`rotary_mul`（sliding RoPE + full partial RoPE）、`moe_gating_top_k_softmax`
4. **GE + npugraph_ex 双路径**：YAML 切换
5. **MoE EP decode 双方案**：`local_experts` 与 MC2 `dispatch_v2/combine_v2`，按 `experts_per_rank ≤ 24` 自动切换

> 本样例由 Agent 自动完成迁移与优化，完整报告见 `agentic/optimization_report.md`。

## 性能基线

| 平台 | 模式 | Prefill | Decode/t |
|------|------|---------|----------|
| A2 | eager 基线 | 312 ms | 98.5 ms |
| A2 | ge_graph + EP8 | 189 ms | 15 ms |
| A3 | ge_graph + EP8 | 76 ms | **10.2 ms** |
| A3 | npugraph_ex + EP8 | 102 ms | 11.6 ms |

## 参考文档

- [Gemma-4-26B-A4B 推理原始文档](raw/static/model/cann-recipes-infer/models/gemma4_26b_a4b/README.md)
- [[NPU 图模式]] — GE graph 与 npugraph_ex
- [[MoE EP并行]] — 专家并行与 MC2
- [[Paged KV Cache]] — KVCache 异构连续缓存
- [[融合算子]] — add_rms_norm / rotary_mul 等