---
id: wiki_static_model_models_v4_deployment_guide
title: DeepSeek-V4 部署指南
created: 2026-06-03
updated: 2026-06-03
tags: [deepseek-v4, deployment, 128-card, multi-stream, eplb, pypto]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/deepseek-v4/README.md"
---

# DeepSeek-V4 部署指南

基于 CANN 平台在 Atlas A3 Pod / 950PR/DT 平台部署 DeepSeek-V4 模型（Flash / Pro），支持原生 Hybrid FP8-MXFP4 权重直接推理，也可转换为 W8A8-INT8 或 Hybrid MXFP8-MXFP4 权重。

## 环境准备

### 硬件与软件

| 项目 | 要求 |
|------|------|
| 产品型号 | Atlas A3 Pod 系列 / 950PR/DT |
| 操作系统 | Linux ARM |
| Docker 镜像 | `cann9.0_pt2.8.0_ds_aarch_image:v1.0` |
| 驱动版本 | Ascend HDK 25.5.1 |

> 通过 `npu-smi info` 确认驱动版本为 25.5.1。

## 一站式平台指南

一站式平台已预置运行环境，有以下差异需注意：

- 仅支持部署 **DeepSeek-V4 Flash**
- 无需获取 Docker 镰像或拉起容器
- CANN 路径为 `/home/developer/Ascend/cann`
- 使用 `ci_a3/deepseek_v4_platform.yaml` 配置文件
- YAML 中 `enable_limit_core` 需设为 `False`（一站式平台不支持多流控核）

## 快速部署

### 下载权重

- [DeepSeek-V4-Flash Hybrid FP8-MXFP4 权重](https://huggingface.co/deepseek-ai/DeepSeek-V4-Flash)
- [DeepSeek-V4-Pro Hybrid FP8-MXFP4 权重](https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro)

### 权重 config.json 转换

使用原生 Hybrid FP8-MXFP4 权重推理时需执行此步骤（其他场景跳过）：

```bash
python utils/convert_config.py --input_fp8_hf_path /data/models/deepseek_v4
```

> 仅覆盖 config.json，不影响权重文件，建议备份原始 config.json。

### 权重转换（可选）

原生 Hybrid FP8-MXFP4 可直接推理，如需 INT8 或 Hybrid MXFP8-MXFP4 权重：

```bash
# W8A8-INT8（适用于 Atlas A3 Pod）
python utils/convert_model.py --input_fp8_hf_path /data/models/deepseek_v4 \
  --output_hf_path /data/models/deepseek_v4_int8_w8a8 --quant_type w8a8-int

# Hybrid MXFP8-MXFP4（适用于 950PR/DT）
python utils/convert_model.py --input_fp8_hf_path /data/models/deepseek_v4 \
  --output_hf_path /data/models/deepseek_v4_hybrid_mxfp8_mxfp4 --quant_type w4a8-mx
```

## YAML 配置与执行

### 修改配置

1. 修改 `set_env.sh` 中的 `IPs` 和 `cann_path`
2. 修改 YAML 中 `model_path` 指向实际权重路径（A3 用 `config/ci_a3/`，950 用 `config/ci_950/`）
3. 修改 `infer.sh` 中 `YAML_FILE_NAME`：

| 平台 | YAML_FILE_NAME |
|------|---------------|
| A3 Pod | `ci_a3/deepseek_v4.yaml` |
| 950PR/DT | `ci_950/deepseek_v4.yaml` |
| 一站式平台 A3 | `ci_a3/deepseek_v4_platform.yaml` |

### npugraph_ex 执行模式

默认采用 npugraph_ex 执行方式，基于 CANN AclGraph 底层能力，深度融合 NPU 架构亲和调度和图优化技术，可快速接入 PyTorch 生态并无缝集成 SGLang/vLLM 等框架。

### 最小部署单元

| 平台 | 模型型号 | 最小部署单元（chips） |
|------|---------|---------------------|
| 950PR/DT | DeepSeek-V4 Flash | 4 |
| 950PR/DT | Deepseek-V4 Pro | 16 |
| Atlas A3 | DeepSeek-V4 Flash | 4 |
| Atlas A3 | Deepseek-V4 Pro | 适配支持中 |

> A3 环境 INT8 W8A8 支持 4-64 卡，在 config YAML 中修改 `world_size (chips * 2)` 调整卡数。

### 拉起推理

```bash
bash infer.sh
```

## 参考文档

- [[wiki/static/model/models/v4_inference.md]] — DeepSeek-V4 推理优化实践
- [YAML 参数描述](./config/README.md)