---
id: wiki_static_model_models_qwen3_moe_deployment_guide
title: Qwen3-MoE 部署指南
created: 2026-06-03
updated: 2026-06-03
tags: [qwen3-moe, deployment, w8a8, ep]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/qwen3_moe/README.md"
---

# Qwen3-MoE 部署指南

基于 CANN 平台在 Atlas A3 集群部署 Qwen3-MoE 模型（Qwen3-235B-A22B），支持离线推理和在线 PD 分离推理，采用 EP/TP 并行策略。

## 环境准备

### 软件依赖

| 软件 | 版本 |
|------|------|
| CANN | 9.0.0 |
| torch_npu | v26.0.0 |
| PyTorch | 2.8.0 |
| Python | 3.11 |

### 安装步骤

1. 安装 CANN toolkit + A3-ops 二进制算子包
2. 安装 torch_npu v26.0.0
3. 克隆源码并安装依赖：
   ```bash
   git clone https://gitcode.com/cann/cann-recipes-infer.git
   pip3 install -r ./models/qwen3_moe/requirements.txt
   ```
4. 修改 `executor/scripts/set_env.sh` 中的 `IPs` 和 `cann_path`

## 权重准备

下载 Qwen3-235B-A22B 原始权重至本地路径，例如 `/data/models/qwen3_origin_weight/`。

权重下载地址：[Qwen/Qwen3-235B-A22B](https://huggingface.co/Qwen/Qwen3-235B-A22B/tree/main)

## 统一推理脚本 infer.sh

统一入口 `executor/scripts/infer.sh`，支持两种模式：

| 参数 | 含义 | 取值示例 |
|------|------|----------|
| `--model` | 模型目录名 | `qwen3_moe` |
| `--mode` | 推理模式 | `offline` / `online` |
| `--yaml` | 离线模式 YAML 文件名 | `qwen3_235b_16tp.yaml` |
| `--pd_role` | 在线模式 PD 角色 | `prefill` / `decode` |
| `--p_yaml_name` | Prefill YAML（可选） | `qwen3_moe_pd/prefill.yaml` |
| `--d_yaml_name` | Decode YAML（可选） | `qwen3_moe_pd/decode.yaml` |

### 离线推理

```bash
bash executor/scripts/infer.sh --model qwen3_moe \
  --yaml qwen3_235b_16tp.yaml
```

### 在线 PD 分离推理

```bash
bash executor/scripts/infer.sh --model qwen3_moe \
  --mode online --pd_role prefill
```

## YAML 配置

修改 YAML 中 `model_path` 指向权重路径。`models/qwen3_moe/config` 目录下已提供较优性能的 YAML 样例，以 `qwen3_235b_16tp.yaml` 为例。

## 数据集配置

- **LongBench（默认）**：YAML 中 `dataset: "LongBench"`，联网自动下载，离线需手工下载至 `dataset/LongBench`
- **内置 prompt**：YAML 中设 `dataset: "default"`，使用 `dataset/default_prompt.json`

> 多机环境需在每个节点上执行推理脚本，日志保存在 `models/qwen3_moe/res/`。

## 参考文档

- [[wiki/static/model/models/qwen3_moe_optimization.md]] — Qwen3-MoE 低时延推理优化实践
- [YAML 参数描述](../../docs/common/inference_config_guide.md)
- [CANN 集合通信文档](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/900/maintenref/envvar/envref_07_0001.html)