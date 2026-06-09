---
id: wiki_static_model_models_llada2_sglang_inference
title: LLaDA2.x sglang推理
created: 2026-06-03
updated: 2026-06-03
tags: [llada, diffusion-llm, sglang, dllm, joint-threshold, low-confidence]
class: model/models
sources:
  - "raw/static/model/cann-recipes-infer/models/llada2.x-sglang/README.md"
---

# LLaDA2.x sglang推理

LLaDA2.0/2.1 是 2025 年开源的 Diffusion LLM (dLLM) 大语言模型，本样例基于 sglang 框架完成 NPU 适配，支持 Atlas A2 系列产品。

## 环境准备

基于 sglang-npu 官方教程准备环境：
1. 拉取镜像：`docker pull quay.io/ascend/sglang:main-cann8.3.rc2-910b`
2. Clone sglang 并构建 NPU Docker 镜像
3. 创建容器并挂载 NPU 设备与权重路径
4. 卸载容器内官方 sglang 版本后重装 patched 版本

## 权重准备

- [LLaDA2.1-mini](https://huggingface.co/inclusionAI/LLaDA2.1-mini)
- [LLaDA2.0-mini](https://huggingface.co/inclusionAI/LLaDA2.0-mini)

## 代码准备

```bash
git clone https://gitcode.com/cann/cann-recipes-infer.git
git clone https://github.com/sgl-project/sglang.git
cd sglang && git reset --hard 615a02dcd45adf875de698d2ba66b1cbef161aa5
git am ../cann-recipes-infer/models/llada2.x-sglang/patches/*.patch
```

重装 sglang 后即可使用。

## DLLM 算法配置

| 模型 | dllm-algorithm | 说明 |
|------|---------------|------|
| LLaDA2.1 | JointThreshold | 联合阈值决策 |
| LLaDA2.0 | LowConfidence | 低置信度决策 |

推理拉起示例（LLaDA2.1）：

```bash
export SGLANG_NPU_DISABLE_ACL_FORMAT_WEIGHT=1
python -m sglang.launch_server \
    --model-path inclusionAI/LLaDA2.1-mini \
    --device npu --attention-backend ascend \
    --dtype bfloat16 --dllm-algorithm "JointThreshold" \
    --disable-radix-cache --tp 1
```

## gsm8k 精度测试

修改 `test_llada2_mini_ascend.py` 中模型路径与算法参数，执行测试脚本验证精度。

## Patch 文件说明（16个）

| Patch | 说明 |
|-------|------|
| 0001 | DLLM ascend backend 支持，page_size 适配 |
| 0002 | DLLM 入图支持 |
| 0003 | 入图后算子融合及优化 |
| 0004 | 入图模式 benchmark 脚本更新 |
| 0009 | 引入 SGLANG_NPU_DISABLE_ACL_FORMAT_WEIGHT 避免 OOM |
| 0011 | JointThreshold 算法 NPU 加速（LLaDA2.1） |
| 0012 | fuse shared output into moe groupmatmul2 |
| 0013 | cache row idx for fusedMoE |
| 0016 | revert moe gate accuracy to predefined |

## 参考文档

- [LLaDA2.x sglang 推理原始文档](raw/static/model/cann-recipes-infer/models/llada2.x-sglang/README.md)
- [[NPU 图模式]] — GE graph 模式加速
- [[SGLang 框架适配]] — sglang NPU 适配
- [[MoE GroupedMatmul]] — MoE 融合算子