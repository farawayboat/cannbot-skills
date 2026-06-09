---
title: "NPU 推理优化总览"
ID: wiki_static_model_models_infer_optimization_overview
tags: [overview, cann-recipes-infer, models, framework, operators, parallelism, quantization, skill-routing]
sources: ["raw/static/model/cann-recipes-infer/AGENTS.md"]
created: 2026-06-03
updated: 2026-06-03
---

# NPU 推理优化总览

cann-recipes-infer 是基于 CANN 平台的 LLM/多模态模型离线推理优化样例库，面向昇腾 Atlas A2/A3/A5 硬件。支持 TP/EP/DP 并行策略组合，提供 `ge_graph` 和 `eager` 两种执行模式。核心特性：多流并行、融合算子、FBCache/TeaCache 加速、W8A8/W4A16/W8A8C8 量化。

## 代码库结构

```
executor/       # 执行器框架：ModelRunner、模型加载、推理脚本
models/         # 各模型实现（modeling_*.py, runner_*.py, config/）
module/         # 共享基础模块：Linear、MoE GMM、量化、序列并行
ops/            # 自定义算子：AscendC、PyPTO、TileLang
accelerator/    # 加速组件
docs/           # 设计文档、模型文档
dataset/        # 数据集和默认 prompt
contrib/        # 社区贡献模型
scripts/        # 工具脚本
```

## 参考模型速查

两种流程：**统一流程**（推荐）与 **ModelRunner**（逐渐废弃）。

| 流程 | 类别 | 模型 | Wiki 页 |
|------|------|------|---------|
| 统一流程 | Dense LLM | `gpt_oss` | [[wiki/static/model/models/gpt_oss_optimization.md]] |
| | MoE LLM | `deepseek_r1`, `qwen3_moe` | — |
| ModelRunner | LLM | `deepseek-v3.2-exp`, `deepseek-v4` | — |
| | 长序列 LLM | `kimi-k2-thinking`, `longcat-flash` | — |
| | 视频生成 | `hunyuan-video` | [[wiki/static/model/models/hunyuan_video_optimization.md]] |
| | 视频生成 | `wan2.2-i2v` | [[wiki/static/model/models/wan22_i2v_optimization.md]] |
| | 视频生成 | `sana-video` | [[wiki/static/model/models/sana_video_optimization.md]] |
| | 图像生成 | `hunyuan-image-3.0` | [[wiki/static/model/models/hunyuan_image_optimization.md]] |
| | 推荐/其他 | `hstu` | [[wiki/static/model/models/hstu_optimization.md]] |

## 硬件平台映射

| Atlas 系列 | Chip Name | 单卡 HBM |
|-----------|---------|----------|
| Atlas A2 | Ascend 910B* | 32/64 GB |
| Atlas A3 | Ascend 910_93* | 64 GB |
| Atlas A5 | Ascend 950* | — |

## 推荐环境

CANN 9.0.0 + PyTorch 2.8.0 + torch_npu 2.8.0 + transformers 5.0.0

## 常用命令

```bash
source /usr/local/Ascend/ascend-toolkit/latest/bin/setenv.bash
pip3 install -r models/{model_name}/requirements.txt
cd models/{model_name} && bash infer.sh

bash utils/weight_convert.sh --input_fp8_hf_path /path/to/origin \
    --output_hf_path /path/to/output --quant_mode w8a8

bash executor/scripts/test_all_case.sh
```

性能分析：YAML `enable_profiler: True`，结果在 `prof/` 目录。多机：修改 `executor/scripts/set_env.sh` 中 IPs 和 cann_path。

## Skill 路由

| 场景 | Skill |
|------|-------|
| 模型部署基线 | model-infer-migrator |
| 端到端模型优化 | model-infer-optimize |
| KVCache 静态化/FA 替换 | model-infer-kvcache |
| 融合算子分析与替换 | model-infer-fusion |
| 图模式适配 | model-infer-graph-mode |
| KVCache/FA 精度问题 | model-infer-precision-debug |
| 并行策略分析 | model-infer-parallel-analysis |
| 并行策略实施 | model-infer-parallel-impl |
| NPU 运行时错误诊断 | model-infer-runtime-debug |

## 行为约束

- **先理解再行动**：读懂当前实现和架构再修改
- **调用而非重建**：需要 skill 覆盖的工作流按步骤执行
- **事实性信息不推断**：硬件型号、显存、路径等必须从已知获取方式确认
- **证据优先**：所有判断必须有代码库/文档的明确证据
- **工作目录规范**：运行推理必须 `cd models/{model_name}/`

## OOM 缓解优先级

减 batch_size → enable_prefill_multi_cycle → moe_chunk_max_len → kvp_size → 更高压缩量化

## 参考文档

- [cann-recipes-infer AGENTS.md](raw/static/model/cann-recipes-infer/AGENTS.md)
- [[wiki/static/model/framework/executor_framework.md]] — Executor 框架
- [[wiki/static/model/framework/paged_kv_cache.md]] — Paged KV Cache
- [[wiki/static/model/framework/npu_graph_mode.md]] — 图模式
- [[wiki/static/model/kernels/mhc_fusion_operators.md]] — 融合算子
- [[wiki/static/model/parallelism/r1_prefill_parallel.md]] — 并行策略
- [[wiki/static/model/modules/mm_inference_pipeline.md]] — 多模态推理管线