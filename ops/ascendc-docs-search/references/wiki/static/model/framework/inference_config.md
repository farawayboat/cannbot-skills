---
title: InferenceConfig 配置体系
ID: wiki_static_model_framework_inference_config
tags: [inference-config, yaml, dataclass, parallel-config, scheduler-config]
sources: ["raw/static/model/cann-recipes-infer/docs/common/inference_config_guide.md lines 1-97"]
created: 2026-06-03
updated: 2026-06-03
---

# InferenceConfig 配置体系

`InferenceConfig` 是推理框架统一配置入口，采用结构化 `dataclass` 设计，提供类型安全、嵌套配置管理和自动验证，替代原有 `runner_settings` 字典。主要通过 YAML 文件配置。

## 子配置类结构

### DataConfig（数据配置）

| 参数 | 默认 | 说明 |
|------|------|------|
| `dataset` | "default" | 数据集名称 |
| `dataset_path` | "" | 数据集路径（非"default"时必填） |
| `input_truncated_len` | 256 | 最大输入序列长度 |

### ModelConfig（模型配置）

| 参数 | 默认 | 说明 |
|------|------|------|
| `model_name` | "model" | 模型名称 |
| `model_path` | "" | 模型权重路径 |
| `dtype` | "bfloat16" | 计算数据类型 |
| `exe_mode` | "eager" | 执行模式：eager / ge_graph / npugraph_ex |
| `next_n` | 0 | MTP 投机采样步骤数 |
| `enable_cache_compile` | False | 启用缓存编译 |
| `enable_static_kernel` | False | npugraph_ex 静态 kernel（仅该模式） |
| `enable_weight_nz` | True | 启用权重 NZ 格式 |
| `force_eplb` | False | MoE 强制专家负载均衡 |
| `enable_profiler` | False | 性能分析器 |
| `custom_params` | {} | 模型特有特性字典 |

### ParallelConfig（并行配置）

| 参数 | 默认 | 说明 |
|------|------|------|
| `world_size` | 1 | 总进程数 |
| `attn_tp_size` | 1 | Attention TP 并行数 |
| `embed_tp_size` | 1 | Embedding TP 并行数 |
| `moe_tp_size` | 1 | MoE TP 并行数 |
| `lmhead_tp_size` | 1 | LM Head TP 并行数 |
| `dense_tp_size` | 1 | Dense TP 并行数 |
| `o_proj_tp_size` | 1 | O_proj TP 并行数 |
| `cp_size` | 1 | Context 并行度 |
| `kvp_size` | 1 | KV sequence 并行度 |

推导字段（不支持 YAML 配置）：`attn_dp_size = world_size // attn_tp_size`、`embed_dp_size = world_size // embed_tp_size`、`moe_ep_size = world_size // moe_tp_size`。

### SchedulerConfig（调度配置）

| 参数 | 默认 | 说明 |
|------|------|------|
| `batch_size` | 1 | 全局总 Batch Size |
| `max_new_tokens` | 32 | 最大生成 token 数 |
| `max_prefill_tokens` | 0 | Prefill 单次 token 预算（0 时自动推算） |
| `mem_fraction_static` | 0.85 | 静态内存分配比例 |
| `block_size` | 128 | KV Cache block token 数 |
| `num_reserved_decode_tokens` | 64 | PD decode 端 KV 预留量（准入控制） |

## 日志配置

统一入口 `executor/utils/logging_config.py::setup_logging()`。格式：`YYYY-MM-DD HH:MM:SS.mmm - LEVEL - module:lineno - message`。级别由环境变量 `CANN_RECIPES_LOG_LEVEL` 控制（默认 INFO）。

## 用法示例

```python
import yaml
from executor.core.config import InferenceConfig

with open("config.yaml", "r") as f:
    yaml_data = yaml.safe_load(f)

config = InferenceConfig.from_dict(yaml_data, global_rank=0, local_rank=0)
print(config.model_config.exe_mode)       # "ge_graph"
print(config.parallel_config.attn_tp_size) # 4
print(config.scheduler_config.max_new_tokens) # 128
```

## 参考文档

- [[raw/static/model/cann-recipes-infer/docs/common/inference_config_guide.md]]
- [[wiki/static/model/framework/executor_framework.md]]