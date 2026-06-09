---
title: "多模态推理管线"
id: wiki_static_model_modules_mm_inference_pipeline
tags:
  - multimodal
  - inference-pipeline
  - dit-cache
  - blockwise-sparse
  - torchrun
sources:
  - "raw/static/model/cann-recipes-infer/docs/design/mm_inference_design.md lines 1-418"
created: 2026-06-03
updated: 2026-06-03
---

# 多模态推理管线

面向 Wan2.2-I2V、HunyuanVideo、SANA-Video、HunyuanImage-3.0 的统一推理拉起架构。以 `infer.sh` 为入口，通过切换 YAML 选择推理场景；YAML 集中管理模型参数、Dit-Cache 配置、环境变量与启动器参数；支持 `torchrun` 与 `accelerate` 两种启动器。

## 架构概览

```
models/{model_name}/
├── infer.sh                     # 统一入口
├── config/{scenario}.yaml       # 基线配置 + 变体
├── {Python 入口脚本}            # 由 YAML entry_script 指定
├── res/{YYYYMMDD}/{model_name}/ # 日志目录
executor/scripts/mm_function.sh  # 统一拉起函数库
module/dit_cache/cache_method.py # 缓存管理器
module/blockwise_sparse/          # 块稀疏 Attention（仅 HunyuanVideo）
```

## 执行流程

```
bash infer.sh → mm_launch()
  → mm_init_env()          # 计算 RECIPES_ROOT
  → mm_check_launch()      # 校验 YAML 存在
  → mm_validate_yaml()     # 必填键/白名单/枚举值校验
  → mm_parse_yaml()        # 解析公共字段到 shell 变量
  → mm_setup_env()         # NPU 默认 env + YAML env + HCCL + 日志目录
  → mm_generate_cache_config()  # 检测 dit_cache 段，拼参数
  → mm_generate_sparse_config() # 检测 sparse 段，拼参数
  → mm_launch_task()       # 根据 launcher 调用 torchrun 或 accelerate
```

`infer.sh` 仅做三件事：source `mm_function.sh`、导出 `MODEL_DIR`/`YAML`、调用 `mm_launch`。切换场景只需修改 `YAML_FILE_NAME`。

## YAML 配置结构

### 顶层字段

| 字段 | 类型 | 必填 | 默认值 | 作用 |
|------|------|------|--------|------|
| `model_name` | string | 是 | — | 模型标识，影响日志目录命名和 cache 参数名选择 |
| `world_size` | int | 是 | — | NPU 卡数 |
| `master_port` | int | 否 | 29600 | 分布式主进程端口 |
| `entry_script` | string | 是 | — | 相对于模型目录的 Python 入口脚本 |
| `launcher` | string | 否 | `torchrun` | 启动器，取值 `torchrun` 或 `accelerate` |
| `launcher_args` | dict | 否 | `{}` | 启动器额外参数（仅 accelerate 生效，`k: v` → `--k=v`） |
| `env_vars` | dict | 否 | `{}` | 模型特有环境变量，按原样 export |
| `dit_cache` | dict | 否 | 不声明 | Dit-Cache 配置段 |
| `sparse` | dict | 否 | 不声明 | 块稀疏 Attention 配置段（仅 HunyuanVideo） |
| `model_args` | dict | 否 | `{}` | 透传给 entry_script 的命令行参数 |

校验：缺失必填键、未知顶层键、类型错误、枚举值不在集合内 → `[ERROR]` 并退出。

### model_args 透传规则

| YAML 值类型 | 转换规则 | 示例 |
|------------|---------|------|
| 字符串 | `--key value` | `task: "i2v-A14B"` → `--task i2v-A14B` |
| 整数/浮点 | `--key value` | `seed: 42` → `--seed 42` |
| 布尔 true | `--key`（flag） | `dit_fsdp: true` → `--dit_fsdp` |
| 布尔 false | 忽略 | `dit_fsdp: false` → 不添加 |
| 列表 | `--key v1 v2 ...` | `video-size: [720, 1280]` → `--video-size 720 1280` |
| `"False"`/`"True"` | 按字面量透传 | `model.fp32_attention: "False"` → `--model.fp32_attention False` |

### 环境变量优先级

1. NPU 默认值（最低）：`PYTORCH_NPU_ALLOC_CONF`、`TASK_QUEUE_ENABLE=2`、`CPU_AFFINITY_CONF=1`、`TOKENIZERS_PARALLELISM=false`
2. YAML `env_vars` 段：覆盖默认值
3. `MODEL_BASE` 自动派生：从 `model_args.model-base` 取值 export
4. HCCL 硬编码（最高）：`HCCL_IF_IP`、`HCCL_IF_BASE_PORT=23456`、`HCCL_CONNECT_TIMEOUT=1200`、`HCCL_EXEC_TIMEOUT=1200`
5. 用户自行 export：`ASCEND_RT_VISIBLE_DEVICES` 等

## Dit-Cache 集成

YAML `dit_cache` 段是唯一配置源，`mm_function.sh` 将 YAML 路径作为 `--cache-config`（hunyuan-video）或 `--cache_config`（其他模型）传给入口脚本。

| 字段 | 类型 | 必填 | 默认 | 说明 |
|------|------|------|------|------|
| `method` | string | 否 | `NoCache` | `NoCache` / `FBCache` / `TeaCache` / `TaylorSeer` |
| `enable_separate_cfg` | bool | 否 | `true` | CFG 条件/无条件分支各维护独立缓存 |
| `params` | dict | 否 | `{}` | 仅对应 method 的参数生效，部分覆盖默认值 |

### 各方法默认参数

| 方法 | 关键参数 | 说明 |
|------|---------|------|
| FBCache | `rel_l1_thresh=0.05` | L1 差异阈值 |
| TeaCache | `rel_l1_thresh=0.15`, `coefficients`, `warmup=2` | 累积 L1 + 多项式重缩放 |
| TaylorSeer | `n_derivatives=3`, `skip_interval_steps=4`, `warmup=3` | Taylor 展开跳算 |

Dit-Cache 与序列并行正交。多卡 YAML（wan ulysses4、hunyuan sp8）中 Dit-Cache 与多卡路径互不兼容时固定 `NoCache`。

## Blockwise Sparse Attention

仅 HunyuanVideo 支持，基于 `module/blockwise_sparse/` 的块稀疏 Attention（`torch_bsa` 算子）。

- **支持 Ulysses 多卡，不支持 Ring Attention**
- **与 Dit-Cache 互斥**：sparse 启用时会覆盖所有 block forward
- **TopK 策略需离线 profiling**：先跑 `offline_profiling_hyvideo.py` 生成 sparsity 文件；SVG 无需 profiling

```yaml
sparse:
  method: "SVG"              # [no_sparse, TopK, SVG]
  block_size_Q: 128
  block_size_K: 512
  model: "HunyuanVideo"
  params:
    SVG:
      sparse_time_step: "14-49"
      sparsity: 0.8
```

## 关键实现细节

- **PYTHONPATH 注入**：仅在 torchrun/accelerate 子进程中注入 `RECIPES_ROOT`，不影响当前 shell
- **Cache 参数名自动选择**：`model_name` 含 `hunyuan-video` → `--cache-config`（连字符），其他 → `--cache_config`（下划线）
- **YAML 校验**：`mm_validate_yaml` 校验必填键、白名单、类型、枚举值；`_validate_config_keys` 校验缓存配置含六个必备键

## 模型 YAML 清单

| 模型 | YAML | 卡数 | 启动器 | 特性 |
|------|------|------|--------|------|
| Wan2.2-I2V | `14b_single.yaml` | 1 | torchrun | Dit-Cache 可切换 |
| | `14b_cfg2_ulysses4.yaml` | 8 | torchrun | CFG=2 × Ulysses=4, VAE 并行, DiT+T5 FSDP |
| HunyuanVideo | `single.yaml` | 1 | torchrun | Dit-Cache 四种方法可切换 |
| | `single_sparse.yaml` | 1 | torchrun | 块稀疏 SVG/TopK |
| | `sp8.yaml` | 8 | torchrun | Ulysses=8 |
| | `sp8_sparse.yaml` | 8 | torchrun | Ulysses=8 + 块稀疏 |
| SANA-Video | `2b_480p_single.yaml` | 1 | accelerate | mixed_precision=bf16 |
| HunyuanImage-3.0 | `ep8_cfg.yaml` | 16 | torchrun | Attn TP8 + MoE EP8 + CFG 并行 |

## 参考文档

- [多模态生成模型统一推理拉起架构](raw/static/model/cann-recipes-infer/docs/design/mm_inference_design.md)