---
title: "HSTU 部署指南"
ID: wiki_static_model_models_hstu_deployment_guide
tags: [hstu, deployment, paged, recommendation]
sources: ["raw/static/model/cann-recipes-infer/models/hstu/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# HSTU 部署指南
HSTU（Meta 生成式推荐架构 Actions Speak Louder Than Words）在 Atlas A2 上的 NPU 推理部署。支持单卡/多卡分布式推理。

## 模型信息

| 项目 | 内容 |
|------|------|
| 架构 | HSTU (生成式推荐 GR) |
| 硬件 | Atlas A2 |
| CANN | 8.5.0 |
| Python | 3.11 |

## 环境准备

1. 下载 RecSDK-Torch Docker 画像并拉起容器
2. 容器内安装 CANN 8.5.0 + nnal 加速库
3. 克隆 cann-recipes-infer + recsys-examples (v25.11)
4. 非覆盖复制 recsys-examples 到本项目，git apply hstu_cann.patch

## 依赖安装

- nnal 加速库：下载 `Ascend-cann-nnal_8.5.0` 并安装
- RecSDK 算子库：克隆 RecSDK，下载 json-3.9.1.tar.gz + catlass v1.3.0，修改 concat_2d_jagged 支持多 Jagged Tensor concat
- 设置 `CATLASS_HOME` 环境变量，执行 `build_install_ops.sh A2 ./RecSDK`
- 其他：`pip uninstall torchrec; pip install torchrec==1.1.0 rich einops`

## 推理执行

```bash
# 单卡 eval
python3 ./inference/inference_gr_ranking.py --gin_config_file ... --mode eval --enable_fused_ops all

# 多卡推理（2卡示例）
ASCEND_RT_VISIBLE_DEVICES=0,1 torchrun --nproc-per-node=2 ./inference/inference_gr_ranking.py --embed_tp_size 2 --mode eval --enable_fused_ops all
```

## NPU 优化要点

1. KVCache 多级缓存、onload/offload 适配
2. 高性能融合算子：`hstu_paged`、`in_linear_silu`、`concat_nd_jagged`
3. ACLGraph 使能
4. KV Cache layout 优化，引入 `_npu_reshape_and_cache`
5. 分布式推理（Embedding Table TP 切分）
6. KV Offload 与 dense 层计算并行（通算掩盖）

## 参考文档

- [[wiki/static/model/models/hstu_optimization.md]]