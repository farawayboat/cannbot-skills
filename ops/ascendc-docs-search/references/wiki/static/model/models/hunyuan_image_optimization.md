---
title: "HunyuanImage-3.0 模型 NPU 推理优化"
ID: wiki_static_model_models_hunyuan_image_optimization
tags: [hunyuan-image, tp-ep, swiglu, mla-prolog, graph-compile]
sources: ["raw/static/model/cann-recipes-infer/docs/models/hunyuan-image-3.0/hunyuan_image_3_optimization.md"]
created: 2026-06-03
updated: 2026-06-03
---

# HunyuanImage-3.0 模型 NPU 推理优化

HunyuanImage-3.0 基于 Atlas A2/A3 的 TP/EP 推理及算子融合优化方案。ModelRunner 接入，参考 [[wiki/static/model/framework/executor_framework.md]]。

## 切分策略

### Attention TP

QKV 头按 `attn_tp_size` 切分：`num_heads_per_rank = num_heads // attn_tp_size`，`num_key_value_heads_per_rank = max(num_key_value_heads // attn_tp_size, 1)`。将 Q/K/V 线性层合并为 `merged_qkv_proj` 单次 Matmul，拆分后 Q/V 归一化+RoPE → FIA → `o_proj` 输出。`o_proj` 按行切分。

### MoE TP

`gate_proj`/`up_proj` 列切分合并为 `w13_weight`，`down_proj` 行切分。使能 `torch_npu.npu_swiglu` 融合算子：沿末维切分两块后计算 `SiLU(x[0]) * x[1]`，合并 gate+up 计算提升效率。

### MoE EP + DoubleRouting

TP 下 routing/finalizing 开销与 RANK 数无关，占比随 RANK 增加而提升。改用 EP：gating 切分 S 轴，routing/finalizing 计算量降为 `1/ep_size`。DoubleRouting 流程：

1. GatingTopK → InitRouting 确定 token-专家分配
2. all_to_all 发送 tokens_per_expert 至对应 RANK
3. all_to_all 发送 tokens 至对应 RANK
4. LocalRerouting（按专家序重排 token）
5. GroupedMatMul 专家计算
6. LocalFinalizeRerouting（排序回原排布）
7. all_to_all 返回 token 至 TP 域
8. FinalizeRerouting TP 域内累加

`q_proj` 前 AllGather + `o_proj` 后 ReduceScatter，为通算融合创造机会。

## 并行优化

### MoE 多流并行

共享专家计算与路由专家 all_reduce 通信通过异步机制流水掩盖。

### VAE 并行

空间并行：按 H/W 维切分图像块分配多 NPU。卷积操作交换边界数据、attention 全局收集 K/V、插值扩展边界后裁剪。

### CFG 并行

CFG 无条件/条件生成拆分到两张卡，all_gather 互取结果后按引导系数混合。TP2+CFGP 排布。

## 通算融合

### AllGatherMM

`torch_npu.npu_all_gather_base_mm` 替换 AllGather+qkv_proj，仅支持 2D tensor、第 0 轴切分。需 layout `[b s h]` → `[(s b) h]`，s 轴必须在最内侧。

### MMReduceScatter

`torch_npu.npu_mm_reduce_scatter_base` 替换 o_proj+ReduceScatter，layout `[b n s d]` → `[(s b) (n d)]`。A2 平台暂未使能。

## GMM 与 Routing

- `npu_moe_init_routing` / `npu_moe_compute_expert_tokens` / `npu_moe_finalize_routing`：MoE routing 全流程
- `npu_grouped_matmul`：多专家并行矩阵乘。参考 `HunyuanMoE` 类实现。

## RmsNorm

`torch_npu.npu_rms_norm` 替代小算子，提升推理性能。

## 消除冗余计算

| 优化 | 方法 |
|------|------|
| RoPE cast 冗余 | cos/sin 转 bfloat16 避免重复 cast |
| gate cast 冗余 | `torch.npu.amp.autocast(enabled=False)` 屏蔽 autocast |
| FA scale 冗余 | `scale` 提前计算为成员变量复用 |
| timestep_index 冗余 | `item()` 强同步操作提前至 `__call__` 开头透传 |

## 参考文档

- [HunyuanImage-3.0 优化原文](raw/static/model/cann-recipes-infer/docs/models/hunyuan-image-3.0/hunyuan_image_3_optimization.md)
- [[wiki/static/model/framework/executor_framework.md]] — Executor 框架
- [[wiki/static/model/kernels/mhc_fusion_operators.md]] — 融合算子总览
- [[wiki/static/model/modules/mm_inference_pipeline.md]] — 多模态推理管线