---
id: wiki_static_model_models_v32_exp_inference
title: DeepSeek-V3.2-Exp推理
created: 2026-06-03
updated: 2026-06-03
tags: [deepseek-v3.2, dsa, li, sfa, cp-ep, w8a8c16]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/docs/models/deepseek-v3.2-exp/deepseek_v3.2_exp_inference_guide.md"
---

# DeepSeek-V3.2-Exp推理

DeepSeek-V3.2-Exp 引入 **DSA (DeepSeek Sparse Attention)** 稀疏架构提高长序列计算效率。本实践 0day 实现 BF16 部署，1day 实现 W8A8C16 部署，支持 C8 量化。4~8K 常规序列继承 V3.1 优化，16K~166K 长序列结合 DSA 稀疏收益性能超越 V3.1。

DSA 新增 **Lightning Indexer (LI)** 和 **Sparse Flash Attention (SFA)** 算子，首次公布自研 **PyPTO** 实现（仅需数百行代码完成动态 Shape 算子编程），**TileLang** 开源社区同步支持。

## DSA 稀疏 Attention

LI 为轻量类 MQA 结构，新增 `q_b_proj`、`wk_proj`、`weight_proj` 三个 Linear 层，综合新增权重约 **0.85B**。为保障效果仍缓存完整 MLA Full KVCache，并新增 Indexer Key Cache（BF16 场景约 4GB/4batch×64K）。

Prefill MLA 计算流选择 **方案三 (MLA Absorb + Sparse Attention)**：计算量增加3倍但 BMM M 轴为128更友好，HBM 访存相对方案二降低几十倍，Prefill/Decode MLA 计算流归一。

## 并行策略 — CP + EP

**Prefill**：Attention 选用 **CP (Context Parallel)** 并行，MoE 沿用 EP。CP 将序列切分到多 rank 均摊计算，采用 zigzag 切分实现负载均衡（首尾对称切片）。O_proj 局部 TP 切分，前后引入 AlltoAll/ReduceScatter。

**Decode**：沿用 Attention DP + MoE EP，O_proj/LM_Head/Embedding 局部 TP（TP 域控制在 HCCS 域内）。

## 融合 Kernel

DSA 计算流分五部分：MLAProlog → IndexerProlog → LI → SFA → MLAEpilog。

- **LI**：Score BatchMatmul + ReLU + ReduceSum + TopK，长序列 TopK 为瓶颈，用其耗时流水掩盖其他操作
- **SFA**：从完整 KVCache 选取 TopK Token + 稀疏 Flash Attention，瓶颈为离散聚合访存
- **MLAProlog/IndexerProlog**：Q/KV LoRA + RoPE + Norm + KVCache 更新，存在 Cube/Vector 并行流水空间

已开源 `lightning_indexer`、`quant_lightning_indexer`、`sparse_flash_attention`、`kv_quant_sparse_flash_attention`。

## 量化策略 — W8A8C16 / W4A8C8

- **MLAProlog**：`q_b_proj` W8A8，其余不量化；KVCache C8（动态存8算16）
- **SFA**：KVCache Int8 存储，BF16 计算
- **IndexerProlog**：`q_b_proj` W8A8；`indexer_q` A8；Indexer Cache C8
- **LI**：BatchMatmul Int8 计算
- **MoE**：路由专家 W8A8/W4A8，共享专家 W8A8
- **MLAEpilog**：`o_proj` W8A8
- **LM_Head**：暂不量化

W8A8C8 对线性层量化数量较少，MLA 只量化 `q_b_proj` 和 `w_o_proj`。超长序列 W8A8C8 精度接近无损，KVCache C8 存8算16获内存收益，LI A8C8 获取计算收益。

## 多流并行优化

MoE 共享专家（DP）与路由专家（EP）的 Gating/Dispatch 无依赖，通过多流并行掩盖共享专家耗时。IndexerProlog 系列 Cube/Vector 子也存在多流并行空间。

## KVCache Offload

使能 W8A8C8 后设备内存紧张，将 MLA Full KVCache 卸载到 Host 内存。Prefill 只申请一层 MLA KVCache，通过多流逐层卸载到 Host；Decode 每层更新 Host KVCache，`GatherSelectionKvCache` 算子根据 LI TopK 位置从 Host 选取 kv token，利用前后 Token TopK 命中率特性复用设备上已有 Cache。

## Benchmark

W8A8C8, Atlas A3, 64卡, MTP3 + perfect eplb：

| Global Batch Size | Seq Length | TPOT (ms) | Throughput (tokens/p/s) |
|-------------------|------------|-----------|--------------------------|
| 256               | 65536      | 19.84     | 202                      |
| 512               | 65536      | 22.78     | 351                      |
| 128               | 131072     | 18.85     | 106                      |
| 512               | 131072     | 25.8      | 310                      |

128K 序列时吞吐达 V3.1 的 450%。KVCache Offload 可使 batch size 翻倍。

## 参考文档

- [DeepSeek-V3.2-Exp 推理原始文档](raw/static/model/cann-recipes-infer/docs/models/deepseek-v3.2-exp/deepseek_v3.2_exp_inference_guide.md)
- [[AscendC融合算子(V3.2-Exp)]] — LI/SFA AscendC 实现
- [[PyPTO融合算子(V3.2-Exp)]] — LI/SFA PyPTO 实现
- [[TileLang融合算子(V3.2-Exp)]] — LI/SFA TileLang 实现
- [[Paged KV Cache]] — KV Cache 管理机制
- [[PD 分离部署]] — Prefill-Decode 分离推理