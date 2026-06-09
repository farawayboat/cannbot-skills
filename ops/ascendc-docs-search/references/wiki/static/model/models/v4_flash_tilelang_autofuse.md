---
id: wiki_static_model_models_v4_flash_tilelang_autofuse
title: DeepSeek-V4-Flash TileLang+AutoFuse
created: 2026-06-03
updated: 2026-06-03
tags: [deepseek-v4-flash, tilelang, inductor, autofuse, hc-post, bf16]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/deepseek-v4-flash-tilelang-and-inductorAF/README.md"
---

# DeepSeek-V4-Flash TileLang+AutoFuse

本样例对 DeepSeek-V4-Flash 模型进行 **TileLang-ascend 算子替换** + **inductor + autofuse** 融合编译，展示昇腾 A3 NPU 上的加速效果。采用 BF16 权重，MoE(MP=16) + Attn(MP=4) 混合切分部署。

## 环境准备

Docker 镜像依赖 CANN 社区 nightly 版本：`ds_cann_nightly_aarch_pta2.8_image_v1_1.tar`

> inductor + autofuse 依赖 nightly 版本，所需依赖已打包至镜像。

## hc_post 片段性能收益

| 模式 | 未编译耗时 | 编译后(dynamic=False) | 提升 | 编译后(dynamic=True) | 提升 |
|------|-----------|---------------------|------|---------------------|------|
| hc_post | 30 us | 7.5 us | 4x | 10 us | 3x |

## 权重准备

### BF16 权重转换

```bash
python3 ../deepseek-v4/utils/convert_model.py \
    --input_fp8_hf_path /data/models/deepseek_v4 \
    --output_hf_path /data/models/deepseek_v4_bf16 \
    --quant_type bfloat16
```

### 混合切分（MoE MP=16 + Attn MP=4）

```bash
python3 ./utils/convert.py \
    --hf-ckpt-path=/data/models/deepseek_v4_bf16 \
    --save-path=/data/models/deepseek_v4_bf16_moe16_attn4 \
    --n-expert=256 --model-parallel=16
```

Attn 层参数以 MP=4 切分，MoE 层以 MP=16 切分。

## 运行验证

```bash
torchrun --nproc_per_node=16 generate.py \
    --ckpt-path=/data/models/deepseek_v4_bf16_moe16_attn4 \
    --config=config.json --input-file=./prompts.txt
```

首次启动约 60min（含权重加载、dynamo tracing、inductor 编译与磁盘缓存生成）。

## 整体模型收益

| Step | 未编译 Kernel (不含Hcom) | 编译后 | 提升 |
|------|------------------------|--------|------|
| 2 (无Compressor) | 49.8 ms | 39.5 ms | 20.6% |
| 4 (触发Compressor) | 52.8 ms | 42.0 ms | 20.4% |

## torch.compile 编译策略

对以下部分添加 `@torch.compile`：
- Expert.forward、RMSNorm.forward
- Transformer.hc_head、hc_pre、hc_post

编译范围选择规则：
1. 图结构稳定，不含分支选择、`.item()` 内存同步等断图行为
2. 避免过大范围，防止 Guard 叠加触发重编译
3. 优先选择 Pointwise/Reduce 计算，inductor 融合效果较好

> TileLang 自定义算子封装为 torch.library 自定义算子以减少 dynamo 断图。

## dynamo Bug规避

- `torch.arange` 等需指定 device 参数避免默认设备错误
- tensor unflatten 操作改用 `torch.unflatten` 接口避免 tracing 失败

## 参考文档

- [DeepSeek-V4-Flash TileLang+AutoFuse 原始文档](raw/static/model/cann-recipes-infer/models/deepseek-v4-flash-tilelang-and-inductorAF/README.md)
- [[DeepSeek-V4推理]] — V4 整体推理方案
- [[TileLang融合算子(V4)]] — TileLang-ascend 算子实现
- [[mHC融合算子]] — hc_pre/hc_post 融合详解
- [[inductor autofuse]] — inductor + autofuse 编译后端