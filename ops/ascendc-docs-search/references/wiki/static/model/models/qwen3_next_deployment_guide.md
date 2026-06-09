---
id: wiki_static_model_models_qwen3_next_deployment_guide
title: Qwen3-Next 部署指南
created: 2026-06-03
updated: 2026-06-03
tags: [qwen3-next, deployment, gated-delta-net, cp-tp]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/qwen3-next/README.md"
---

# Qwen3-Next 部署指南

基于 SGLang 开源框架在 Atlas A3 集群部署 Qwen3-Next 模型（混合注意力架构），支持 MTP1、GDN 融合算子、W8A8C8 量化、CP/TP 并行等优化特性。

## 环境准备

### 硬件与软件

| 项目 | 要求 |
|------|------|
| 产品型号 | Atlas A3 系列 |
| SGLang 镜像 | `quay.io/ascend/sglang:main-cann8.3.rc2-a3` |
| CANN（容器内升级） | 8.5.0 |
| torch_npu | 7.3.0 |
| PyTorch | 2.6.0 |

### Docker 构建步骤

1. **拉起 SGLang 容器**：使用 `quay.io/ascend/sglang:main-cann8.3.rc2-a3` 镜像
2. **升级 CANN 至 8.5.0**：清理旧版 CANN，安装 toolkit + A3-ops + NNAL，创建 latest 软连接
3. **安装 torch_npu 7.3.0**
4. **克隆源码**：
   ```bash
   git clone https://gitcode.com/cann/cann-recipes-infer.git
   ```

### Patch 加载与依赖安装

1. 下载 SGLang v0.5.6 源码：
   ```bash
   git clone https://github.com/sgl-project/sglang.git -b v0.5.6
   ```
2. 按顺序加载 5 个 patch 组：
   - **stage1**：基础功能适配 + MoE 多流优化
   - **stage2**：W8A8C8 动态量化
   - **stage3**：GDN + MTP 适配
   - **stage4**：CP 并行
   - **stage5**：rmsnormgated / GDN 大融合算子适配 + 问题修复

   ```bash
   cd sglang
   bash ../cann-recipes-infer/models/qwen3-next/apply_patches.sh
   pip install -e python --no-deps --no-build-isolation
   ```

3. 编译安装 sgl-kernel-npu + Triton-Ascend + 其他依赖

## 权重准备

```bash
# 下载 BF16 权重
modelscope download --model Qwen/Qwen3-Next-80B-A3B-Instruct --local_dir your_bf16_weights

# W8A8 转换（可选）
python python/sglang/srt/utils/convert_model_qwen3_next.py \
  --input_bf16_hf_path your_bf16_weights --output_hf_path your_w8a8_weights

# W8A8C8 转换（可选，需下载 attn_c8_scale 量化参数）
python python/sglang/srt/utils/convert_model_qwen3_next.py \
  --input_bf16_hf_path your_bf16_weights --output_hf_path your_w8a8c8_weights \
  --c8 --quant_param_path your_param_path/attn_c8_scale
```

## 推理执行

### 前置环境配置

修改 `set_env.sh` 中的 `SOCKET_IFNAME`、`MODEL_PATH`、`PYTHONPATH`、`IP_NODE_P0`、`IP_NODE_D0`。

### PD 混部命令

```bash
# infer.sh 主要配置项
--tp 16                           # TP 并行数
--enable-dp-attention --dp-size 8 # DP 并行
--moe-a2a-backend deepep --deepep-mode auto # DeepEP
--cuda-graph-bs 16                # 计算图 batch size
```

### PD 分离部署

分别启动 Prefill + Decode + Router 三类节点：

1. 修改各节点 `set_env.sh` 中 Prefill/Decode 主节点 IP 和 nnodes/node_rank
2. Prefill 节点运行 `infer_prefill.sh`
3. Decode 节点运行 `infer_decode.sh`
4. 启动 Router：
   ```bash
   python3 -m sglang_router.launch_router \
     --decode http://${d0}:30001 --prefill http://${p0}:30001 \
     --pd-disaggregation --mini-lb --host 0.0.0.0 --port 30002
   ```

## 特性使能

| 特性 | 使能方式 |
|------|----------|
| ACLGraph | 服务拉起参数 `--cuda-graph-bs` |
| MoE 多流 | `export ENABLE_NPU_DEEPEP_MOE_MULTI_STREAM=1` |
| GDN 融合算子 | `export ENABLE_ASCENDC_FUSION_GDN="true"` |
| rmsnormgated 融合算子 | `export USE_CUSTOM_NORM_KERNEL="true"` |
| MTP | `export SGLANG_ENABLE_OVERLAP_PLAN_STREAM=1` + `--speculative-algorithm NEXTN` |
| A8W8 量化 | `export DEEP_NORMAL_MODE_USE_INT8_QUANT=1` + `--quantization w8a8_int8` |
| A8W8C8 量化 | A8W8 基础 + `export ASCEND_USE_C8=1` |
| CP 并行 | Prefill 中将 DP 配置替换为 `--cp-size 8` |

## 规格约束

- PD 分离场景 P 和 D 部署策略需相同
- MTP 暂不支持与图模式/C8 同时开启
- MTP 暂不支持 PD 分离场景
- CP 仅支持 PD 分离场景，需 `cp_size < tp_size`，PD 卡数相同
- chunk prefill size ≤ 71680
- GDN 切分头数限制：tp_size ≤ 32

## Benchmark

Atlas A3 16die, A8W8C8 + ACLGraph + MoE 多流 + GDN 融合算子：

| 模型 | dp_size | tp_size | ep_size | max_prompt_length | decode 时延 (ms) |
|------|---------|---------|---------|-------------------|-----------------|
| Qwen3-Next-80B-A3B-Instruct-A8W8C8 | 8 | 2 | 16 | 256k | 20.6 |

## 参考文档

- [[wiki/static/model/models/qwen3_next_optimization.md]] — Qwen3-Next 推理部署优化实践
- [SGLang 开源框架](https://github.com/sgl-project/sglang)