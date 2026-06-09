---
title: "SANA-Video 部署指南"
ID: wiki_static_model_models_sana_video_deployment_guide
tags: [sana-video, deployment, fia]
sources: ["raw/static/model/cann-recipes-infer/models/sana-video/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# SANA-Video 部署指南

SANA-Video（NVlabs 多模态视频生成模型）文生视频功能在 Atlas A2/A3 上的 NPU 推理部署。支持单卡/DP 多卡推理。

## NPU 优化要点

- 1×1 conv2d→matmul 讍换计算提升性能
- 时序 conv2d hw 轸调换提升性能
- 融合算子：`npu_rotary_mul`、`npu_rms_norm`、`npu_fusion_attention`

## 稡型权重

| 权重类型 | YAML 字段 | 默认路径 | 说明 |
|----------|-----------|----------|------|
| DiT / transformer | `model_args.model_path` | `./SANA-Video_2B_480p/checkpoints/SANA_Video_2B_480p.pth` | SANA-Video 主模型 |
| VAE | `model_args.vae.vae_pretrained` | `./SANA-Video_2B_480p/vae/Wan2.1_VAE.pth` | WanVAE 权重 |
| 文本编码器 | `model_args.text_encoder.text_encoder_name` | `./gemma-2-2b-it` | Gemma HuggingFace 目录 |

权重可从 HuggingFace 下载后放置到上述目录。

## 环境准备

| 项目 | 要求 |
|------|------|
| CANN | 8.5.0 |
| PyTorch / torch_npu | 2.6.0 / 2.6.0 |
| Python | 3.10 |

安装流程：conda 创建环境 → 克隆 Sana 开源仓 (checkout 08c656c3) → 非覆盖复制到本项目 → `pip install -e .` → 编译安装 mmcv (1.x 分支)。

> 依赖中 mmengine 引入 opencv-python，本样例需 opencv-python-headless==4.8.0.76。

## 推理配置

| YAML | 卡数 | 启动器 | 场景 |
|------|------|--------|------|
| `2b_480p_single.yaml` | 1 | accelerate | SANA-Video 2B 480p 单卡文生视频 |
| `2b_480p_single_a8w8.yaml` | 1 | accelerate | MXFP A8W8 单卡文生视频 |
| `2b_480p_single_a4w4.yaml` | 1 | accelerate | MXFP A4W4 单卡文生视频 |
| `2b_480p_single_platform.yaml` | 1 | python | 一站式平台专用模板 |

YAML 关键字段： `launcher`、`env_vars`（DISABLE_XFORMERS/HF_HUB_OFFLINE）、`model_args`（config/model_path/vae/text_encoder/quant_type 等）。

## 模型参数对应

| YAML 字段 | 含义 |
|-----------|------|
| `config` | 推理配置文件（上游 Sana YAML） |
| `model_path` | DiT / transformer 权重路径 |
| `vae.vae_pretrained` | VAE 权重路径 |
| `text_encoder.text_encoder_name` | 文本编码器目录 |
| `txt_file` | 提示词文件 |
| `cfg_scale` | 提示词对齐强度 |
| `motion_score` | 运动强度分数 |
| `flow_shift` | 流偏移参数 |
| `quant_type` | 量化配置：bf16 / a8w8 / a4w4 |

## 量化

A3 上量化性能： bf16 单步 1.67s → 8bit 1.46s → 4bit 1.43s (480p81f)。

## 一站式平台

修改 `infer_platform.sh` 中 `WEIGHTS_DIR` 和 `CANN_SET_ENV` 路径后执行 `bash infer_platform.sh`，脚本自动完成环境设置→依赖安装→权重下载→推理启动。

## 性能数据

A2/A3 bf16 480p81f: 单步 2.75s，总 132s。

A5 bf16: 单步 1.67s，总 83.5s+90.44s。

## 参考文档

- [[wiki/static/model/models/sana_video_optimization.md]]