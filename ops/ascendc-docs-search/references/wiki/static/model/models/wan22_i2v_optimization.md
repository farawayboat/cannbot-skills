---
title: "Wan2.2-I2V 模型 NPU 推理优化"
ID: wiki_static_model_models_wan22_i2v_optimization
tags: [wan22, i2v, fia, rotary-mul, fbcache, t5]
sources: ["raw/static/model/cann-recipes-infer/docs/models/wan2.2-i2v/wan2.2-i2v_optimization.md"]
created: 2026-06-03
updated: 2026-06-03
---

# Wan2.2-I2V 模型 NPU 推理优化

Wan2.2-I2V 图生视频模型基于 NPU 的推理优化策略。ModelRunner 接入，参考 [[wiki/static/model/framework/executor_framework.md]]。

## NPU 算子适配

### FIA 融合算子

使用 `torch_npu.npu_fused_infer_attention_score` 替代 FlashAttention，支持 `actual_seq_lengths`、`num_key_value_heads`、causal mask 等参数。实现位于 `wan/modules/attention.py` 的 `npu_fused_attention` 函数。

```python
attention_out, _ = torch_npu.npu_fused_infer_attention_score(
    q, k, v,
    actual_seq_lengths=actual_seq_lengths,
    num_heads=N, scale=float(softmax_scale),
    input_layout="BNSD",
    num_key_value_heads=num_key_value_heads,
    pre_tokens=65535, next_tokens=65535 if not causal else 0,
    sparse_mode=0, inner_precise=0,
)
```

### npu_rotary_mul

替换 RoPE 小算子 `(xq * cos + rotate_half(xq) * sin)`，实现位于 `wan/modules/model.py` 的 `rope_apply` 函数：

```python
x_i = torch_npu.npu_rotary_mul(input=x_i, r1=cos, r2=sin, rotary_mode="interleave")
```

### npu_rms_norm

替换 `WanRMSNorm` 小算子实现，一行代码：

```python
return torch_npu.npu_rms_norm(x, self.weight, epsilon=self.eps)[0]
```

### npu_layer_norm_eval

替换 `WanLayerNorm` 和 `FusedLayerNormModulate`：

- `WanLayerNorm`：`torch_npu.npu_layer_norm_eval(x, [dim], weight, bias, eps)`
- `FusedLayerNormModulate`：将 3 个固定 gamma=1/beta=0 的 LN + modulate 融合为 `(x-mean)/var*1+0)*(scale+1)+shift`，单次 `npu_layer_norm_eval` 完成

## VAE 并行

空间并行：沿 H/W 切分图像块分配多 NPU。卷积操作交换边界数据、attention 全局收集 K/V、插值扩展边界后裁剪。实现位于 `wan/vae_patch_parallel.py`。

## CFG 并行

检测 CFG 并行环境时，条件/无条件生成分配到两个进程同时执行，all_gather 互取结果后按引导系数混合。无并行环境则退化为顺序执行两次推理。

## Ring Attention Overlap

异步启动 AllGather 收集其他卡 KV，同时用本地 KV 计算第一个 FA，NPU 计算与网络通信并行执行；AllGather 完成后合并远程 chunks 计算第二个 FA，LSE 合并两次 attention 输出，通信时间隐藏在本地计算中。参考 `module/unified_sp/core.py`。

## Dit-Cache

Step-level 缓存框架，支持 FBCache 和 TeaCache。

### FBCache

比较第一个 Block 输出残差的 L1 差异，小于阈值则跳过当前 step 复用残差。

### TeaCache

利用 Timestep Embedding 估计输出差异，多项式拟合修正缩放偏差，累积差异判断缓存复用。WAN2.2 CFG 串行特点采用 cond/uncond 分开管理的 TeaCache。

配置收敛到 YAML `dit_cache` 段：

```yaml
dit_cache:
  method: "TeaCache"
  enable_separate_cfg: true
  params:
    rel_l1_thresh: 0.1
    coefficients: [733.226126, -401.131952, 67.5869174, -3.149879, 0.0961237896]
    warmup: 2
```

框架位置：`module/dit_cache/cache_method.py`（CacheManager），`wan/cache/cache_block.py`（模型适配）。参考 [[wiki/static/model/modules/mm_inference_pipeline.md]]。

## 参考文档

- [Wan2.2-I2V 优化原文](raw/static/model/cann-recipes-infer/docs/models/wan2.2-i2v/wan2.2-i2v_optimization.md)
- [[wiki/static/model/modules/mm_inference_pipeline.md]] — 多模态推理管线与 Dit-Cache
- [[wiki/static/model/kernels/mhc_fusion_operators.md]] — 融合算子总览
- [[wiki/static/model/framework/paged_kv_cache.md]] — KV Cache 管理