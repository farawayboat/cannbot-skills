---
title: "Hunyuan-Image-3.0 部署指南"
ID: wiki_static_model_models_hunyuan_image_deployment_guide
tags: [hunyuan-image, deployment, tp-ep, graph-compile]
sources: ["raw/static/model/cann-recipes-infer/models/hunyuan-image-3.0/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# Hunyuan-Image-3.0 部署指南

HunyuanImage-3.0（腾讯原生多模态模型）文生图功能在 Atlas A2/A3 上的 NPU 推理部署。支持 Attn TP + MoE EP + CFG 并行 + VAE 并行，最少 4 卡运行，预置 16 卡 EP8 配置。

## 环境准备

| 项目 | 要求 |
|------|------|
| CANN | 9.0.0-beta.1 |
| PyTorch / torch_npu | 2.7.1 / v7.3.1-pytorch2.7.1 |
| Python | 3.11 |
| transformers | ≤5.2.0（5.3.0 有精度问题） |

安装流程：克隆 cann-recipes-infer + HunyuanImage-3.0 → 非覆盖复制 → `pip install -r requirements.txt` → `source set_env.sh`。

## 权重准备与转换

下载 HunyuanImage-3.0 权重到 `ckpts/`，使用 `convert_model.py` 切分：

```bash
python convert_model.py \
    --model-path ../ckpts/HunyuanImage-3.0 \
    --output-path ../ckpts/weight_ep8 \
    --tp-attn 8 --tp-moe 1 --ep 8 --max-shard-size 5.0
```

并行度约束：MoE 的 TP 与 EP 只选其一；Attention TP 与 MoE 并行度一致。

## 推理配置

预置 `ep8_cfg.yaml`（16 卡）：Attn TP8 + MoE EP8 + CFG 并行 + VAE 并行。

YAML 关键字段：

```yaml
env_vars:
  CFG_PARALLEL: "1"
  USE_VAE_PARALLEL: "1"
  CPU_AFFINITY_CONF: "2"
model_args:
  model-id: "./ckpts/weight_ep8"
  attn-impl: "npu"
  moe-impl: "npu_grouped_matmul"
  moe-ep: true
  diff-infer-steps: 50
  image-size: "1024x1024"
```

NPU 扩展参数：`--attn-impl` 新增 `npu`；`--moe-impl` 新增 `npu_grouped_matmul`；`--moe-tp` / `--moe-ep` 互斥。

CFG_PARALLEL 使 `world_size` 翻倍；USE_VAE_PARALLEL 提升推理性能；CPU_AFFINITY_CONF=2 开启自动绑核。

## 性能数据

| 环境 | Attn | MoE | CFG Parallel | VAE Parallel | E2E |
|------|------|-----|-------------|-------------|-----|
| A3 | TP8 | TP8 | enable | enable | 10.3s |
| A3 | TP8 | EP8 | enable | enable | 9.9s |

## 性能分析

修改 `adaptor_patches/hunyuan_image_e_pipeline.py` 中 `enable_prof = True` 启用 profiling（需 `generate_image()` 调用 ≥2 次）。

## 参考文档

- [[wiki/static/model/models/hunyuan_image_optimization.md]]
- [HunyuanImage-3.0 开源仓库](https://github.com/Tencent-Hunyuan/HunyuanImage-3.0)
- [CANN 安装文档](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/900beta1/softwareinst/instg/instg_0000.html)