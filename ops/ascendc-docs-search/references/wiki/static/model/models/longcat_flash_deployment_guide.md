---
id: wiki_static_model_models_longcat_flash_deployment_guide
title: LongCat-Flash 部署指南
created: 2026-06-03
updated: 2026-06-03
tags: [longcat, deployment, graph-mode, cache-compile, multi-stream]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/longcat-flash/README.md"
---

# LongCat-Flash 部署指南

基于 CANN 平台在 Atlas A3 集群部署 LongCat-Flash-Chat 模型，支持 BF16/W8A8 推理、图模式执行、MTP2、KVP 长序列 KV Cache 分片等特性。

## 环境准备

### 软件依赖

| 软件 | 版本 |
|------|------|
| CANN | 8.5.0 |
| torch_npu | v2.6.0（源码编译，CommitID `71047a9`） |

### 支持硬件

- Atlas A3 系列产品

### 安装步骤

1. 安装 CANN toolkit + A3-ops 二进制算子包
2. 安装 torch_npu v2.6.0（源码编译安装）
3. 克隆源码并安装依赖：
   ```bash
   git clone https://gitcode.com/cann/cann-recipes-infer.git
   pip3 install -r ./models/longcat-flash/requirements.txt
   ```
4. 修改 `executor/scripts/set_env.sh` 中的 `IPs` 和 `cann_path`

## 权重准备与转换

下载 [LongCat-Flash-Chat 权重](https://huggingface.co/meituan-longcat/LongCat-Flash-Chat/tree/main) 至本地路径。

### W8A8 权重转换

```bash
python models/longcat-flash/utils/convert_model.py \
  --input_bf16_hf_path /data/models/LongCat-Flash-Chat \
  --output_hf_path /data/models/LongCat-Flash-Chat-W8A8
```

NPU 环境下转换前需 `source ${cann_path}/bin/setenv.bash`。

## 推理执行

### YAML 配置

`models/longcat-flash/config` 目录下提供多种 YAML 样例，以 `longcat_flash_densetp8_ep32_gegraph_mtp.yaml` 为例：

1. 修改 YAML 中 `model_path` 指向权重路径
2. 修改 `models/longcat-flash/infer.sh` 中 `YAML_FILE_NAME`

### 执行推理

```bash
cd models/longcat-flash
bash infer.sh
```

> 多机环境需在每个节点上执行。

## 数据集配置

- **内置 prompt**：`dataset/default_prompt.json`
- **LongBench**：YAML 中设 `dataset: "LongBench"`，联网自动下载，离线需手工放置

## Benchmark

Atlas A3 W8A8 量化性能（MTP2 + perfect eplb）：

| Enable AFD | Quant | GBS | Seq | Chips | TPOT (ms) | Throughput (tok/p/s) |
|-----------|-------|-----|-----|-------|-----------|----------------------|
| N | W8A8 | 512 | 4608 | 64 | 10.37 | 771.46 |
| N | W8A8 | 256 | 4608 | 32 | 10.64 | 751.88 |
| N | W8A8 | 256 | 4608 | 64 | 9.95 | 402.01 |
| Y | W8A8 | 256 | 4608 | 64 | 9.5 | 421.05 |

> AFD 场景下 Attention Instance Node 数和 FFN Instance Node 数需相同（M==N），因 Send/Recv 算子当前仅支持 1:1 模式。

## OOM 缓解策略

1. **MoE 负载不均**：通过 YAML `moe_chunk_max_len` 开启 Chunk MoE 串行推理，降低峰值内存（仅 Prefill 生效）
2. **长序列 KV Cache 内存过高**：使能 KVP 特性，将 KV Cache 沿 S 维度交错存储至多个 rank，通过 YAML `kvp_size` 设置切分大小

## 参考文档

- [[wiki/static/model/models/longcat_flash_optimization.md]] — LongCat-Flash 推理优化实践
- [CANN 安装文档](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/850/softwareinst/instg/instg_0001.html)