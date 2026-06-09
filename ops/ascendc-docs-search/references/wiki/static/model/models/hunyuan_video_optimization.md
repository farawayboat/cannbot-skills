---
title: "HunyuanVideo 模型 NPU 推理优化"
ID: wiki_static_model_models_hunyuan_video_optimization
tags: [hunyuan-video, fia, rms-norm, rope, ulysses, ring-attention, fbcache, teacache]
sources: ["raw/static/model/cann-recipes-infer/docs/models/hunyuan-video/hunyuan_video_optimization.md"]
created: 2026-06-03
updated: 2026-06-03
---

# HunyuanVideo 模型 NPU 推理优化

HunyuanVideo（腾讯 DiT 架构视频生成模型）基于 Atlas A2/A3 的 NPU 优化。生成 5s 720p 视频（129 帧）序列长度约 119k，attention 占端到端 81%，DiT 占 95%。

## 融合算子适配

### FIA 融合算子

使用 `torch_npu.npu_fused_infer_attention_score` 替代 FlashAttention（`mode=flash`），按序列长度拆分图像/文本部分分别计算再拼接。参考 [[wiki/static/model/kernels/mhc_fusion_operators.md]]。

### RMSNorm 融合

`torch_npu.npu_rms_norm(x, weight, epsilon=eps)[0]` 替代小算子 `x * rsqrt(x.pow(2).mean(-1) + eps)`，一行代码完成归一化+加权。

### RoPE 融合

`torch_npu.npu_rotary_mul(xq, cos, sin, rotary_mode="interleave")` 替代小算子 `(xq * cos + rotate_half(xq) * sin)`。

## 序列并行

将 input(B,S,N,D) 沿 S 维切分到多卡，降低显存、提升 DiT 性能。

### Ulysses SP

非 attn 部分切 S 维；attn 时 AllToAll 交换数据，等价 reshape (B,S/SP,N,D) → (B,S,N/SP,D)，切分从序列长度改为 head num。attn 结束后再次 AllToAll 获完整结果。

### Ring Attention SP

保持本卡 1/SP 的 Q，通过 P2P 循环传递 KV 对，每张卡与其他卡的 KV 计算注意力。

### Ulysses Anything Attention (UAA)

打破标准 Ulysses 头数整除限制：动态填充 `h_pad = world_size - (h % world_size)`，仅最后一 rank 填充，支持任意头数和视频尺寸配置。解除 `H%16%ulysses_degree==0` 约束，通过收集各 rank 实际序列长度实现不一致 S 的 all-to-all。实现位于 `module/unified_sp/uaa.py`。

## Dit-Cache 加速

Step-level 缓存框架，通过阈值比较决定是否跳过完整 step 计算。

### FBCache

比较 DiT 第一个 block 输出的相对 L1 距离，判断是否复用残差。阈值越大跳过越多，精度损失越大。

### TeaCache

使用 Timestep Embedding Modulated Noisy Input 的 L1 距离 + 多项式缩放 `rescale_func = np.poly1d(coefficients)` 判断缓存复用。cond/uncond 分开管理。配置收敛到 YAML `dit_cache` 段，参考 [[wiki/static/model/modules/mm_inference_pipeline.md]]。

### 性能数据（Atlas A3）

单卡：FBCache dit speedup 2.15×，TeaCache 2.09×，TaylorSeer 2.59×；Ulysses8+融合算子+VAE 并行 e2e speedup 7.73×。

## FP8 量化注意力

Per-block 动态量化：Q `group_size=128`，K/V `group_size=256`，FP8 E4M3FN 格式。`torch_npu.npu_dynamic_block_quant` 量化后调用 `npu_fused_infer_attention_score_v2(quant_mode=7)` 内置反量化。当前仅支持 Ulysses SP。

## MXFP8 矩阵量化 (A8W8)

对 DiT Linear 层 MXFP8 量化：per-token 激活量化 + per-group 权重量化（默认 group=32），E8M0 缩放因子。`torch_npu.npu_dynamic_mx_quant` 动态量化，`torch_npu.npu_quant_matmul` 执行量化矩阵乘。跳过 Modulation 层和 1D 权重。

## 块稀疏 Attention

基于 `blitz_sparse_attention` 算子，支持 TopK（需离线 profiling）和 SVG（无需 profiling）两种策略。与 Dit-Cache 互斥，支持单卡和 Ulysses 多卡，不支持 Ring Attention。

### Ulysses + TopK/SVG 联合

复用 Ulysses 通信逻辑、UAA 兼容、稀疏 metadata 多卡适配、Head 级负载均衡。八卡负载均衡异构稀疏耗时从 335s 降至 321s（+4.2%）。YAML `sparse:` 段使能。

## VAE 并行与优化

沿序列切分 latent，补充相邻卡序列信息解决卷积感受野问题。mask 缓存减少重复计算；虚拟内存取消 VAE offload 避免频繁 host-device 搬运。

## 参考文档

- [HunyuanVideo 优化原文](raw/static/model/cann-recipes-infer/docs/models/hunyuan-video/hunyuan_video_optimization.md)
- [[wiki/static/model/modules/mm_inference_pipeline.md]] — 多模态推理管线
- [[wiki/static/model/kernels/mhc_fusion_operators.md]] — 融合算子总览
- [[wiki/static/model/parallelism/r1_prefill_parallel.md]] — 并行策略