---
title: "模型YAML配置参数集"
ID: wiki_static_model_framework_model_yaml_config_params
tags: [yaml-config, inference-config, exe-mode, parallel-config, custom-params]
sources: ["raw/static/model/cann-recipes-infer/models/deepseek-v4/config/README.md", "raw/static/model/cann-recipes-infer/models/deepseek-v3.2-exp/config/README.md", "raw/static/model/cann-recipes-infer/models/kimi-k2-thinking/config/README.md", "raw/static/model/cann-recipes-infer/models/longcat-flash/config/README.md", "raw/static/model/cann-recipes-infer/models/hunyuan-video/config/README.md", "raw/static/model/cann-recipes-infer/models/hunyuan-image-3.0/config/README.md", "raw/static/model/cann-recipes-infer/models/glm-5/config/README.md", "raw/static/model/cann-recipes-infer/models/pangu-7b/config/README.md", "raw/static/model/cann-recipes-infer/models/wan2.2-i2v/config/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# 模型YAML配置参数集

cann-recipes-infer 各模型推理 YAML 的参数参考集。YAML 文件位于各模型 `config/` 目录下，通过 `infer.sh` 或统一入口 `executor/scripts/infer.sh` 拉起推理。

## Basic Config（基础配置）

| 参数 | 类型 | 说明 | 模型示例 |
|------|------|------|---------|
| `model_name` | string | 模型名称 | `deepseek_v4`, `GLM-5`, `longcat_flash` |
| `model_path` | string | 权重路径 | `/data/models/deepseek_v4_int8_w8a8` |
| `exe_mode` | string | 执行模式 | 见下表 |
| `world_size` | int | 全局 rank 数 | 1–128 |

### exe_mode 选项

| 值 | 说明 | 适用模型 |
|----|------|---------|
| `eager` | 单算子逐执行，调试用 | 全部 |
| `ge_graph` | torchair GE 图模式，Decode 整图编译 | deepseek-v3.2-exp, kimi-k2, GLM-5, longcat-flash, gemma4 |
| `npugraph_ex` | torch.compile aclgraph 模式 | deepseek-v4, gemma4 |
| `acl_graph` | ACL 固定图模式 | pangu-7b |

## Model Config（模型配置）

### 通用参数

| 参数 | 类型 | 说明 |
|------|------|------|
| `pa_block_size` | int | PA block 大小，支持 128/256 |
| `with_ckpt` | bool | 是否加载 checkpoint |
| `enable_multi_streams` | bool/int | 多流并行优化 |
| `enable_profiler` | bool | 性能分析采集 |
| `enable_cache_compile` | bool | 编译缓存持久化 |
| `prefill_mini_batch_size` | int | Prefill mini batch，支持 0/1/2/3 |
| `perfect_eplb` | bool | MoE 均匀专家选择（测试用） |
| `enable_online_split_weight` | bool | 在线权重切分 |
| `enable_auto_split_weight` | bool | 自动权重切分 |
| `next_n` | int | MTP 多 token 预测步数，支持 0/1/2/3 |
| `enable_weight_nz` | bool | NZ 权重格式 |
| `enable_offload` | bool | Offload 到 CPU |
| `platform_version` | string | 推理平台，`"A3"` / `"950"` |

### 模型特有参数

| 参数 | 模型 | 说明 |
|------|------|------|
| `enable_superkernel` | longcat-flash | SuperKernel Decode 层循环外包 |
| `enable_mla_prolog` | longcat-flash | MLA Prolog 融合算子 |
| `enable_prefetch` | longcat-flash | Prefetch 优化 |
| `decode_only` | longcat-flash | 仅 Decode 测试（长序列） |
| `enable_afd` | longcat-flash | Attention-FFN 分离推理 |
| `moe_chunk_max_len` | longcat-flash | MoE 层 chunk 最大长度 |
| `enable_static_kernel` | deepseek-v4 | npugraph_ex 静态 kernel |
| `enable_limit_core` | deepseek-v4 | 多流绑核限制 |
| `enable_pypto` | deepseek-v4 | PyPTO 算子使能 |
| `mm_quant_mode` | pangu-7b | 量化模式 A16W16 / A8W8 |
| `gmm_quant_mode` | pangu-7b | GMM 量化模式 A16W16 / A8W8 |
| `tokenizer_mode` | pangu-7b | Tokenizer 模式 default / chat |

### 视频生成模型参数

| 参数 | 模型 | 说明 |
|------|------|------|
| `model_args.model-base` | hunyuan-video | 权重根目录 |
| `dit_cache.method` | hunyuan-video, wan22 | DiT Cache: NoCache / FBCache / TeaCache / TaylorSeer |
| `dit_cache.params.rel_l1_thresh` | hunyuan-video, wan22 | L1 阈值 |
| `sparse.method` | hunyuan-video | 稀疏 Attention: no_sparse / TopK / SVG |
| `env_vars.CFG_PARALLEL` | hunyuan-image | CFG 并行开关 |
| `env_vars.USE_VAE_PARALLEL` | hunyuan-image | VAE 并行开关 |
| `model_args.attn-impl` | hunyuan-image | Attention 实现: sdpa / flash_attention_2 / npu |
| `model_args.moe-impl` | hunyuan-image | MoE 实现: eager / flashinfer / npu_grouped_matmul |
| `model_args.moe-ep / moe-tp` | hunyuan-image | MoE EP/TP 互斥选择 |

## Data Config（数据配置）

| 参数 | 类型 | 说明 |
|------|------|------|
| `dataset` | string | 数据集：default / LongBench / InfiniteBench |
| `input_max_len` | int | 最大输入长度 |
| `max_new_tokens` | int | 最大生成 token 数 |
| `batch_size` | int | 全局 batch size |
| `temperature` | float | 采样温度（0=贪心） |

## Parallel Config（并行配置）

| 参数 | 说明 | 各模型典型值 |
|------|------|-------------|
| `cp_size` | Prefill CP 并行度 | 1 / world_size |
| `attn_tp_size` | Attention TP | 1–8 |
| `oproj_tp_size` | O_proj TP（attn_tp=1 时独立设置） | 1–16 |
| `dense_tp_size` | Dense MLP TP | 1–8 |
| `moe_tp_size` | MoE TP | 1（通常走 EP） |
| `embed_tp_size` | Embedding TP | 1–16 |
| `lmhead_tp_size` | LM Head TP | 1–16 |
| `kvp_size` | KV Cache KVP | 1（默认禁用） |

### 各模型并行配置示例

| 模型 | world_size | attn_tp | oproj_tp | dense_tp | moe(ep) | embed_tp | lmhead_tp |
|------|-----------|---------|----------|----------|---------|----------|-----------|
| deepseek-v4 | 128 | 1 | 1–8 | — | EP | 16 | 16 |
| deepseek-v3.2-exp | 128 | 1 | 8 | 1 | EP | 16 | 16 |
| kimi-k2-thinking | 128 | 1 | 8 | 1 | EP | 16 | 16 |
| GLM-5 | 128 | 1 | 8 | 1 | EP | 16 | 16 |
| longcat-flash | 32 | 1 | 8 | 8 | EP | 1 | 1 |
| pangu-7b | 1 | 1 | — | — | 1 | 1 | 1 |

## 权重量化配置

| 参数 | 模型 | 说明 |
|------|------|------|
| `model_path` 含 `_w8a8` / `_int8` | deepseek-v4 | W8A8 量化权重路径 |
| `mm_quant_mode` | pangu-7b | A16W16 / A8W8 |
| `fa-perblock-fp8 / mm-mxfp8` | hunyuan-video | 950PR FP8/MXFP8 量化 |
| `quant_type` | sana-video | bf16 / a8w8 / a4w4 |

## 参考文档

- [[wiki/static/model/framework/inference_config.md]]
- [YAML 参数描述（deepseek-v4）](https://gitcode.com/cann/cann-recipes-infer/blob/master/models/deepseek-v4/config/README.md)