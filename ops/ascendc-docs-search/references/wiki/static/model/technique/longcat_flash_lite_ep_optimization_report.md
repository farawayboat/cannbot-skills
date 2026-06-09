---
title: "LongCat-Flash-Lite EP优化报告"
ID: wiki_static_model_technique_longcat_flash_lite_ep_optimization_report
tags: [longcat-flash-lite, ep-optimization, mc2, moe]
sources: ["raw/static/model/cann-recipes-infer/models/longcat_flash_lite/agentic/optimization_report_ep.md", "raw/static/model/cann-recipes-infer/models/longcat_flash_lite/agentic/progress_ep.md"]
created: 2026-06-03
updated: 2026-06-03
---

# LongCat-Flash-Lite EP优化报告

LongCat-Flash-Lite（~80B，MoE + MLA + N-gram）在 Atlas A2/A3 8卡 EP=8 部署的端到端优化，Decode 从 273 ms/t → **8.10 ms/t**（**33.7x** 加速）。

## 并行切分

| 模块 | 切分 | 通信 |
|------|------|------|
| MLA | attn_tp=4, attn_dp=2 | RS+AG / AllReduce |
| Dense MLP | DP=1 | 无 |
| MoE | EP=8 | dispatch_v2 / combine_v2 (decode) |
| 主 Embedding | DP=1 | 无 |
| Ngram 子表 | TP=8 | AllReduce |
| LM Head | TP=8 | AllGather |

dense MLP 走 DP 省去 AllReduce，虽每卡多 1.4 GB 权重但通信收益显著。ngram 子表独立 TP 与主 embed 解耦。

## 阶段演进

### KVCache + FA

MLA 压缩缓存 + PA + `npu_fused_infer_attention_score` + `npu_kv_rmsnorm_rope_cache`。Prefill NTD_TND 非 absorb，Decode BSND_NBSD absorb。KVCache 576 维 vs 1280 维（−55%）。

### 算子融合

RMSNorm / AddRMSNorm / SwiGLU / MoE Router / MoE GMM。Dense MLP gate_up 合并 + npu_swiglu。

### Prefill TP+SP

Prefill 输出端 AllReduce 拆为 RS + 下一层 AG，层间 hidden 缩至 `[T/tp, H]`。b=8 时 Prefill −27%（199→145 ms）。

### MC2 dispatch_v2

Decode 路径走 `npu_moe_distribute_dispatch_v2 / combine_v2`，替代 eager double routing。Decode 68→43 ms（−37%）。

### 图模式

ge_graph fullgraph Decode + NgramEmbedding 入图。Decode 43→**9.10 ms**（−79%）。Prefill 走 `_dispatch_double_routing` eager。

### MLA Prolog

`npu_mla_prolog_v3` 融合 Q/KV 全链路。Decode **8.10 ms/t**（−3.1%）。

## 累计性能

| 阶段 | Decode (ms/t) | vs baseline |
|------|---------------|-------------|
| 基线 (TP8 eager) | 273 | 1.0x |
| EP=8 + dense DP | 84.1 | 3.25x |
| KVCache+FA | 75.5 | 3.62x |
| 融合算子 | 68.5 | 3.99x |
| MC2 dispatch_v2 | 43.2 | 6.32x |
| GE graph | 9.10 | 30.0x |
| **MLA prolog** | **8.10** | **33.7x** |

吞吐扩展：b=2 → 247 tok/s；b=8 → 838 tok/s（3.39x）。

## 未覆盖项

- Prefill 图化（dispatch_v2 BS 上限 ~512）
- MLA prolog BF16 漂移
- 多流 / dispatch overlap
- 权重量化

## 参考文档

- [[wiki/static/model/models/longcat_flash_optimization.md]]