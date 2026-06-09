---
id: wiki_static_model_models_qwen3_moe_sglang_inference
title: Qwen3-MoE sglang推理
created: 2026-06-03
updated: 2026-06-03
tags: [qwen3-moe, sglang, w8a8, msmodelslim, pd-disagg, superkernel, eplb, ge-graph]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/qwen3-moe-sglang/README.md"
---

# Qwen3-MoE sglang推理

Qwen3-235B-A22B 是 2025 年开源的 MoE 大语言模型，本样例基于 sglang 框架完成 NPU 适配优化，支持 Atlas A3 系列产品。

## 环境准备

Docker 镜像：`quay.io/ascend/sglang:v0.5.7-cann8.3.rc2-a3`

## 权重准备

1. 下载 [Qwen3-235B-A22B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-235B-A22B-Instruct-2507/tree/main)
2. W8A8 量化（msmodelslim）：

```bash
cd models/qwen3-moe-sglang/utils/
msmodelslim quant --model_path ${MODEL_PATH} --save_path ${SAVE_PATH} \
    --device npu --model_type Qwen3-235B --config_path qwen3_moe_w8a8.yaml
python drop_offset.py --model_path ${SAVE_PATH}
```

## 代码准备

```bash
git clone https://gitcode.com/cann/cann-recipes-infer.git
git clone https://github.com/sgl-project/sglang.git
cd sglang && git reset --hard 2aec8b6e1b588f025ad5e25e2682a44b41a6cdbd
git am ../cann-recipes-infer/models/qwen3-moe-sglang/patches/*.diff
```

## 部署方式

| 方式 | 脚本 |
|------|------|
| PD 混部 | `infer.sh` |
| PD 分离 | `infer_prefill.sh` + `infer_decode.sh` + `infer_router.sh` |

关键修改点：IPs、IFNAMES、MODEL_PATH、PYTHONPATH（添加 patched sglang 路径）。

## sglang 新增入参

| 入参 | 说明 |
|------|------|
| `--enable-superkernel` | 使能 superkernel 特性 |
| `--perfect-eplb` | 使能专家强制负载均衡 |
| `--enable-cache-compile` | 使能 GE 图模式缓存功能 |

> 修改模型结构或部署方式后需手动删除 `compile_cache/` 目录。

## Benchmark

Atlas A3 32卡，W8A8，superkernel + eplb + GE graph cache：

| 模型 | GBS | dp | tp | ep | TPOT (ms) |
|------|-----|----|----|----|-----------|
| Qwen3-235B-A22B | 256 | 16 | 4 | 64 | 30 |

## Patch 文件说明（9个）

| Patch | 说明 |
|-------|------|
| 0001 | 基础修改：DeepEP 替换、ATB 算子、MTP/GQA 适配、DP+TP bug修复、W8A8 bug修复 |
| 0002 | 专家强制均衡适配 |
| 0004 | 主模型 GE graph 模式 |
| 0005/0006 | MTP 第1投/其他投 GE graph |
| 0008 | PD分离 FIA bug修复 |
| 0009 | superkernel 特性 |

## 参考文档

- [Qwen3-MoE sglang 推理原始文档](raw/static/model/cann-recipes-infer/models/qwen3-moe-sglang/README.md)
- [[SGLang 框架适配]] — sglang NPU 适配
- [[NPU 图模式]] — GE graph 模式与缓存
- [[W8A8 量化]] — msmodelslim 量化
- [[PD 分离部署]] — Prefill-Decode 分离推理
- [[SuperKernel]] — SuperKernel 加速特性