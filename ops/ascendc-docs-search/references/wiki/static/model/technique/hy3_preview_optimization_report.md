---
title: "Hy3-preview 优化过程报告"
ID: wiki_static_model_technique_hy3_preview_optimization_report
tags: [hy3-preview, optimization-report, 4-stage, 10x-acceleration, skill-feedback]
sources: ["raw/static/model/cann-recipes-infer/models/hy3_preview/optimization_report.md", "raw/static/model/cann-recipes-infer/models/hy3_preview/progress.md", "raw/static/model/cann-recipes-infer/models/hy3_preview/progress_history.md", "raw/static/model/cann-recipes-infer/models/hy3_preview/baseline/baseline.md"]
created: 2026-06-03
updated: 2026-06-03
---

# Hy3-preview 优化过程报告

Hy3-preview（Tencent Hy Team，295B MoE Transformer）在 Atlas A3 16 die 上的端到端推理优化，历经 4 阶段实现 **10.3x Decode 加速**（293 ms/t → 28.44 ms/t）。

## 模型架构

- MoE Transformer：Dense + Sparse MoE + Shared Expert + GQA
- 80 层（1 Dense + 79 MoE），192 experts，top-8 sigmoid routing
- QK Norm（per-head RMSNorm）、sigmoid router、120K 大词表
- 97.6% 参数在 MoE 专家中，EP 是部署必要条件

## 4 阶段优化历程

### 阶段 1：并行化改造

| 参数 | 值 |
|------|-----|
| attn_tp | 4 |
| dense_tp | 4 |
| moe_ep | 16 |
| embed/lmhead_tp | 4 |

基线：Prefill 2,070 ms，Decode 293 ms/t。

### 阶段 2：KVCache + FA

- 连续缓存 BSH + scatter_update_ + FA v1
- Prefill sparse_mode=3，Decode sparse_mode=0

### 阶段 3：融合算子（P0+P1）

| 算子 | 替换 | 频率 |
|------|------|------|
| `npu_rms_norm` | Python RMSNorm | 321 次/forward |
| `npu_add_rms_norm` | Residual + Norm 分离 | 160 次/forward |
| `npu_swiglu` | `F.silu(gate) * up` | 80+ 次/forward |
| `npu_moe_gating_top_k(norm_type=1)` | sigmoid router 7 ops | 79 次/forward |

Decode 16%↓（246 ms/t）。

### 阶段 4：图模式适配

- ge_graph + MC2 dispatch/combine + GMM
- SuperKernel + compile cache
- Decode 8.0x→**10.3x**（28.44 ms/t）

## 累计性能

| 阶段 | Decode (ms/t) | 累计加速 |
|------|---------------|---------|
| 基线 eager | 293 | 1.0x |
| P0+P1 融合算子 | 246 | 1.19x |
| ge_graph + GMM | 33.3 | 8.8x |
| + compile cache | 31.5 | 9.3x |
| + SuperKernel | 30.8 | 9.5x |
| **最终重编译** | **28.44** | **10.3x** |

## 关键修复

| 问题 | 修复 |
|------|------|
| QKV 权重静默跳过→乱码 | q/k/v_proj → merged_qkv_proj 映射 |
| `dist.broadcast` ranks 4-15 崩溃 | 移除 broadcast |
| GMM 权重副本 OOM | inline transpose view |
| 手动 EP all_to_all graph break | MC2 dispatch/combine |
| SuperKernel 图捕获失败 | 移至 torch.compile 外部 |

## Skill 反馈（5 项）

| 序号 | 描述 |
|------|------|
| S-1 | 阶段推进缺乏自动化归档触发 |
| S-2 | KVCache+FA 与 migrator 阶段职责重叠需明确 |
| S-3 | implementer 自验证指向 fusion skill 形成循环引用 |
| S-4 | `npu_moe_distribute_combine_add_rms_norm` A3 限制可移除 |
| S-5 | `npu_moe_distribute_combine_v2` shared_expert_x 与 SuperKernel 不兼容未记录 |

## 参考文档

- [Hy3-preview 优化文档](https://gitcode.com/cann/cann-recipes-infer/blob/master/docs/models/hy3-preview/)