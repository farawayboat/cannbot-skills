---
id: wiki_static_model_models_qwen_dense_deployment_guide
title: Qwen Dense 部署指南
created: 2026-06-03
updated: 2026-06-03
tags: [qwen, deployment, tp]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/qwen/README.md"
---

# Qwen Dense 部署指南

统一的 Qwen2/Qwen3 Dense（非 MoE）模型推理适配，支持 Qwen3-8B 和 Qwen2.5-7B-Instruct，通过 HuggingFace config.json 自动识别模型变体。

## 支持模型

| 模型 | model_name | 特性 |
|------|-----------|------|
| Qwen3-8B | `qwen3_8b` | QK-Norm, attention_bias=False |
| Qwen2.5-7B-Instruct | `qwen25_7b_instruct` | 无 QK-Norm, attention_bias=True |

## 已验证特性

| 特性 | 状态 |
|------|------|
| ge_graph 图模式 | ✅ 已验证 |
| npugraph_ex（含 static_kernel） | ✅ 已验证 |
| Packed Sequence (TND) | ✅ 已支持 |
| Page Attention | ✅ 已支持 |

## 环境准备

### 软件版本

| 软件 | 版本 |
|------|------|
| CANN | 8.5.0 |
| torch_npu | 2.8.0 |
| transformers | 4.55.0 |

### 支持硬件

- Atlas A2 系列产品
- Atlas A3 系列产品

### 安装步骤

1. 安装 CANN toolkit + 对应 kernels 包（A3 用 A3-ops，A2 用 910b-ops）
2. 安装 torch_npu 2.8.0（需源码编译）
3. 克隆源码并安装依赖：
   ```bash
   git clone https://gitcode.com/cann/cann-recipes-infer.git
   pip3 install -r ./models/qwen/requirements.txt
   ```
4. 修改 `executor/scripts/set_env.sh` 中的 `cann_path`

## 权重准备

从 HuggingFace 获取原始权重：

- [Qwen/Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B)
- [Qwen/Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct)

## 配置与执行

### YAML 配置

`models/qwen/config` 目录下提供以下 YAML 样例：

| 模型 | 单卡 | 2卡 TP |
|------|------|--------|
| Qwen3-8B | `qwen3_8b_1tp.yaml` | `qwen3_8b_2tp.yaml` |
| Qwen2.5-7B-Instruct | `qwen25_7b_instruct_1tp.yaml` | `qwen25_7b_instruct_2tp.yaml` |

修改 YAML 中 `model_path` 指向权重路径，并修改 `models/qwen/infer.sh` 中 `YAML_FILE_NAME`。

### 执行推理

```bash
cd models/qwen
bash infer.sh
```

## 关键特性说明

- **在线权重切分**：无需离线预处理权重，支持 TP 并行自动切分
- **Packed Sequence (TND)**：Prefill/Decode 阶段均使用打包序列提升计算效率
- **Page Attention**：块式 KV Cache 管理，降低内存碎片

## 参考文档

- [[wiki/static/model/models/qwen_dense_optimization.md]] — Qwen Dense 优化实践
- [InferenceConfig 使用指南](../../docs/common/inference_config_guide.md)
- [CANN 安装文档](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/850/softwareinst/instg/instg_0001.html)