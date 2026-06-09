---
id: wiki_static_model_models_pangu_7b_inference
title: PanGu-7B推理
created: 2026-06-03
updated: 2026-06-03
tags: [pangu-7b, dense, mxfp8, atlas-a5, weight-conversion]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/pangu-7b/README.md"
---

# PanGu-7B推理

盘古7B模型是华为开源的盘古系列 Dense 大语言模型，参数量7B。本样例基于 HuggingFace 官方实现完成 NPU 适配优化，支持 Atlas A3/A5 系列产品。

## 环境依赖

| 依赖 | 版本 |
|------|------|
| CANN | 8.3.RC1.alpha002 |
| torch_npu | 7.2.RC1.alpha002 |
| PyTorch | 2.6.0 |
| Python | 3.11 |

## 权重准备

下载 [openPangu-Embedded-7B](https://huggingface.co/FreedomIntelligence/openPangu-Embedded-7B) 原始权重至本地路径。

### MXFP8 量化转换

当前仅支持 MXFP8 的 A8W8 量化（hif8 和 mxfp4 尚未开放），使用权重转换脚本：

```bash
python models/pangu-7b/utils/convert_model.py \
    --input_bf16_hf_path /dev/shm/ckpts/openPangu-Embedded-7B/ \
    --output_hf_path /dev/shm/ckpts/openPangu-Embedded-7B-MXFP8/ \
    --w8a8 --w_quant mxfp8
```

> 注意：MXFP8 量化仅支持 Atlas A5 硬件。

## 推理执行

1. 修改 YAML 文件中 `model_path` 参数，指向准备好的权重路径。参考配置：`models/pangu-7b/config/openpangu_v5_7b.yaml`
2. 修改 `models/pangu-7b/infer.sh` 中 `YAML_FILE_NAME` 参数，指定对应 YAML 文件名
3. 执行推理：

```bash
cd models/pangu-7b
bash infer.sh
```

多机环境需在每个节点上执行，并在 `executor/scripts/set_env.sh` 中配置 `IPs` 和 `cann_path`。

## 长序列推理

使用 LongBench 数据集时：
- YAML 中修改 `dataset: "LongBench"`
- 离线环境需手动下载 [LongBench](https://huggingface.co/datasets/zai-org/LongBench) 到 `dataset/LongBench` 目录

## 性能测试

```bash
cd cann-recipes-infer
bash ./models/pangu-7b/run_experiments.sh
```

## 参考文档

- [PanGu-7B 推理原始文档](raw/static/model/cann-recipes-infer/models/pangu-7b/README.md)
- [[YAML 参数配置]] — 模型 YAML 配置说明
- [[权重转换]] — 量化权重转换工具
- [[集合通信 HCCL]] — HCCL 环境变量配置