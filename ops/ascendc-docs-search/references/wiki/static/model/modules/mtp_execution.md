---
title: "MTP 执行机制"
id: wiki_static_model_modules_mtp_execution
tags:
  - mtp
  - speculative-decoding
  - mtp-worker
  - mtp-info
sources:
  - "raw/static/model/cann-recipes-infer/docs/design/mtp_design.md lines 1-247"
  - "raw/static/model/cann-recipes-infer/docs/common/mtp_model_guide.md lines 1-281"
created: 2026-06-03
updated: 2026-06-03
---

# MTP 执行机制

MTP (Multi-Token Prediction) 是一种推测解码（speculative decoding）技术，使用小型 draft model 预测多个 token，再由主模型验证，从而加速 decode 阶段推理。

## Prefill-Decode 流程

**Prefill 阶段：** 主模型先执行 Prefill 处理输入 prompt 并生成第一个 token → MTP 模型使用主模型输出执行 Prefill。

**Decode 阶段：** 主模型执行 Decode 生成候选 token → 验证 MTP 预测的 `spec_tokens` 与主模型 token，得到 `accepted_num` → MTP 模型循环 `next_n` 次 Decode，每次根据 `accepted_num` 更新输入并累积新推测 token。

## MTPInfo 数据类

`MTPInfo` 封装 MTP 推测解码的状态信息，管理 draft 模型与主模型之间的工作流：

| 变量 | 类型 | 说明 |
|------|------|------|
| `is_prefill` | `Optional[bool]` | 当前阶段是否为 prefill |
| `spec_tokens` | `Optional[torch.Tensor]` | 累积的推测 token 序列，供主模型验证 |
| `accepted_num` | `Optional[torch.Tensor]` | 当前迭代中每个样本接受的 token 数量 |

数据流：per-request MTP data → collect → MTPInfo batch → propagate → model execution → scatter → per-request update。

## MTPWorker 类

`MTPWorker` 负责执行 MTP 模型推理，核心成员与方法：

**配置成员：** `infer_config`、`next_n`（推测 token 数）、`exe_mode`、`prefill_mini_batch`、`batch_size_per_dp_rank`

**模型组件：** `device`（NPU 设备）、`mtp_model_worker`（MTP ModelWorker 实例）

| 方法 | 说明 |
|------|------|
| `share_weights_from_main_model` | 从主模型共享 `lm_head` 和 `embed_tokens` |
| `_pad_seq_len_to_size` | 静态方法，沿 dim=1 填充/截断 tensor |
| `get_main_model_inputs` | 拼接 input_ids 和 spec_tokens，回退 kv_len 到接受前缀位置；兼容 `mtp_infos is None`（零填充 spec_tokens + CPU→device 迁移） |
| `get_mtp_model_inputs` | Prefill 拼接 input_ids 与接受 token、存储 prev_hidden_states、添加 cycle_idx；Decode 使用主模型位置信息和 forward_metadata |
| `mtp_model_output_postprocess` | Prefill 跳过 decode 推进 kv_len、更新 is_prefill；Decode 基于 accepted_num 更新状态、在 spec_tokens 累积推测 token |
| `get_next_mtp_model_inputs` | 更新 kv_len/position_ids，scatter 最后推测 token 到 input_ids，重塑 prev_hidden_states |
| `inference` | 主入口：prefill 循环 1 次、decode 循环 next_n 次；每步获取输入→推理→后处理 |

**权重共享：** MTP 模型缺少 `lm_head` / `embed_tokens` 时，由 `share_weights_from_main_model` 从主模型复用。

## 性能指标

| 指标 | 公式 | 含义 |
|------|------|------|
| avg_accept_rate | `total_accept_tokens / total_spec_tokens` | MTP 预测准确度 |
| avg_accept_length | `total_accept_tokens / spec_num_forward_ct + 1` | 每次 decode 实际产出 token 数 |
| avg_equivalent_time | `avg_decode_time / avg_accept_length` | 每有效 token 平均耗时 |

## 模型适配指南

参见 [[wiki/static/model/framework/executor_framework.md]] 中 MTP 模型加载流程。

### 核心类结构（以 DeepSeek-R1 为例）

- **DeepseekV3ModelMTPLayer**：MTP 层容器，继承 `DeepseekV3Model`
  - `embed_tokens = None`（复用主模型）
  - `mtp_start_layer_idx = config.num_hidden_layers`
  - `layers`：Key 为 `"num_hidden_layers + i"`，Value 为 `DeepseekV3DecoderLayer`，数量 = `config.num_nextn_predict_layers`
  - forward 根据 `mtp_layer_idx` 选择并执行指定 MTP decoder 层

- **DeepseekV3ModelMTP**：MTP 模型主类，继承 `DeepseekV3ForCausalLM`
  - `is_mtp = True`、`model = DeepseekV3ModelMTPLayer`、`lm_head = None`
  - MTP 独有组件：`shared_head_norm`（共享头归一化）、`enorm` / `hnorm`（当前帧/上一帧归一化）、`eh_proj`（特征融合 `[h_t, h_{t-1}] → h`）

### 推理流程

```
embed_tokens → enorm(enorm) + hnorm(prev_hidden_states)
→ concat + eh_proj 融合 → rotary_emb 位置编码
→ MTP decoder 层逐层计算 → shared_head_norm → forward_lm_head 输出 logits
```

### 三步适配

1. **定义 MTP 类**：在 `models/{model}/modeling_*.py` 中定义 MTPLayer 和 ModelMTP 类
2. **注册模型**：在 `executor/core/entrypoints/support_models.py` 的 `model_dict` 中添加 `(主模型类, MTP类, Config类)` 三元组
3. **启用配置**：YAML 中设置 `model_config.next_n > 0`，框架自动加载 MTP 模型并共享权重

### 独有权重映射

| checkpoint 名 | 模型参数名 | 说明 |
|---------------|-----------|------|
| `shared_head.norm` | `shared_head_norm` | 共享头归一化 |
| `enorm` | `enorm` | e 分支归一化 |
| `hnorm` | `hnorm` | h 分支归一化 |
| `eh_proj` | `eh_proj` | 特征融合投影 |

> MTP 层索引从 `num_hidden_layers` 开始；`embed_tokens.weight` 和 `lm_head.weight` 可不加载（复用主模型）。

## 参考文档

- [MTP 执行机制设计文档](raw/static/model/cann-recipes-infer/docs/design/mtp_design.md)
- [MTP 模型适配指南](raw/static/model/cann-recipes-infer/docs/common/mtp_model_guide.md)