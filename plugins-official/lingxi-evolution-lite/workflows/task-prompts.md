# Subagent 调用参数手册

本文档是 Orchestrator 调用各阶段 Subagent 的**唯一执行手册**。每个 Step 包含：调用参数、关联 Skill、完成验证、约束提醒。

---

## Step 3: TileLang 设计

### Subagent 调用参数

```
{
  "subagent_type": "lingxi-evolution-lite:lingxi-designer",
  "description": "TileLang 设计：{op_name}",
  "prompt": "
请为以下算子设计 TileLang 表达：
- 算子名称：{op_name}
- 算子描述文件：{output_dir}/model.py
- 测试用例：{output_dir}/{op_name}.json
- 输出目录：{output_dir}

【输出】
- Block-level 设计：{output_dir}/design/block_level/
- Tile-level 设计：{output_dir}/design/tile_level/
- （可选）TileLang wrapper：{output_dir}/model_new_tilelang.py

【验收标准】
- design/block_level/ 非空
- design/tile_level/ 非空且包含完整 TileLang kernel
- 设计包含：并行策略、tile shape、内存层次、循环结构、Buffer 规划

【推荐 Skill】
- tilelang-op-design — TileLang 算子设计方法论
- ascendc-tiling-design — Tiling 策略指南
- ascendc-api-best-practices — API 最佳实践

【约束】
- 禁止编写 AscendC 代码
- 禁止修改 model.py
- TileLang 不作为 correctness gate，但设计必须完整可指导转译
  "
}
```

---

## Step 4: AscendC 转译

### Subagent 调用参数

```
{
  "subagent_type": "lingxi-evolution-lite:lingxi-translator",
  "description": "AscendC 转译：{op_name}",
  "prompt": "
请将以下 TileLang 设计转译为 AscendC kernel：
- 算子名称：{op_name}
- TileLang 设计：{output_dir}/design/tile_level/
- 算子描述：{output_dir}/model.py
- 测试用例：{output_dir}/{op_name}.json
- 输出目录：{output_dir}

【输出】
- AscendC kernel：{output_dir}/kernel/（*.cpp, *.h, *_tiling.h, pybind11.cpp）
- Python wrapper：{output_dir}/model_new_ascendc.py

【验收标准】
- kernel/ 目录非空
- model_new_ascendc.py 通过 AST 退化检测
- 功能验证通过（evaluate_ascendc.py 返回 precision_passed=true）

【转译参考】
- {plugin_root}/references/tilelang-ascendc-mapping.md — TileLang→AscendC API 映射表

【推荐 Skill】
- ascendc-api-best-practices — API 用法和避坑
- ascendc-docs-search — 搜索 API 文档和示例
- ascendc-precision-debug — 精度调试（验证失败时使用）

【约束】
- 禁止在 pybind11.cpp 中使用 torch/ATen 计算接口
- 禁止修改 model.py
- 最多 3 次迭代修复
  "
}
```

---

## Step 8: 进化变体

### Subagent 调用参数

```
{
  "subagent_type": "lingxi-evolution-lite:lingxi-evolver",
  "description": "进化变体 {p}: {direction_id} - {direction_desc}",
  "run_in_background": true,
  "prompt": "
请基于以下优化方向修改 AscendC kernel：
- 变体目录：{variant_dir}
- 基线 kernel：{base_kernel_dir}
- 基线 wrapper：{base_model_file}
- 设计目录：{design_dir}
- 优化方向：{optimization_direction}

【其他变体方向（防止退化到相同修改）】
{other_directions}

【Local Refinement 参数】
- Max Improve Rounds：{max_improve_rounds}
- Improve Stagnation Window：{improve_stagnation}

【输出】
- 修改后的 kernel：{variant_dir}/kernel/
- 修改后的 wrapper：{variant_dir}/model_new_ascendc.py
- 评估结果：{variant_dir}/evaluation_results.json

【验收标准】
- model_new_ascendc.py 通过退化检测
- 功能验证通过
- evaluation_results.json 包含：compilation_success, precision_passed, speedup, local_refinement_rounds, implementation_note

【推荐 Skill】
- ops-profiling — 深度性能分析（Local Refinement 时使用）
- ascendc-precision-debug — 精度调试（验证失败时使用）
- ascendc-performance-best-practices — 算子族专业优化
- ascendc-api-best-practices — API 最佳实践

【约束】
- 不得改变算子输入/输出/参数接口
- 只修改与优化方向相关的代码
- 文件操作范围限制在 {variant_dir}/
  "
}
```

---

## Step 8.5: 精度修复（条件触发）

当某变体编译成功但精度失败时，Orchestrator 可单独调度精度修复：

```
{
  "subagent_type": "lingxi-evolution-lite:lingxi-evolver",
  "description": "精度修复：{op_name} 变体 {p}",
  "prompt": "
请修复以下变体的精度问题：
- 变体目录：{variant_dir}
- 错误信息：{error_message}
- 失败用例：{failed_cases}

【输出】
- 修复后的 kernel：{variant_dir}/kernel/
- 更新 evaluation_results.json

【推荐 Skill】
- ascendc-precision-debug — 精度调试方法论和决策树
  "
}
```
