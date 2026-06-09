---
title: "GPT-OSS 模型 NPU 推理优化"
ID: wiki_static_model_models_gpt_oss_optimization
tags: [gpt-oss, scatter-update, fixed-kv, rms-norm, add-rms-norm]
sources: ["raw/static/model/cann-recipes-infer/docs/models/gpt-oss/gpt_oss_optimization.md"]
created: 2026-06-03
updated: 2026-06-03
---

# GPT-OSS 模型 NPU 推理优化

GPT-OSS 系列模型基于 Atlas A2 的 NPU 推理优化实践。GPT-OSS-120B 采用 8 卡部署，GPT-OSS-20B 可单 device 部署。统一流程接入，参考 [[wiki/static/model/framework/executor_framework.md]]。

## Attention TP 优化

对 QKV 头按 `tp_size` 切分：`num_heads_per_rank = num_heads // tp_size`，`num_key_value_heads_per_rank = max(num_key_value_heads // tp_size, 1)`。将 `q_proj`/`k_proj`/`v_proj` 合并为 `qkv_proj` 单次 Matmul，最大化 NPU 计算能力，最后通过 `o_proj` 输出。

## MoE TP 优化

对 MoE 层的 `gate_proj`/`up_proj` 列切分，`down_proj` 行切分。合并 `gate_proj` 和 `up_proj` 为 `gate_up_proj`，提升计算性能。

## 固定 KV Cache

- 预分配固定大小 KV Cache tensor `(batch * seq_len * num_key_value_heads_per_rank * head_dim)`，`seq_len` 至少为输入输出最大总和，避免动态申请的性能损失。实现位于 `GptOssForCausalLM.init_cache`
- 使用 `torch_npu.scatter_update` 对指定位置更新 KV Cache，替代逐位置赋值

## 融合算子使能

### RMSNorm / AddRMSNorm 融合

使用 `torch_npu.npu_rms_norm` 和 `torch_npu.npu_add_rms_norm` 替换 `GptOssRMSNorm.forward`，多算子合并为单 kernel，减少搬运和头尾开销。参考 [[wiki/static/model/kernels/mhc_fusion_operators.md]]。

### Flash Attention

使能 `torch_npu.npu_fused_infer_attention_score_v2` 推理图模式 FlashAttention，支持全量和增量计算场景。参考 [[wiki/static/model/framework/paged_kv_cache.md]]。

### GMM 与 Routing 优化

- `torch_npu.npu_moe_gating_top_k_softmax`：快速计算 token-专家路由分数
- `torch_npu.npu_moe_init_routing`：获取专家排序
- `torch_npu.npu_moe_compute_expert_tokens`：获取每个专家的 token 数
- `torch_npu.npu_moe_finalize_routing`：专家计算后 token 重排加权求和
- `torch_npu.npu_grouped_matmul`：多专家矩阵乘并行计算

## 集合通信 AIV 展开

利用 Vector Core 加速 AllReduce，环境变量使能：

```shell
export HCCL_OP_EXPANSION_MODE=AIV
```

## 参考文档

- [GPT-OSS 优化原文](raw/static/model/cann-recipes-infer/docs/models/gpt-oss/gpt_oss_optimization.md)
- [[wiki/static/model/framework/executor_framework.md]] — Executor 统一流程
- [[wiki/static/model/framework/paged_kv_cache.md]] — KV Cache 管理
- [[wiki/static/model/kernels/mhc_fusion_operators.md]] — 融合算子总览