---
title: "Wan2.2-I2V 部署指南"
ID: wiki_static_model_models_wan22_i2v_deployment_guide
tags: [wan22, deployment, fbcache, t5]
sources: ["raw/static/model/cann-recipes-infer/models/wan2.2-i2v/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# Wan2.2-I2V 部署指南

Wan2.2-I2V（多模态图生视频模型）在 Atlas A2/A3 上的 NPU 推理部署。支持单卡/多卡、CFG 并行、Ring Attention 序列并行、DiT-Cache 加速。

## NPU 优化要点

- 融合算子：`npu_fused_infer_attention_score`、`npu_rotary_mul`、`npu_rms_norm`、`npu_layer_norm_eval`
- 多卡 VAE 并行、CFG 并行
- Ring Attention 序列并行 + 通算掩盖

## 环境准备

| 项目 | 要求 |
|------|------|
| CANN | 8.5.0 |
| PyTorch / torch_npu | 2.7.1 / 2.7.1.post2 |
| Python | 3.10（conda 环境） |

## 权重准备

下载 Wan2.2-I2V-A14B-BF16 到 `ckpts/`，包含 `high_noise_model/`、`low_noise_model/`、T5 编码器权重 `models_t5_umt5-xxl-enc-bf16.pth`。

## 推理配置

| YAML | 卡数 | 场景 |
|------|------|------|
| `14b_single.yaml` | 1 | 单卡基线；dit_cache 可选 NoCache / FBCache / TeaCache |
| `14b_cfg2_ulysses4.yaml` | 8 | CFG×2 + Ulysses×4 + VAE 并行 |

> 多卡与 Dit-Cache 互斥，多卡配置 dit_cache 固定 NoCache。

并行约束：`nproc_per_node == cfg_size * ulysses_size * ring_size`。

Dit-Cache 参数：FBCache `rel_l1_thresh`；TeaCache `rel_l1_thresh / coefficients / warmup`。

## model_args 字段

| 字段 | 含义 |
|------|------|
| `task` | 任务类型 `i2v-A14B` |
| `ckpt_dir` | 权重路径 |
| `size` | 视频分辨率 |
| `frame_num` | 帧数 |
| `dit_fsdp` / `t5_fsdp` | DiT / T5 FSDP 降低显存 |
| `cfg_size / ulysses_size / ring_size` | 并行度 |

## 性能数据

| 规格 | 8卡 (s) |
|------|---------|
| 832×480×61 | 102.54 |
| 1280×720×81 | 418.01 |

## 环境变量

`mm_function.sh` 自动设置：`PYTORCH_NPU_ALLOC_CONF`、`TASK_QUEUE_ENABLE=2`、`CPU_AFFINITY_CONF=1`、`TOKENIZERS_PARALLELISM=false`、HCCL 配置。

## 参考文档

- [[wiki/static/model/models/wan22_i2v_optimization.md]]
- [Wan2.2 开源仓库](https://github.com/Wan-Video/Wan2.2)