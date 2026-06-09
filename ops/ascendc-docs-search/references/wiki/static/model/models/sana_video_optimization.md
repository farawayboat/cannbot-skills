---
title: "SANA-Video 模型 NPU 推理优化"
ID: wiki_static_model_models_sana_video_optimization
tags: [sana-video, conv2d, matmul, rms-norm, fia]
sources: ["raw/static/model/cann-recipes-infer/docs/models/sana-video/SANA-Video_optimization.md"]
created: 2026-06-03
updated: 2026-06-03
---

# SANA-Video 模型 NPU 推理优化

SANA-Video 模型基于 NPU 的推理优化策略。优化逻辑位于 `models/sana-video/patches/npu_patches.py`。accelerate 启动器接入，参考 [[wiki/static/model/modules/mm_inference_pipeline.md]]。

## 1×1 Conv2d → Matmul 优化

`patch_conv1x1_matmul()` 对 `ConvLayer.forward` 加入判断：当 `kernel_size == (1, 1)` 时，将 conv2d 转换为矩阵乘法：

```python
x_trans = x.view(B, Ci, -1).permute(0, 2, 1)
kernel_trans = self.conv.weight.view(Co, Ci)
x = x_trans @ kernel_trans.T  # matmul 替代 conv2d
```

1×1 conv2d 在 NPU 上 matmul 执行效率更高，避免 conv 算子的额外开销。

## 时序 Conv2d HW 轴调换优化

`patch_temporal_conv_swap()` 对 `GLUMBConvTemp` 增加 `t_conv_swap`：

- 新增 `nn.Conv2d(out_feature, out_feature, kernel_size=(1, t_kernel_size))`
- forward 中 reshape 为 `(batch, time, channels, height*width)` 后 `permute(0, 2, 1, 3)`
- 调用 `t_conv_swap(x_reshaped.transpose(-1, -2)).transpose(-1, -2)` 实现 HW 轴交换
- 加载模型后同步交换权重：`block.mlp.t_conv_swap.weight = block.mlp.t_conv.weight.permute(0, 1, 3, 2)`

NPU 上沿 HW 维的时序 conv2d 效率偏低，调换轴后可利用更高效的计算路径。

## npu_rms_norm 适配

`patch_rms_norm()` 替换原始 RMSNorm 小算子：

```python
def forward(self, x):
    if _npu_available:
        return torch_npu.npu_rms_norm(x, self.weight, epsilon=self.eps)[0]
    return original_forward(self, x)
```

参考 [[wiki/static/model/kernels/mhc_fusion_operators.md]]。

## npu_rotary_mul 适配

`patch_rotary_mul()` 替换原始 RoPE 小算子：

```python
cos = freqs.real.unsqueeze(-1).expand(-1, -1, -1, -1, 2).flatten(-2)
sin = freqs.imag.unsqueeze(-1).expand(-1, -1, -1, -1, 2).flatten(-2)
x_out = torch_npu.npu_rotary_mul(hidden_states.permute(0, 1, 3, 2), cos, sin, "interleave")
return x_out.permute(0, 1, 3, 2)
```

小算子使用 `view_as_complex` + 复数乘法 + `view_as_real`，融合算子直接完成旋转位置编码计算。

## npu_fusion_attention 适配

`patch_fusion_attention()` 替换 `F.scaled_dot_product_attention`：

```python
bool_mask = None if mask is None else mask < -1000
x = torch_npu.npu_fusion_attention(
    q, k, v, q.shape[1],
    input_layout="BNSD", atten_mask=bool_mask,
    scale=1.0 / math.sqrt(q.shape[-1]),
    pre_tockens=2147483647, next_tockens=2147483647,
    keep_prob=1,
)[0]
```

2D mask 先转换为 bool atten_mask，非 causal 场景（`keep_prob=1`）。

## 参考文档

- [SANA-Video 优化原文](raw/static/model/cann-recipes-infer/docs/models/sana-video/SANA-Video_optimization.md)
- [[wiki/static/model/modules/mm_inference_pipeline.md]] — 多模态推理管线
- [[wiki/static/model/kernels/mhc_fusion_operators.md]] — 融合算子总览