---
title: "LongCat-Flash-Lite TP优化报告"
ID: wiki_static_model_technique_longcat_flash_lite_tp_optimization_report
tags: [longcat-flash-lite, tp-optimization, mla-prolog-v3, ge-graph]
sources: ["raw/static/model/cann-recipes-infer/models/longcat_flash_lite/agentic/optimization_report_tp.md", "raw/static/model/cann-recipes-infer/models/longcat_flash_lite/agentic/progress_tp.md"]
created: 2026-06-03
updated: 2026-06-03
---

# LongCat-Flash-Lite TP优化报告

LongCat-Flash-Lite（MoE + MLA + N-gram Embedding）在 Atlas A2/A3 8卡 TP=8 部署的端到端优化，Decode 从 273 ms/t → **7.14 ms/t**（**38.2x** 加速）。

## 模型架构

- 14 层 × 2 sub-layer（dual attention + shortcut MoE）
- MLA：q_lora=1536, kv_lora=512, 32 heads
- MoE：256 routed + 128 identity experts, top-12
- N-gram Embedding：12 子表共 ~31B 参数

## 并行切分

全模块 TP=8：MLA / Dense MLP / MoE / Embedding / LM Head 均走 TP，最大化单 token 算力。

## 阶段演进

### 阶段 1：KVCache + FA

MLA 压缩缓存 + PA + FA v1：Prefill NTD_TND（非 absorb），Decode BSND_NBSD（absorb）。`npu_kv_rmsnorm_rope_cache` 融合 RMSNorm + RoPE + cache 写入。KVCache 维度 576 vs 展开后 1280（节省 55%）。

### 阶段 2：融合算子

- RMSNorm / AddRMSNorm / SwiGLU / MoE GMM / Router
- Prefill 2540→105 ms（−95.9%），Decode 267→92 ms（−66.3%）

### 阶段 3：图模式（ge_graph）

- NgramEmbedding 入图：消除 ~200 小 op host dispatch overhead
- Decode 18.5→**7.14 ms**（−61.4%）

### MLA Prolog 融合

`npu_mla_prolog_v3`：一次性完成 Q/KV 投影 + RMSNorm + RoPE + absorb + cache 写入。A3 Decode 5.86→**5.49 ms**（−6%）。

## 累计性能

| 阶段 | Prefill (ms) | Decode (ms/t) | 吞吐 (tok/s) | vs baseline |
|------|-------------|---------------|-------------|-------------|
| 基线 | 2580 | 273 | 3.7 | 1.0x |
| KVCache+FA | 2540 | 267 | 3.7 | 1.02x |
| 融合算子 | 105 | 92 | 10.9 | 2.97x |
| GE graph (Ngram图外) | 107 | 18.5 | 54.1 | 14.8x |
| **Ngram入图** | **106** | **7.14** | **140** | **38.2x** |

A3 同代码：Decode **5.49 ms/t**，吞吐 ~182 tok/s。

## 未覆盖项

- 冷启动编译 ~80s（可 enable_cache_compile）
- MLA prolog BF16 漂移（语义等价，严格逐字场景可关闭）
- Prefill 图化、批处理通信重叠、权重量化未做

## 参考文档

- [[wiki/static/model/models/longcat_flash_optimization.md]]