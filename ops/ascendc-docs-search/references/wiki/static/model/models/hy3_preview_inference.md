---
id: wiki_static_model_models_hy3_preview_inference
title: Hy3-preview推理
created: 2026-06-03
updated: 2026-06-03
tags: [hy3-preview, moe, sigmoid-gating, gqa, ge-graph, superkernel, 10x-acceleration]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/hy3_preview/README.md"
---

# Hy3-preview推理

Hy3-preview 是腾讯混元团队的 MoE 语言模型，总参数 295B，激活 ~21B/token。在 Atlas A3 8卡上实现 ge_graph 图模式高性能推理，Decode 达 28.44 ms/t（对比 eager 293 ms/t，**10.3x 加速**）。

## 模型关键特性

| 特性 | 说明 |
|------|------|
| MoE 架构 | 80层（1 Dense FFN + 79 MoE），192专家，top-8 sigmoid routing |
| GQA | 64 Q heads / 8 KV heads，QK Norm before RoPE |
| Shared Expert | 每层 MoE 共享专家 |
| 词表 | 120K |
| 上下文 | 256K |

## 环境依赖

| 依赖 | 版本 |
|------|------|
| CANN | 9.0.0 |
| torch_npu | v2.8.0.post6 |
| PyTorch | 2.8.0 |
| 硬件 | Atlas A3 |

## 权重准备

使用 BF16 原始权重，YAML 已配置 `enable_online_split_weight: True`，推理启动时自动完成多卡切分。

下载链接：[modelscope](https://www.modelscope.ai/models/Tencent-Hunyuan/Hy3-preview) / [huggingface](https://huggingface.co/tencent/Hy3-preview)

## 推理执行

YAML 配置选择：

| YAML | 模式 | 说明 |
|------|------|------|
| `hy3_preview_rank16_4tp_16ep_gegraph_bf16.yaml` | ge_graph | **推荐**，SuperKernel + compile cache |
| `config/ci/..._eager.yaml` | eager | 调试对比 |
| `config/ci/..._gegraph.yaml` | ge_graph | CI 配置 |
| `config/ci/..._gegraph_longbench.yaml` | ge_graph | LongBench 长序列 |

```bash
cd models/hy3_preview
bash infer.sh
```

## Benchmark

Atlas A3 8卡，BF16，ge_graph + SuperKernel + compile cache：

| 指标 | 数值 | 条件 |
|------|------|------|
| Prefill | 1,452 ms | 1024 tokens, BS=16 |
| Decode | **28.44 ms/t** | 27.4-29.4 ms/t |
| Warmup 首次 | ~91 s | 含图编译 |
| Warmup cached | ~8 s | compile cache 命中 |
| 加速比 | **10.3x** | vs eager 293 ms/t |

## 参考文档

- [Hy3-preview 推理原始文档](raw/static/model/cann-recipes-infer/models/hy3_preview/README.md)
- [[NPU 图模式]] — ge_graph + SuperKernel + compile cache
- [[MoE EP并行]] — 专家并行策略
- [[融合算子]] — 融合算子替换
- [[YAML 参数配置]] — 模型 YAML 配置说明