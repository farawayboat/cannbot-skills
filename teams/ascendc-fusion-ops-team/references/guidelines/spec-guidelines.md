# Spec 生成指南

主 agent 生成 spec.json 时的参考指南。输出路径：`output/{op_name}/spec.json`（项目根目录下的 output，不是 team 目录下）。不再作为子 agent dispatch，由 MasterAgent 直接按本指南执行。

## spec.json 字段定义

**⚠ 关键注意事项**：
- 字段名必须为 `op_name`（不是 `name`）
- dtype 值必须使用缩写格式：`fp16`, `fp32`, `bf16`, `uint8`（不是 `float16`, `float32`）
- JSON key 名称和顺序必须严格按照下表

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `op_name` | string | 是 | snake_case 算子名 |
| `class_name` | string | 是 | PascalCase 类名（用于 C++ 代码） |
| `category` | string | 是 | 算子类别（math/activation/conversion 等） |
| `repo` | string | 是 | 目标仓库：官方仓库（ops-math/ops-nn/ops-cv/ops-transformer）或 config.yaml 中 custom_repos 的 key 值 |
| `description` | string | 是 | 算子功能描述（含数学公式） |
| `inputs` | array | 是 | 输入定义列表，每个元素须含 `name`、`param_type`、`description`、`dtype`（该输入支持的 dtype 列表） |
| `outputs` | array | 是 | 输出定义列表，每个元素须含 `name`、`param_type`、`description`、`dtype`（该输出支持的 dtype 列表） |
| `attrs` | array | 是 | 属性列表（可为空数组） |
| `dtypes` | array | 是 | 支持的数据类型列表 |
| `shape_constraint` | string | 是 | shape 约束类型：`elementwise` / `broadcast` / `reduction` / `custom` |
| `reference_operators` | array | 是 | 参考算子名列表（1-3 个），用于参考 ops-* 仓库中的源码结构 |
| `reference_algorithm_cards` | array | 是 | 参考算法卡片列表，对应 `teams/ascendc-fusion-ops-team/references/operator_cards/` 下的卡片名。融合算子必填，非融合算子可为空。 |
| `reference_template_card` | string | 是 | 参考模板卡片名，对应 `teams/ascendc-fusion-ops-team/references/operator_cards/` 下的模板。 |
| `target_soc` | array | 是 | 目标 SoC 列表（如 `["ascend950"]` 或 `["ascend910b"]`） |
| `paradigm` | string | 是 | 编程范式：`"regbase"`（ascend950）或 `"membase"`（ascend910b） |
| `kernel_mode` | string | 是 | Kernel 模式：`"regbase"`（ascend950 纯 regbase）/ `"dag"`（ascend950 DAG 框架）/ `"membase"`（ascend910b） |
| `complexity_level` | int | 是 | 复杂度等级（0-4），参考 operator_classification.md |
| `complexity_type` | string | 是 | 复杂度类型：`simple` / `fusion` / `matrix` / `performance` / `complex_pattern` |
| `multi_pass` | bool | 是 | 是否需要多遍遍历（Level 4 通常为 true） |
| `global_aggregation` | bool | 是 | 是否包含全局聚合操作 |
| `recommended_tiling` | string | 是 | 推荐 Tiling 框架：`manual_elewise`（regbase 手写）/ `ElewiseBaseTiling`（DAG）/ `BroadcastBaseTiling` / `MatmulTiling` / `custom` |
| `recommended_optimization` | array | 是 | 推荐优化策略列表（如 `vectorization`, `double_buffer`, `multi_pass`） |
| `special_notes` | string | 否 | 特殊注意事项 |

## dtype 验证规则

**⚠ dtype 字段必须使用规范名称**：`fp16`, `fp32`, `bf16`, `int8`, `int16`, `int32`, `int64`, `uint8` 等。**禁止**使用 `float16`, `float32`, `bfloat16` 等非规范写法，gate_check 会拒绝。

- **数值计算类**（abs, exp, sin 等）：fp16, fp32, bf16（可选 int8/int16/int32/int64）
- **激活函数类**（relu, gelu 等）：fp16, fp32, bf16
- **整数操作类**（bitwise 等）：int8, int16, int32, int64
- **混合精度**：某些算子输入输出 dtype 可能不同
- **保守选择 dtype**：宁可少选也不多选，后续可以扩展
- 每个 dtype 必须存在于 `hardware_spec.md` 对应目标平台的支持列表中
- 如果 Task prompt 提供了接口定义文件（_def.cpp），spec.json 的 inputs/outputs/attrs 必须与 _def.cpp 完全一致

## reference_operators 选择规则

使用 Grep 工具在 `teams/ascendc-fusion-ops-team/references/operator_catalog.json` 中搜索。

**匹配策略（按优先级）**：
1. **名称匹配**：搜索与用户描述相似的算子名
2. **Tiling 模式匹配**（优先于类别匹配）：
   - 先确定算子的 tiling pattern（elementwise/broadcast/reduction/normalization/loss/index_scatter/interpolation）
   - 在 `operator_catalog.json` 中搜索相同 pattern 的已有算子作为参考
   - 标杆算子一定要包含在 `reference_operators` 中
3. **类别匹配**：确定算子所属类别（math/activation/conversion/...），查看同类算子
4. **模式匹配**：根据输入数量和属性模式找结构相似的算子
   - 一元 elementwise（1 输入 1 输出，无属性）：参考 abs, exp, sqrt
   - 一元带属性（1 输入 1 输出，有标量属性）：参考 leaky_relu, elu
   - 二元 elementwise（2 输入 1 输出）：参考 add, sub, mul
   - 归约操作：参考 reduce_sum_v2, reduce_mean
   - 归一化：参考 rms_norm, layer_norm_v3
   - 损失函数：参考 smooth_l1_loss_v2, mse_loss_v2
   - 索引/散射：参考 gather_elements_v3, scatter_elements
   - 插值/上采样：参考 upsample_nearest3d, resize_bicubic_v2

**按 kernel_mode 推荐参考算子**：
- `kernel_mode == "regbase"`：优先选择纯 regbase 算子（celu_v2, elu, segsum, rms_norm 等）
- `kernel_mode == "dag"`：优先选择 DAG 算子（abs, atan, neg 等）
- `kernel_mode == "membase"`：优先选择 membase 算子

**确保引用的算子在 operator_catalog.json 中存在**。选择 1-3 个最相似的算子，确保至少一个是该 tiling pattern 的标杆算子。

## 融合算子识别规则

如果用户需求涉及将多个已有算子融合为一个新算子：
1. 识别所有组成算子的算法卡片，写入 spec.json 的 `reference_algorithm_cards` 字段
2. 每个卡片名对应 `teams/ascendc-fusion-ops-team/references/operator_cards/` 下的卡片（如 `dynamic_mx_quant`，不是 `DynamicMxQuant`）

## 算子目录匹配逻辑

| repo | 类别 | 说明 |
|------|------|------|
| ops-math | math/, conversion/, random/ | 基础数学、类型转换、随机数 |
| ops-nn | activation/, matmul/, conv/, loss/, index/ | 神经网络相关 |
| ops-cv | image/, objdetect/ | 计算机视觉 |
| ops-transformer | attention/, moe/, posembedding/ | Transformer/LLM |

> 以上映射仅适用于官方仓库（选项 A）。用户选择自定义仓库（选项 B/C）时，`repo` 字段填写 custom_repos 的 key 值，不受类别限制。

## 复杂度分级规则

参考 `teams/ascendc-fusion-ops-team/references/knowledge_cards/operator_classification_common.md` 中的决策树，确定算子的复杂度等级：

| Level | 类型 | 判断依据 |
|-------|------|----------|
| 0 | 简单算子 | 单步计算（1个矢量API） |
| 1 | 融合算子 | 多个连续计算步骤 |
| 2 | 矩阵运算 | Matmul/BatchMatmul |
| 3 | 性能敏感 | 数据量>8K 或需优化 |
| 4 | 复杂模式 | 全局聚合/归一化/注意力 |

在 spec.json 中记录分类结果（`complexity_level`、`complexity_type`、`multi_pass`、`global_aggregation`、`recommended_tiling`、`recommended_optimization`）。

## 目标平台确认

平台决定后续所有设计决策：

| 目标平台 | kernel_mode | Kernel 风格 | 说明 |
|---------|------------|------------|------|
| ascend950（不使用 DAG） | `"regbase"` | `_apt.cpp` + `_regbase.h` | 纯 regbase 手写 kernel + 手写 tiling |
| ascend950（使用 DAG） | `"dag"` | `_apt.cpp` + `_dag.h` | DAG 框架，ElewiseBaseTiling + OpDag |
| ascend910b | `"membase"` | `<op>.cpp` + `<op>.h` | membase 范式 |

如果目标平台未传入，在 spec.json 的 `special_notes` 中标注"目标平台未确认，需用户确认"。

## 命名规范

- `op_name`：全小写 + 下划线（如 `leaky_relu`、`batch_norm`）
- `class_name`：PascalCase（如 `LeakyRelu`、`BatchNorm`）
- 输入/输出 name：小写字母（如 `x`、`y`、`weight`、`bias`）
- 属性 name：小写字母 + 下划线（如 `alpha`、`negative_slope`）

## 验证规则

生成 spec.json 前必须完成以下验证：
1. `reference_operators` 数组非空
2. `target_soc` 已填充
3. 每个 dtype 在 `hardware_spec.md` 中存在（针对目标 SoC）
4. 已在 `operator_catalog.json` 中搜索过至少 2 个不同关键词
5. 已在 operator_catalog.json 中查找同 pattern 的参考算子
6. 如果 Task prompt 提供了接口定义文件（`_def.cpp`）：spec.json 的 inputs/outputs/attrs 必须与 `_def.cpp` 完全一致

## 完整 spec.json 示例

```json
{
  "op_name": "my_op",
  "class_name": "MyOp",
  "category": "math",
  "repo": "ops-math",
  "description": "计算 y = alpha * exp(x) + beta",
  "inputs": [
    {
      "name": "x",
      "param_type": "REQUIRED",
      "description": "输入张量",
      "dtype": ["fp16", "fp32", "bf16"]
    }
  ],
  "outputs": [
    {
      "name": "y",
      "param_type": "REQUIRED",
      "description": "输出张量",
      "dtype": ["fp16", "fp32", "bf16"]
    }
  ],
  "attrs": [
    {
      "name": "alpha",
      "type": "Float",
      "default": 1.0,
      "required": false
    }
  ],
  "dtypes": ["fp16", "fp32", "bf16"],
  "shape_constraint": "elementwise",
  "reference_operators": ["abs", "exp"],
  "reference_algorithm_cards": [],
  "reference_template_card": "elewise_regbase",
  "target_soc": ["ascend950"],
  "paradigm": "regbase",
  "kernel_mode": "regbase",
  "complexity_level": 0,
  "complexity_type": "simple",
  "multi_pass": false,
  "global_aggregation": false,
  "recommended_tiling": "manual_elewise",
  "recommended_optimization": ["vectorization"],
  "special_notes": "BF16 需要提升到 FP32 计算"
}
```

> `repo` 字段也支持自定义仓库的 key 值（如 `"my_ops"`），对应 config.yaml 中 `custom_repos.my_ops.path` 指定的仓库路径。
