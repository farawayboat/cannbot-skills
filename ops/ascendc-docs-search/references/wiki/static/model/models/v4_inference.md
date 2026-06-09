---
id: wiki_static_model_models_v4_inference
title: DeepSeek-V4推理
created: 2026-06-03
updated: 2026-06-03
tags: [deepseek-v4, pd-disagg, ep, sas, compressor, fp8-mxfp4]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/docs/models/deepseek-v4/deepseek_v4_inference_guide.md"
---

# DeepSeek-V4推理

DeepSeek-V4 包含 Flash 和 Pro 两种规格，在 V3.2 DSA 基础上进一步通过 KV Cache 滑窗 (Window Cache) 和压缩算法 (KV Cache Compress) 减少 Attention 计算和访存开销。0 Day 支持模型推理，适配 `Atlas-A3 Pod` 和 `950PR/DT` 多代际芯片，提供长达 1M 序列推理能力。

## 模型结构特点

### Attention 稀疏与压缩

- 前两层：Flash 采用 Window Attention (SWA, sliding_window=128)；Pro 采用 128 倍 Compress Ratio (HCA)
- 后续层：交替使用 CSA (4倍压缩) 和 HCA (128倍压缩)；CSA 层叠加 LI 稀疏选取 Top 512 KV
- 采用 MQA 而非 MLA，不再区分 Prefill/Decode 计算流差异，引入 `attention_sink` 参数
- 128K 序列 HCA 后仅保留 1K KV，CSA 保留 32K KV，内存压力显著缓解

### MoE 专家

| 模型规格 | 路由专家数 | 共享专家数 | 单Token激活参数量 |
|----------|-----------|-----------|------------------|
| 285B     | 256       | 1         | 6G               |
| 1.6T     | 384       | 1         | 22.5G            |

前3层 `hash routing`，后40层 `soft routing`，每次激活 6 路由专家 + 1 共享专家。

### mHC (Manifold-Constrained Hyper-Connections)

传统残差连接扩展：hidden_state 多路扩展 → Pre Mapping 融合回一路 → Attention/MoE 计算 → Post Mapping 扩展 + Res Mapping 特征融合。

## 融合 Kernel

**Attention 部分**：Compressor、KvCompressEpilog、IndexerCompressEpilog、LI、**SAS (SparseAttnSharedKV)** 统一接口支持 SWA/CSA/HCA 多种 Attention 计算。

**mHC 部分**：`hc_pre`（融合 Pre Mapping + Norm 等）和 `hc_post`（融合 Post Mapping + Res Mapping 等）。hc_pre 同步提供 AscendC 和 PyPTO 两种实现。

## 并行策略

### Prefill — CP 并行

长序列 Attention 选用 CP 并行，采用 zigzag 切分实现负载均衡。需处理 SWA 和 KV Cache 压缩的切分约束：SWA 层需获取前序 128 KV；HCA 层前序 chunk 序列 128 对齐；CSA 层 Compressor 需 4 个 Overlap Token。

Attention 模块引入 2 次通信：(1) MQA 起始通信 128 hidden_states；(2) Compressor 后 CP 域 all_gather 获取完整压缩 Cache。CSA 场景可将 Window Attention 和 Compressor 数据分别通信，实现计算通信掩盖。

### Decode — DP + EP + 局部TP

- Attention DP、MoE EP、LM_head TP
- `o_a_proj` 权重较大可选局部 TP，通过 AlltoAll/ReduceScatter 实现 DP/TP 转换

## 量化策略

### Int8 (Atlas-A3) — W8A8C16

- MLAProlog：`q_b_proj` W8A8，其余不量化；KVCache C16
- IndexerProlog：`q_b_proj` W8A8；`indexer_q` A8；Indexer Cache C8
- LI：BatchMatmul Int8 计算
- MLAEpilog：`o_a_proj` 不量化，`o_b_proj` W8A8
- MoE：路由和共享专家 Linear W8A8

### Hybrid FP8-MXFP4 (950PR/DT)

原生 Hybrid FP8-MXFP4 模式 + MXFP8 替代 FP8 的 Linear 模式：
- MLAProlog：`q_a_proj`/`q_b_proj`/`kv_proj` MXFP8 W8A8；KVCache C8 伪量化
- MoE：路由专家 W4A8 (MXFP4)，共享专家 W8A8 (MXFP8)
- MLAEpilog：`o_a_proj`/`o_b_proj` W8A8 (MXFP8)

## 多流并行优化

- **Attention 多流**：MLAProlog 中 Q/KV 计算流并行；CSA 时 LI 与 Compressor 并行；通过 CV 控核确保算子分配合适核数
- **MoE 共享路由多流**：共享专家与路由专家并行
- **AICPU Scheduler**：SAS/LI 的 Tiling 信息可在层间复用，与 Embedding/MLAProlog 并行

## Benchmark

**950DT (16卡)** — V4 Flash MXFP8-MXFP4：8K 序列 1625TPS@10ms (MTP3)；128K 序列 1247TPS@12.83ms

**Atlas-A3 Pod (64卡)** — V4 Flash W8A8C16：8K 序列 4388TPS@29.17ms (MTP1)

## 参考文档

- [DeepSeek-V4 推理原始文档](raw/static/model/cann-recipes-infer/docs/models/deepseek-v4/deepseek_v4_inference_guide.md)
- [[AscendC融合算子(V4)]] — SAS/Compressor/LI/mHC AscendC 实现
- [[PyPTO融合算子(V4)]] — HCPre/MLAProlog PyPTO 实现
- [[TileLang融合算子(V4)]] — TileLang 实现
- [[mHC融合算子]] — HCPre/HCPost 融合详解
- [[NPU 图模式]] — NpuGraphEx 图模式加速
- [[PD 分离部署]] — Prefill-Decode 分离推理