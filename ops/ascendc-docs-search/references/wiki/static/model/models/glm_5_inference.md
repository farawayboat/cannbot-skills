---
id: wiki_static_model_models_glm_5_inference
title: GLM-5推理
created: 2026-06-03
updated: 2026-06-03
tags: [glm-5, moe, w8a8c16, ep, mtp, eplb]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/glm-5/README.md"
---

# GLM-5推理

GLM-5 是智谱团队发布的最新模型，模型结构与 DeepSeek-V3.2-Exp 保持一致，并行策略与性能优化方案均沿用 DeepSeek-V3.2-Exp 实践。在 Atlas A3 集群上完成适配与优化。

## 环境依赖

| 依赖 | 版本 |
|------|------|
| 硬件 | Atlas A3 系列 |
| 操作系统 | Linux ARM |
| 驱动 | Ascend HDK 25.2.0 |
| Docker 镜像 | cann8.5_pt2.8.0_glm_aarch_image_v0.1.tar |

使用 `npu-smi info` 确认驱动版本是否为 25.2.0。

## 快速启动

### 权重下载

智谱开源了 Bfloat16 与 FP8 两种格式权重：
- [GLM-5 Bfloat16](https://huggingface.co/zai-org/GLM-5)
- [GLM-5 FP8](https://huggingface.co/zai-org/GLM-5-FP8)

### W8A8C16 权重转换

```bash
bash utils/weight_convert.sh \
    --input_fp8_hf_path /data/models/GLM-5-FP8 \
    --output_hf_path /data/models/GLM-5-W8A8 \
    --quant_mode w8a8c16
```

### 推理配置

修改 `set_env.sh` 中 IPs 和 cann_path，修改 YAML 中 `model_path`，修改 `infer.sh` 中 `YAML_FILE_NAME`。

Int8 场景支持范围：Prefill 8-128 卡，Decode 8-128 卡。

```bash
bash infer.sh
```

## Benchmark

Atlas A3，64卡 W8A8 Decode，MTP3 + perfect eplb：

| Quant Mode | GBS | Seq Length | Chips | TPOT (ms) | Throughput (tok/p/s) |
|------------|-----|------------|-------|-----------|---------------------|
| W8A8 | 256 | 65536 | 64 | 22.54 | 177.46 |

> 平均 3 个 draft token 中 accept token 为 1.44 个。

## FAQ

- **HCCL_BUFFSIZE 不足**：配置 `export HCCL_BUFFSIZE=实际需要的大小`，所有 Rank 保持一致
- **自定义算子导入失败**：参考自定义算子指南编译所需算子

## 参考文档

- [GLM-5 推理原始文档](raw/static/model/cann-recipes-infer/models/glm-5/README.md)
- [[DeepSeek-V3.2-Exp推理]] — 并行策略与优化方案参考
- [[W8A8C16 量化]] — 权重量化转换
- [[MTP 执行机制]] — 投机推理加速
- [[PD 分离部署]] — Prefill-Decode 分离推理