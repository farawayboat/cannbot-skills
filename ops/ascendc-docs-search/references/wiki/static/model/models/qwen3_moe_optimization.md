---
id: wiki_static_model_models_qwen3_moe_optimization
title: Qwen3-MoE优化
created: 2026-06-03
updated: 2026-06-03
tags: [qwen3-moe, swiglu, gmm, gating-top-k, deepep]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/docs/models/qwen3-moe/qwen3_moe_optimization.md"
---

# Qwen3-MoE优化

基于 Atlas A3 的 Qwen3-MoE 模型低时延推理优化，8卡 decode 部署实现 BF16 单 batch 时延 <20ms。

## Attention TP 优化

### 切分策略

QKV 头切分：每卡 `num_heads_per_rank = num_heads // attn_tp_size`，`num_kv_heads_per_rank = max(num_kv_heads // attn_tp_size, 1)`。`o_proj` 按行切分。

### 计算分解 — merged_qkv_proj

合并 Q/K/V 线性层为一次 Matmul 计算，拆分后执行 QK-Norm + RoPE，再计算 FlashAttention，最后 `o_proj` 输出。

## MoE TP 优化

### 切分策略

每个专家相当于一个 MLP 层，`gate_proj`/`up_proj` 列切分，`down_proj` 行切分。合并为 `w13_weight`。

### 计算分解 — npu_swiglu

原始：`x = down(SiLU(gate(x)) * up(x))`。合并切分后的 `gate_proj` + `up_proj` concat，使能 `torch_npu.npu_swiglu` 融合算子：

1. 输入沿最后一维切分为两块：`x = torch.chunk(x, 2, -1)`
2. 计算 `SiLU(x[0]) * x[1]`

提升整体计算效率，减少 kernel launch 次数。

## GMM 使能和 Routing 优化

原始 for 循环处理每个专家效率低，CANN 提供系列融合算子：

- **快速选择专家**：`torch_npu.npu_moe_gating_top_k_softmax` 替代先 topk 再 softmax 的多算子操作
- **高效排序和 token 路由**：
  - `npu_moe_init_routing` — 获取专家排序
  - `npu_moe_compute_expert_tokens` — 获取每专家需计算 token 数
  - `npu_moe_finalize_routing` — 排布加权求和获最终输出
- **高性能专家计算**：`torch_npu.npu_grouped_matmul` — 同时计算多个专家矩阵乘

## 其他融合算子

- **RmsNorm**：`torch_npu.npu_rms_norm` 替代手动实现
- **FlashAttention**：`torch.ops.npu.npu_fused_infer_attention_score` 支持图模式，支持全量和增量计算

## 图模式与编译缓存

`Qwen3MoeRunner` 覆写 `ModelRunner.graph_compile` 将模型编译为静态图。使能图编译缓存避免每次推理重新编译：

```python
if self.enable_cache_compile:
    case_name = "compile_cache/" + os.getenv("CASE_NAME")
    cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), case_name)
    self.model.decode = tng.inference.cache_compile(self.model.decode, cache_dir=cache_dir,
                    config=compiler_config, dynamic=True, fullgraph=True, ge_cache=True)
```

缓存默认路径 `./compile_cache/CASE_NAME`。

## 集合通信 AIV 展开

```shell
export HCCL_OP_EXPANSION_MODE=AIV
```

## 参考文档

- [Qwen3-MoE 优化原始文档](raw/static/model/cann-recipes-infer/docs/models/qwen3-moe/qwen3_moe_optimization.md)
- [[NPU 图模式]] — TorchAir 图模式详解
- [[Paged KV Cache]] — KV Cache 管理机制
- [[MTP 执行机制]] — MTP 投机推理框架