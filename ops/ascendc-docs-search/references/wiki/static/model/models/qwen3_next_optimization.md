---
id: wiki_static_model_models_qwen3_next_optimization
title: Qwen3-Next优化
created: 2026-06-03
updated: 2026-06-03
tags: [qwen3-next, gated-attention, gated-delta-net, cp-tp, recurrentgdn, chunkgdn, w8a8c8, mtp]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/docs/models/qwen3-next/qwen3_next_optimization.md"
---

# Qwen3-Next优化

Qwen3-Next 使用混合注意力架构，结合 GatedAttention 和 GatedDeltaNet (GDN) 模块实现超长上下文建模。优化覆盖并行策略、融合 Kernel、MTP 投机推理及 W8A8C8 量化。

## 并行策略 — CP + TP 混合

### Prefill — 分层异构并行

纯 TP 策略在超长序列下 All-Reduce 开销巨大，且 Attention Head 数为16 限制最大 16TP 规模，无法解决 Sequence 维度 OOM。

1. **Gated Attention 层**：CP + TP 混合并行。CP 将 Sequence 维度切分到不同 rank 降低激活值内存，使用 mCP×nTP 部署（如 m=4, n=2）。CP 复用 SGLang 框架 DP 通信域，AllGather 获取完整 kv，TP 组内 Reduce-Scatter 输出 MoE 所需 Scattered 排布
2. **GDN 层**：纯 TP 并行。GDN 涉及沿 Sequence 的卷积操作，不适合 Sequence 轴切分，且 num_head 足够 TP 切分

**ZigZag 负载均衡**：Sequence 切分为 cp_size×2 个 block，All-to-All 通信将因果顺序排布转换为 ZigZag 排布，每 rank 计算头尾对称切片，计算后再次 All-to-All 恢复因果顺序。

### Decode — TP + EP

Gated Attention/GDN 使用 TP，MoE 使用 EP。MoE 输入通过 Reduce-Scatter 获取 Scattered 排布数据，Attention/GDN 输入通过 All-Gather 拼接完整 hidden state。

## 融合 Kernel

### RecurrentGDN (AscendC)

使能 `recurrent_gated_delta_rule` 融合算子，替换 decode 阶段 GDN 模块计算，包含 Sigmoid + L2Norm + 注意力分数计算 + `ssm_state` 更新。

### ChunkGDN (PyPTO)

基于自研 PyPTO 框架实现 NPU ChunkGDN 融合 Kernel，提高融合算子编程易用性。

### mambav2_rmsnormgated

使能 `mambav2_rmsnormgated` 融合算子，将 RMSNorm + Silu + Mul 融合计算。

## MTP 投机推理

MTP 机制允许同时推理多个 Token 提升计算访存比。需注意：主模型 target_verify 推理后，需根据接受情况更新 linear attention 结构中的 `mamba_cache`，为下一轮提供正确的 `conv_state` 和 `ssm_state`。

## 量化策略 — W8A8C8

- **GDN**：除 conv 外采用 W8A8 量化
- **Gated Attention**：W8A8 量化，KVCache C8 量化
- **MoE**：路由专家 W8A8 量化
- **LM_Head**：暂不量化

W8A8：权重 Per-Channel Int8 + 数据 Per-Token Int8；KVCache C8：Per-Tensor Int8 动态量化。

精度表现：

| 模型   | MMLU | GPQA | DROP | MGSM |
|--------|------|------|------|------|
| BF16   | 89.9 | 73.6 | 88.9 | 92.4 |
| W8A8C8 | 89.8 | 74   | 88.4 | 92   |

## 参考文档

- [Qwen3-Next 优化原始文档](raw/static/model/cann-recipes-infer/docs/models/qwen3-next/qwen3_next_optimization.md)
- [[NPU 图模式]] — TorchAir 图模式详解
- [[MTP 执行机制]] — MTP 投机推理框架
- [[PD 分离部署]] — Prefill-Decode 分离推理