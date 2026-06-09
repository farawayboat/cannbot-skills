---
id: wiki_static_model_models_kimi_k2_deployment_guide
title: Kimi-K2-Thinking 部署指南
created: 2026-06-03
updated: 2026-06-03
tags: [kimi-k2, deployment, w4a16, large-ep, thinking]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/kimi-k2-thinking/README.md"
---

# Kimi-K2-Thinking 部署指南

基于 CANN 平台在 Atlas A3 集群部署 Kimi-K2-Thinking 模型，Prefill/Decode 支持 8-192 卡，采用大 EP 并行策略。

## 环境准备

### 硬件与软件

| 项目 | 要求 |
|------|------|
| 产品型号 | Atlas A3 系列 |
| 操作系统 | Linux ARM |
| Docker 镜像 | `cann8.5_pt2.6.0_kimi_k2_aarch_image:v0.1` |
| 驱动版本 | Ascend HDK 25.2.0 |

> 通过 `npu-smi info` 确认驱动版本为 25.2.0。

### 快速部署

1. **下载源码**：
   ```bash
   git clone git@gitcode.com:cann/cann-recipes-infer.git
   ```
2. **下载数据集**：下载 InfiniteBench longbook_qa_eng 至 `dataset/InfiniteBench`
3. **下载权重**：[Kimi-K2-Thinking 原始权重](https://huggingface.co/moonshotai/Kimi-K2-Thinking)，放置于如 `/data/models/Kimi-K2-Thinking`
4. **导入 Docker 镜像**：
   ```bash
   docker load -i cann8.5_pt2.6.0_kimi_k2_aarch_image_v0.1.tar
   ```

### Docker 容器

在各节点拉起容器，挂载权重和源码路径：

```bash
docker run -u root -itd --name cann_recipes_infer \
  --ulimit nproc=65535:65535 --ipc=host \
  --device=/dev/davinci0 ... --device=/dev/davinci15 \
  --device=/dev/davinci_manager --device=/dev/devmm_svm \
  --device=/dev/hisi_hdc \
  -v /home/:/home -v /data:/data \
  ... --net=host --shm-size=128g --privileged \
  cann8.5_pt2.6.0_kimi_k2_aarch_image:v0.1 /bin/bash
```

## YAML 配置与执行

### 修改配置

1. 修改 `set_env.sh` 中的 `IPs`（所有节点 IP，第 1 个为 master）
2. 修改 YAML 中 `model_path` 指向实际权重路径：
   ```
   model_path: "/data/models/Kimi-K2-Thinking"
   ```
3. 修改 `infer.sh` 中 `YAML_FILE_NAME`：

| 场景 | YAML_FILE_NAME |
|------|---------------|
| Prefill | `kimi_k2_thinking_rank_64_64ep_prefill_benchmark.yaml` |
| Decode | `kimi_k2_thinking_rank_128_128ep_decode_benchmark.yaml` |

### 卡数支持

| 场景 | 支持卡数 |
|------|----------|
| Prefill | 8-192 卡 |
| Decode | 8-192 卡 |

在 config 下 YAML 文件中修改 `world_size` 调整卡数。

### 拉起推理

```bash
bash infer.sh
```

## FAQ

- **HCCL_BUFFSIZE 不足**：日志出现 `HCCL_BUFFSIZE is too SMALL` 时，设置 `export HCCL_BUFFSIZE=实际需要的大小`，所有 Rank 保持一致
- **自定义算子导入失败**：出现 `'custom' object has no attribute` 时，参考自定义算子指南编译所需算子

## 参考文档

- [[wiki/static/model/models/kimi_k2_inference.md]] — Kimi-K2-Thinking 推理优化实践
- [YAML 参数描述](./config/README.md)