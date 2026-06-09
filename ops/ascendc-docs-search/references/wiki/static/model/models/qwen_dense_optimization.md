---
id: wiki_static_model_models_qwen_dense_optimization
title: Qwen Dense优化
created: 2026-06-03
updated: 2026-06-03
tags: [qwen, dense, merged-qkv, gate-up, add-rms-norm, tp]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/docs/models/qwen/qwen_dense_optimization.md"
---

# Qwen Dense优化

Qwen2/Qwen3 Dense (非 MoE) 模型基于 Atlas A2/A3 的推理优化策略，涵盖 Attention/MLP TP 切分、残差融合、融合算子、图模式等。

## Attention TP 优化

### 切分策略

对 QKV 头切分：`num_heads` 按 `attn_tp_size` 切分，每卡 `num_heads_per_rank = num_heads // attn_tp_size`；GQA 场景下 key/value 头数可能少于 query 头数，每卡 `num_kv_heads_per_rank = max(num_kv_heads // attn_tp_size, 1)`。`o_proj` 按行切分。

### 计算分解 — merged_qkv_proj

将 Q、K、V 三个线性层合并为一次 Matmul 计算 (`merged_qkv_proj`)，提升计算性能。输出按 Q/K/V 拆分后，Qwen3 执行 QK-Norm + RoPE（Qwen2 无 QK-Norm），再计算 Attention，最后通过 `o_proj` 输出。

## MLP TP 优化

### 切分策略

`gate_proj` 与 `up_proj` 列切分，`down_proj` 行切分。合并 `gate_proj` + `up_proj` 为 `gate_up_proj`。

### 计算分解 — gate_up_proj

原始 MLP：`x = down(SiLU(gate(x)) * up(x))`，三个 matmul 运算。合并切分后的 `gate_proj` 和 `up_proj` 为一次 Matmul 计算，输出按中间维度切分后分别执行 SiLU 激活和 element-wise 乘法，最终 `down_proj` 输出。减少 kernel launch 次数，提升计算效率。

## 残差融合优化 — npu_add_rms_norm

原始实现中每层 DecoderLayer 残差连接和 RMSNorm 分开执行：

```python
residual = hidden_states
hidden_states = RMSNorm(hidden_states)
hidden_states = Attention(hidden_states)
hidden_states = residual + hidden_states  # 独立 residual add
```

使能 `torch_npu.npu_add_rms_norm` 融合算子，将残差加法与 RMSNorm 合并为一次 kernel 调用：

```python
hidden_states, residual = npu_add_rms_norm(residual, hidden_states, weight, eps)
```

每层含两处残差连接（Attention 前 + MLP 前），融合后每层减少两次独立 tensor 加法及对应显存读写开销。residual 作为参数在层间传递，不再每层内部独立 add。

## 融合算子

- **RmsNorm**：`torch_npu.npu_rms_norm` 替代手动 variance + rsqrt 实现
- **RoPE**：`torch_npu.npu_apply_rotary_pos_emb` 替代 `rotate_half` + 手动乘加，cos/sin 预计算缓存
- **FlashAttention**：`torch.ops.npu.npu_fused_infer_attention_score_v2` 支持全量和增量计算场景

## 图模式

通过覆写 `ModelRunner.graph_compile` 将模型编译为静态图，获得更好推理性能。

## 参考文档

- [Qwen Dense 优化原始文档](raw/static/model/cann-recipes-infer/docs/models/qwen/qwen_dense_optimization.md)
- [[NPU 图模式]] — TorchAir 图模式详解
- [[Paged KV Cache]] — KV Cache 管理机制
- [[MTP 执行机制]] — MTP 投机推理框架