---
title: "GPT-OSS 部署指南"
ID: wiki_static_model_models_gpt_oss_deployment_guide
tags: [gpt-oss, deployment, fixed-kv, scatter-update]
sources: ["raw/static/model/cann-recipes-infer/models/gpt_oss/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# GPT-OSS 部署指南

GPT-OSS（基于 Transformers 的 Dense LLM）在 Atlas A2 上的 NPU 推理部署。GPT-OSS-120B 支持 8 卡 TP，GPT-OSS-20B 支持单卡部署。

## 稡型信息

| 项目 | 内容 |
|------|------|
| 架构 | Dense LLM (GPT-OSS) |
| 硬件 | Atlas A2 |
| CANN | 9.0.0 |
| PyTorch / torch_npu | 2.8.0 / v26.0.0-pytorch2.8.0 |
| Python | 3.11 |
| 执行模式 | eager（默认） |

## 稡型权重

| 模型 | 权重来源 |
|------|---------|
| GPT-OSS-20B | [openai/gpt-oss-20b](https://huggingface.co/openai/gpt-oss-20b) |
| GPT-OSS-120B | [openai/gpt-oss-120b](https://huggingface.co/openai/gpt-oss-120b) |

> 原始权重为 mxfp4 格式，本推理脚本仅支持 bf16，需参考[官方代码](https://github.com/openai/gpt_oss/blob/main/gpt_oss/torch/weights.py)自行转换。

## 推理执行

### 离线推理

```bash
bash executor/scripts/infer.sh --model gpt_oss --yaml gpt_oss_20b.yaml
```

### 在线 PD 分离推理

```bash
bash executor/scripts/infer.sh --model gpt_oss --mode online --pd_role prefill
```

### 参数说明

| 参数 | 含义 | 取值 |
|------|------|------|
| `--model` | 模型目录名 | `gpt_oss` |
| `--mode` | 推理模式 | `offline` / `online` |
| `--yaml` | 离线模式 YAML 文件名 | `gpt_oss_20b.yaml` |
| `--pd_role` | 在线模式 PD 角色 | `prefill` / `decode` |

## YAML 配置

YAML 中默认 `enable_online_split_weight: True`，权重在线切分无需离线转换。

| 配置项 | 说明 |
|--------|------|
| `model_path` | 模型权重路径 |
| `exe_mode` | 执行模式（默认 eager） |
| `world_size` | 全局 rank 数 |
| `batch_size` | 全局 batch size |

## 约束

- 仅支持 prompt batch_size=1
- 默认 eager 单算子模式
- 20b 单卡推理，120b 仅支持 TP=8

## 参考文档

- [[wiki/static/model/models/gpt_oss_optimization.md]]
- [YAML 参数描述](../../docs/common/inference_config_guide.md)