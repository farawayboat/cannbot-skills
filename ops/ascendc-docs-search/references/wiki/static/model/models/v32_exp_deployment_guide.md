---
id: wiki_static_model_models_v32_exp_deployment_guide
title: DeepSeek-V3.2-Exp 部署指南
created: 2026-06-03
updated: 2026-06-03
tags: [deepseek-v3.2, deployment, yaml-config, benchmark]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/deepseek-v3.2-exp/README.md"
---

# DeepSeek-V3.2-Exp 部署指南

基于 CANN 平台在 Atlas A3 集群部署 DeepSeek-V3.2-Exp 模型，支持 BF16/W8A8C16/W8A8C8/W4A8C8 多种量化方案，Prefill 支持 8-128 卡，Decode 支持 8-128 卡。

## 环境准备

### 硬件与软件

| 项目 | 要求 |
|------|------|
| 产品型号 | Atlas A3 系列 |
| 操作系统 | Linux ARM |
| Docker 镜像 | `cann8.5_pt2.6.0_dsv3.2_aarch_image:v0.7` |
| 驱动版本 | Ascend HDK 25.2.0 |

> 通过 `npu-smi info` 确认驱动版本为 25.2.0，不匹配需先安装对应固件和驱动。

### 快速部署

1. **下载源码**：
   ```bash
   git clone https://gitcode.com/cann/cann-recipes-infer.git
   ```
2. **下载数据集**：下载 InfiniteBench longbook_qa_eng 至 `dataset/InfiniteBench`
3. **下载权重**：[DeepSeek-V3.2-Exp FP8 权重](https://huggingface.co/deepseek-ai/DeepSeek-V3.2-Exp)，放置于如 `/data/models/DeepSeek-V3.2-Exp-fp8`
4. **导入 Docker 镜像**：
   ```bash
   docker load -i cann8.5_pt2.6.0_dsv3.2_aarch_image_v0.7.tar
   ```

### Docker 容器

在各节点拉起容器，挂载权重路径和源码路径，容器名默认 `cann_recipes_infer`：

```bash
docker run -u root -itd --name cann_recipes_infer \
  --ulimit nproc=65535:65535 --ipc=host \
  --device=/dev/davinci0 ... --device=/dev/davinci15 \
  --device=/dev/davinci_manager --device=/dev/devmm_svm \
  --device=/dev/hisi_hdc \
  -v /home/:/home -v /data:/data \
  ... --net=host --shm-size=128g --privileged \
  cann8.5_pt2.6.0_dsv3.2_aarch_image:v0.7 /bin/bash
```

## 权重转换

在 NPU 环境下转换前需 `source ${cann_path}/bin/setenv.bash`。

| 量化模式 | quant_mode | 说明 |
|----------|-----------|------|
| Bfloat16 | `bfloat16` | BF16 推理 |
| W8A8C16 | `w8a8c16` | INT8 权重 + FP16 KV Cache |
| W8A8C8 | `w8a8c8` | INT8 权重 + INT8 KV Cache |
| W4A8C8 | `w4a8c8` | INT4 权重 + INT8 KV Cache |

```bash
bash utils/weight_convert.sh \
  --input_fp8_hf_path /data/models/DeepSeek-V3.2-Exp-FP8 \
  --output_hf_path /data/models/DeepSeek-V3.2-Exp-W8A8C8 \
  --quant_mode w8a8c8
```

## YAML 配置与执行

### 修改配置

1. 修改 `set_env.sh` 中的 `IPs`（所有节点 IP，确保第 1 个 IP 是 master）
2. 修改 YAML 文件中 `model_path` 指向实际权重路径
3. 修改 `infer.sh` 中 `YAML_FILE_NAME`：

| 场景 | YAML_FILE_NAME |
|------|---------------|
| BF16 Prefill | `deepseek_v3.2_exp_rank_64_64ep_prefill_benchmark.yaml` |
| BF16 Decode | `deepseek_v3.2_exp_rank_128_128ep_decode_benchmark.yaml` |
| W8A8C8 Prefill | `deepseek_v3.2_exp_rank_64_64ep_w8a8c8_prefill_benchmark.yaml` |
| W8A8C8 Decode | `deepseek_v3.2_exp_rank_128_128ep_w8a8c8_decode_benchmark.yaml` |

### 卡数支持

| 场景 | BF16 支持 | INT8 支持 |
|------|----------|----------|
| Prefill | 32-128 卡 | 8-128 卡 |
| Decode | 32-128 卡 | 8-128 卡 |

在 config 下 YAML 文件中修改 `world_size` 调整卡数。

### 拉起推理

```bash
bash infer.sh
```

## FAQ

- **HCCL_BUFFSIZE 不足**：日志出现 `HCCL_BUFFSIZE is too SMALL` 时，设置 `export HCCL_BUFFSIZE=实际需要的大小`，所有 Rank 保持一致
- **自定义算子导入失败**：出现 `'custom' object has no attribute` 时，参考自定义算子指南编译所需算子

## 参考文档

- [[wiki/static/model/models/v32_exp_inference.md]] — DeepSeek-V3.2-Exp 推理优化实践
- [CANN 集合通信文档](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/83RC1alpha003/maintenref/envvar/envref_07_0080.html)
- [YAML 参数描述](./config/README.md)