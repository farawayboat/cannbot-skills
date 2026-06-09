---
title: "Hunyuan-Video 部署指南"
ID: wiki_static_model_models_hunyuan_video_deployment_guide
tags: [hunyuan-video, deployment, dit-cache, teacache, ulysses]
sources: ["raw/static/model/cann-recipes-infer/models/hunyuan-video/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# Hunyuan-Video 部署指南

HunyuanVideo（腾讯多模态视频生成模型）文生视频功能在 Atlas A2/A3 上的 NPU 推理部署。支持单卡/多卡推理、序列并行、DiT-Cache 加速、量化及稀疏 Attention。

## NPU 优化要点

- 融合算子：`npu_fused_infer_attention_score`、`npu_rms_norm`、`npu_rotary_mul`
- 序列并行：Ulysses + Ring Attention + 通算掩盖
- DiT-Cache：FBCache / TeaCache / TaylorSeer
- VAE 并行、UAA（Ulysses Anything Attention）
- 950PR 量化：FP8 FA 激活量化、MXFP8 A8W8 全量化
- 稀疏 Attention：TopK / SVG

## 环境准备

| 项目 | 要求 |
|------|------|
| CANN | 8.5.0 |
| PyTorch / torch_npu | 2.7.1 / 2.7.1.post2 |
| Python | 3.11 |

安装流程：下载 CANN → 安装 torch / torch_npu → 克隆 HunyuanVideo 开源仓 → 非覆盖模式复制到本项目 → `pip install -r requirements.txt`。

## 权重准备

| 权重 | 来源 |
|------|------|
| DiT | `tencent/HunyuanVideo` (HuggingFace) |
| text_encoder | `xtuner/llava-llama-3-8b-v1_1-transformers` |
| text_encoder_2 | `openai/clip-vit-large-patch14` |

自定义路径：YAML 中 `model_args.model-base` 默认 `"ckpts"`，DiT 权重按 `hunyuan-video-t2v-720p/transformers/mp_rank_00_model_states.pt` 自动定位；FP8 用例见 `single_fp8.yaml`。

## 推理配置

| YAML | 卡数 | 场景 |
|------|------|------|
| `single.yaml` | 1 | 单卡基线；dit_cache 可选 NoCache / FBCache / TeaCache / TaylorSeer |
| `single_fp8.yaml` | 1 | 单卡 + FP8 量化 (950PR) |
| `single_sparse.yaml` | 1 | 单卡 + 块稀疏 Attention |
| `sp8.yaml` | 8 | 8 卡 Ulysses + VAE 并行 |
| `sp8_sparse.yaml` | 8 | 8 卡 Ulysses + 稀疏 Attention |

YAML `model_args` 透传规则：字符串/数字→`--key value`，布尔 true→`--key` flag，布尔 false→忽略，列表→`--key v1 v2`。

## DiT-Cache 配置

YAML `dit_cache` 段控制缓存策略：

```yaml
dit_cache:
  method: "TeaCache"
  params:
    rel_l1_thresh: 0.15
    coefficients: [733.226126, ...]
    warmup: 2
```

- FBCache：`rel_l1_thresh=0.1` 约 2.0 倍加速
- TeaCache：`rel_l1_thresh=0.15` 约 2.1 倍加速
- TaylorSeer：`n_derivatives / skip_interval_steps / warmup / cutoff_steps / offload`

> 开启 Dit-Cache 后内存略增；若 NPU 内存不足 100MB，移除 `PYTORCH_NPU_ALLOC_CONF` 或启用 `use-cpu-offload: true`。

## 多卡并行约束

1. `world_size == ulysses-degree * ring-degree`
2. `H % 16 % <SP number> == 0 or W % 16 % <SP number> == 0`
3. `<head num=24> % <SP number> == 0`

UAA：置 `ulysses-anything: true` 解除 H/W 整除和 head 数约束，仅支持纯 Ulysses。

## 稀疏 Attention

YAML `sparse:` 段启用，`method` 可选 `no_sparse / TopK / SVG`。与 Dit-Cache 互斥。基于 blitz_sparse_attention 算子，需预编译算子库。TopK 需离线 profiling 生成 sparsity 文件。

## 量化

FP8 FA：`fa-perblock-fp8: true`；MXFP8 A8W8：`mm-mxfp8: true`。仅支持 950PR，支持多卡推理。

## 环境变量

`mm_function.sh` 自动设置：`PYTORCH_NPU_ALLOC_CONF`、`TASK_QUEUE_ENABLE=2`、`CPU_AFFINITY_CONF=1`、`TOKENIZERS_PARALLELISM=false`、HCCL 通信配置。指定设备：`export ASCEND_RT_VISIBLE_DEVICES=0,1,...`。

## 参考文档

- [[wiki/static/model/models/hunyuan_video_optimization.md]]
- [HunyuanVideo 开源仓库](https://github.com/Tencent-Hunyuan/HunyuanVideo)
- [CANN 安装文档](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/850/softwareinst/instg/instg_quick.html)