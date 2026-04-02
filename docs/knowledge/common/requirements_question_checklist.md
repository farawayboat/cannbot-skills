# 需求分析提问检查清单（Requirements Question Checklist）

> 本文件由 requirements_analyst Agent 在 Phase 1（ambiguity_detection 模式）加载。
> 每条规则触发一个结构化问题，写入 `questions.json`。

<!-- @keywords: 使用规则, 去重, 严重性, confirmed_facts, critical, high, low, AI补充, questions.json -->
## 使用规则

1. **去重**：每条规则触发前，先检查 `confirmed_facts`（来自 Step 0 用户输入）。如果对应字段已有明确值，跳过该规则。
2. **严重性**：`critical` 问题无法跳过（无默认值时必须回答）；`high` 有合理默认值；`low` 可安全跳过。
3. **AI 补充**：Agent 可追加最多 2 个 `trigger="ai:discovery"` 的额外问题，但不得与本清单已触发的问题重复字段。

---

<!-- @keywords: Always-Ask, 必问规则, dtypes, data_scale, dag_framework, AQ-1, AQ-2, AQ-3, 默认值, 跳过条件 -->
## Always-Ask 规则（除非 Step 0 已回答）

### AQ-1: 数据类型（dtypes）

- **字段**: `dtypes`
- **严重性**: `critical`
- **触发条件**: `confirmed_facts` 中无 `dtypes` 字段，或 Step 0 用户留空
- **问题模板**: "推荐支持 {recommended_dtypes}，是否使用此组合？"
  - `{recommended_dtypes}` 由 Agent 根据算子类型和 hardware_spec.md 推导
- **选项**: ["{recommended_dtypes}（推荐）", "仅 fp16, fp32", "其他（请说明）"]
- **跳过默认值**: 使用推荐组合
- **假设风险**: `low`（推荐组合通常合理，但用户可能有特殊需求）

### AQ-2: 数据规模（data_scale）

- **字段**: `data_scale`
- **严重性**: `high`
- **触发条件**: `confirmed_facts` 中无 `data_scale` 字段，或 Step 0 用户留空
- **问题模板**: "数据规模：关键维度是否总能放入 UB（< {ub_size} bytes），还是可能超出需要分片？"
  - `{ub_size}` 从 hardware_spec.md 获取
- **选项**: ["总能放入 UB（full-load）", "可能超出需要分片（non-full-load）", "不确定"]
- **跳过默认值**: `"non-full-load"`（保守选择，支持分片不影响小数据）
- **假设风险**: `low`（non-full-load 向下兼容 full-load）

### AQ-3: DAG 框架选择（dag_framework）

- **字段**: `dag_framework`
- **严重性**: `high`
- **触发条件**: `target_soc` 包含 `ascend950`，且 `confirmed_facts` 中无 `dag_framework` 字段
- **前提条件**: 仅当 `target_soc` 包含 `ascend950` 时触发。ascend910b 不显示此问题。
- **问题模板**: "是否使用 DAG 框架？DAG 适合简单 elementwise（1-3 个 Vec 操作），纯 regbase 更灵活。"
- **选项**: ["不使用 DAG（推荐，手写 kernel + tiling）", "使用 DAG 框架（ElewiseBaseTiling + OpDag）"]
- **跳过默认值**: `"no_dag"`（保守选择，纯 regbase 更灵活且无 DAG 框架依赖）
- **假设风险**: `low`（纯 regbase 可实现 DAG 的所有功能，只是代码量稍多）

---

<!-- @keywords: Pattern-Triggered, 触发规则, 全局聚合, 反向算子, 近似计算, 归约轴, 广播, 混合精度, 量化, 插值, PT规则 -->
## Pattern-Triggered 规则（按关键词/分类触发）

### PT-1: 全局聚合确认

- **字段**: `global_aggregation`
- **严重性**: `critical`
- **触发关键词**: `norm`, `softmax`, `attention`, `reduce`, `mean`, `variance`, `std`, `layer_norm`, `batch_norm`, `rms_norm`
- **触发条件**: 算子名或描述包含上述关键词
- **问题模板**: "此算子是否需要全局聚合？（例如：先计算均值/方差/总和，再对每个元素操作）"
- **选项**: ["是，需要全局聚合（multi-pass）", "否，逐元素独立计算", "不确定"]
- **跳过默认值**: 无（必须回答）
- **假设风险**: `high`（全局聚合 vs 逐元素决定了完全不同的 tiling 策略和复杂度等级）

### PT-2: 反向算子输入确认

- **字段**: `backward_inputs`
- **严重性**: `high`
- **触发关键词**: `grad`, `backward`, `_grad`
- **触发条件**: 算子名包含上述关键词
- **问题模板**: "反向算子需要哪些输入？（前向输出 y、前向输入 x、还是两者都需要？）"
- **选项**: ["前向输出 y + grad_output", "前向输入 x + grad_output", "y + x + grad_output", "其他"]
- **跳过默认值**: `"y + grad_output"`（最常见模式）
- **假设风险**: `medium`（错误假设导致接口定义错误，下游全部返工）

### PT-3: 近似计算确认

- **字段**: `approximation`
- **严重性**: `high`
- **触发关键词**: `gelu`, `sigmoid`, `erf`, `tanh`, `softplus`
- **附加条件**: `complexity_level <= 1`（简单/融合算子才需确认；复杂算子通常有明确公式）
- **问题模板**: "使用精确公式还是近似计算？近似通常更快但精度略低。"
- **选项**: ["精确公式", "近似计算（推荐，性能更好）", "两者都支持（通过属性切换）"]
- **跳过默认值**: `"approximate"`
- **假设风险**: `medium`（精度敏感场景可能不接受近似）

### PT-4: 归约轴确认

- **字段**: `reduction_axes`
- **严重性**: `critical`
- **触发条件**: `shape_constraint == "reduction"` 或描述中包含 `reduce`, `sum`, `mean`, `max`, `min`, `prod`, `argmax`, `argmin`
- **问题模板**: "沿哪些轴归约？是否保留维度（keepdims）？"
- **选项**: ["最后一个轴（默认）", "指定轴（通过 axis 属性）", "全部轴归约为标量", "其他"]
- **跳过默认值**: `"last_axis"`
- **假设风险**: `high`（轴选择影响 tiling 和 shape 推导逻辑）

### PT-5: 广播支持确认

- **字段**: `broadcast_support`
- **严重性**: `high`
- **触发条件**: 多输入算子（inputs.length >= 2）且 `shape_constraint` 为 `broadcast` 或 `custom`
- **问题模板**: "多个输入 shape 不同时，是否支持广播（broadcasting）？"
- **选项**: ["支持 NumPy 风格广播", "不支持，要求输入 shape 完全一致", "部分支持（请说明）"]
- **跳过默认值**: `"numpy_broadcast"`
- **假设风险**: `medium`（广播增加 tiling 复杂度，但通常是预期行为）

### PT-6: 混合精度确认

- **字段**: `mixed_precision`
- **严重性**: `high`
- **触发关键词**: `quant`, `cast`, `convert`, `mix`, `type`
- **触发条件**: 算子名或描述包含上述关键词
- **问题模板**: "输入和输出的 dtype 可以不同吗？如果是，请说明输入→输出的 dtype 映射。"
- **选项**: ["输入输出 dtype 相同", "输入输出 dtype 可以不同", "其他"]
- **跳过默认值**: `"same_dtype"`
- **假设风险**: `high`（混合精度需要不同的 dtype 配对注册和 tiling 逻辑）

### PT-7: 量化参数确认

- **字段**: `quantization_params`
- **严重性**: `critical`
- **触发关键词**: `quant`, `dequant`, `mxfp`, `fp8`, `fp4`, `int4`, `e4m3`, `e5m2`, `mx_quant`, `dynamic_quant`
- **触发条件**: 算子名或描述包含上述关键词
- **问题模板**: "请确认量化参数：量化格式？目标 dtype？block size？是否有 scale/zero_point 输入？"
- **选项**: ["标准对称量化（scale only）", "非对称量化（scale + zero_point）", "MX 格式量化（需指定 block size）", "其他"]
- **跳过默认值**: 无（必须回答）
- **假设风险**: `critical`（量化参数错误导致计算结果完全错误）

### PT-8: 性能目标确认

- **字段**: `performance_target`
- **严重性**: `low`
- **触发条件**: `complexity_level >= 3`
- **问题模板**: "有性能目标吗？预期最大张量尺寸是多少？"
- **选项**: ["无特殊性能要求", "需要优化（请说明目标）", "已知最大张量尺寸（请说明）"]
- **跳过默认值**: `"no_specific_target"`
- **假设风险**: `low`（性能优化可后续调整）

### PT-9: 异常输入处理确认

- **字段**: `error_handling`
- **严重性**: `high`
- **触发关键词**: `cholesky`, `inverse`, `sqrt`, `div`, `log`, `reciprocal`, `rsqrt`, `asin`, `acos`
- **触发条件**: 算子名或描述包含上述关键词
- **问题模板**: "无效输入（如除零、负数开方、非正定矩阵）时，返回 NaN/Inf 还是报错？"
- **选项**: ["返回 NaN/Inf（IEEE 754 标准行为）", "返回 0（静默处理）", "报错终止"]
- **跳过默认值**: `"nan_inf"`（IEEE 754 标准行为，Ascend 算子惯例）
- **假设风险**: `medium`（大多数情况 NaN 是正确选择，但某些框架期望不同行为）

### PT-10: 插值模式确认

- **字段**: `interpolation_mode`
- **严重性**: `high`
- **触发条件**: `detected_pattern == "interpolation"` 或关键词 `resize`, `upsample`, `interpolate`, `sample`, `grid`
- **问题模板**: "是否需要 align_corners？坐标变换模式是什么？"
- **选项**: ["align_corners=False（PyTorch 默认）", "align_corners=True", "通过属性可配置", "不适用"]
- **跳过默认值**: `"align_corners_false"`
- **假设风险**: `high`（align_corners 影响坐标映射公式，错误选择导致精度偏差）

---

<!-- @keywords: AI补充, ai:discovery, 额外问题, 约束, default_if_skipped, assumption_risk, 歧义检测 -->
## AI 补充规则

Agent 在执行 Phase 1 分析过程中，如果发现本清单未覆盖但确实存在歧义的关键问题，可追加最多 **2 个**额外问题。

**约束**：
- `trigger` 必须设为 `"ai:discovery"`
- 不得与本清单已触发的问题重复 `field`
- 严重性不得设为 `critical`（AI 发现的问题通常有合理默认值）
- 必须提供 `default_if_skipped` 和 `assumption_risk`
