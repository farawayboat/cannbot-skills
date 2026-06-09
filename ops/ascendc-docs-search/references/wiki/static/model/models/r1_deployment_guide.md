---
id: wiki_static_model_models_r1_deployment_guide
title: DeepSeek-R1 部署指南
created: 2026-06-03
updated: 2026-06-03
tags: [deepseek-r1, deployment, infer-sh, oom, custom-params, pd-disagg]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/deepseek_r1/README.md"
---

# DeepSeek-R1 部署指南

基于 CANN 平台在 Atlas A3 集群部署 DeepSeek-R1 模型，支持离线推理和在线 PD 分离推理两种模式，提供 W8A8C8/W8A8C16/BF16 多种量化方案。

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
   pip3 install -r ./models/deepseek_r1/requirements.txt
   ```
4. 修改 `executor/scripts/set_env.sh` 中的 `IPs`（节点 IP 列表）和 `cann_path`

## 权重准备与转换

从 HuggingFace 下载 DeepSeek-R1 FP8 原始权重，然后通过 `weight_convert.sh` 转换：

| 量化模式 | quant_mode | 适用范围 |
|----------|-----------|----------|
| Bfloat16 | `bfloat16` | DeepSeek-R1 / Kimi-K2 |
| W8A8C16 | `w8a8c16` | DeepSeek-R1 / Kimi-K2 |
| W8A8C8 | `w8a8c8` | 仅 DeepSeek-R1 |

```bash
bash utils/weight_convert.sh \
  --input_fp8_hf_path /data/models/origin/DeepSeek-R1-FP8 \
  --output_hf_path /data/models/origin/DeepSeek-R1-W8A8C8 \
  --quant_mode w8a8c8
```

NPU 环境下转换前需执行 `source ${cann_path}/bin/setenv.bash`。

## 统一推理脚本 infer.sh

统一入口 `executor/scripts/infer.sh`，支持离线推理和在线 PD 分离两种模式：

| 参数 | 含义 | 取值示例 |
|------|------|----------|
| `--model` | 模型目录名 | `deepseek_r1` |
| `--mode` | 推理模式 | `offline` / `online` |
| `--yaml` | 离线模式 YAML 文件名 | `decode_r1_rank_16_16ep_a8w8.yaml` |
| `--pd_role` | 在线模式 PD 角色 | `prefill` / `decode` |
| `--p_yaml_name` | Prefill YAML（可选） | `deepseek_r1_pd/prefill.yaml` |
| `--d_yaml_name` | Decode YAML（可选） | `deepseek_r1_pd/decode.yaml` |

### 离线推理

```bash
bash executor/scripts/infer.sh --model deepseek_r1 \
  --yaml decode_r1_rank_16_16ep_a8w8.yaml
```

### 在线 PD 分离推理

```bash
bash executor/scripts/infer.sh --model deepseek_r1 \
  --mode online --pd_role prefill
```

## custom_params 高级参数

YAML 文件 `model_config.custom_params` 下支持以下优化开关：

| 参数名 | 类型 | 默认值 | 含义 |
|--------|------|--------|------|
| `enable_mla_prolog` | bool | false | 启用 MLA prolog 融合算子，提升 Attention 前置计算吞吐 |
| `enable_multi_streams` | bool | false | 图模式下 MoE 共享专家多流并行计算 |
| `enable_superkernel` | bool | false | 图模式下 superkernel 加速，多算子融合为大核 |
| `moe_chunk_max_len` | int | 65536 | MoE token 分发最大 chunk 长度，避免长序列 OOM |
| `micro_batch_mode` | int | 0 | Prefill micro batch 模式：0=关闭，1=DP/EP 切分，2=SP/TP/EP 切分 |
| `enable_o_proj_alltoall` | bool | false | Attention o_proj all-to-all 通信优化 |

## OOM 缓解策略

长序列请求在 Prefill 阶段易触发 OOM，主要成因和对策：

1. **Attention Softmax 峰值内存**：使能 Paged Attention + Flash Attention 融合算子，切块计算避免 `q_s * kv_s` 峰值
2. **Prefill batch 内存过高**：配置 YAML 中 `max_prefill_tokens` 限制单次 prefill batch 总 token 数，控制峰值内存
3. **MoE 负载不均峰值内存**：通过 `moe_chunk_max_len` 开启 Chunk MoE 串行推理，降低极端场景峰值（仅 Prefill 生效，有性能影响）

## Benchmark

Atlas A3 64-card W8A8C8 量化性能：

| Quant Mode | Global Batch Size | Seq Length | Chips | TPOT (ms) | Throughput (tok/p/s) |
|-----------|-------------------|------------|-------|-----------|----------------------|
| W8A8C8 | 6144 | 4096 | 64 | 44.9 | 2138 |

> 性能数据基于 MTP1 + perfect eplb 配置，平均 1 个 draft token 中 accept token 为 0.7 个。

## 数据集配置

- **内置 prompt**：`dataset/default_prompt.json`
- **LongBench**：YAML 中设 `dataset: "LongBench"`，联网自动下载，离线需手工放置
- **InfiniteBench**：下载 longbook_qa_eng 数据集至 `dataset/InfiniteBench`

## 参考文档

- [[wiki/static/model/models/r1_decode_optimization.md]] — DeepSeek-R1 Decode 优化实践
- [[wiki/static/model/framework/executor_framework.md]] — Executor 执行器框架
- [CANN 安装文档](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/900/softwareinst/instg/instg_0090.html)
- [DeepSeek-R1 权重](https://huggingface.co/deepseek-ai/DeepSeek-R1/tree/main)