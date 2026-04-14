---
name: ascend-pytorch-max-autotune
description: "max-autotune（Ascend IR）模式使用指南。将 PyTorch FX 计算图转换为昇腾中间表示（Ascend IR），通过 GE（Graph Engine）实现编译和执行。涵盖 CompilerConfig 配置、GE 图编译优化、算子融合、动态 shape 分档、Dynamo 导图、编译缓存、多流并行、Converter 开发、自定义算子入图、性能优化、调试定位等。关键词：max-autotune、Ascend IR、GE、图引擎、Converter、ge_config、dynamo_export、register_fx_node_ge_converter。"
---

# max-autotune 模式（Ascend IR）

## 模式概述

max-autotune 模式将 PyTorch FX 计算图转换为昇腾中间表示（Ascend IR），通过 GE（Graph Engine）实现计算图的编译和执行。此模式为 TorchAir 默认模式，功能最丰富，支持 GE 级别的算子融合和优化。

## 核心规则

1. **先读文档再生成代码**：根据用户需求从映射表找到对应文档，获取文档内容后再生成代码。不要凭记忆编造参数或 API。
2. **最小化配置**：只设置用户需要的选项，其余保持默认。
3. **标注来源**：生成代码后告知用户参考了哪个文档。

## 文档获取方式

按优先级获取文档内容（优先保证最新）：

1. **git sparse clone 拉取最新文档**（首选，确保最新）：
   ```
   git clone --depth 1 --filter=blob:none --sparse https://gitcode.com/Ascend/torchair.git ~/.cache/torchair-docs
   cd ~/.cache/torchair-docs && git sparse-checkout set docs/zh
   read_file("~/.cache/torchair-docs/<文档路径>")
   ```

2. **本地缓存读取**（网络失败或需要快速响应时）：
   ```
   read_file("~/.cache/torchair-docs/<文档路径>")
   ```

3. **当前 workspace 读取**（仅当 workspace 是 torchair 仓库时）：
   ```
   read_file("<文档路径>")
   ```

文档目录：`https://gitcode.com/Ascend/torchair/tree/master/docs/zh`

## 文档映射表

### 模式配置与总览

| 场景 | 文档路径 |
|------|---------|
| GE 图模式概述 | `docs/zh/ascend_ir/ascend_ir.md` |
| 快速上手 | `docs/zh/ascend_ir/quick_start.md` |
| 功能列表 | `docs/zh/ascend_ir/features/features.md` |

### 基础功能

| 功能 | 文档路径 | 配置项 |
|------|---------|--------|
| 集合通信入图 | `docs/zh/ascend_ir/features/basic/communication_graph.md` | — |
| FX 图算子融合 Pass | `docs/zh/ascend_ir/features/basic/pattern_fusion_pass.md` | — |
| 自定义 FX 图 Pass | `docs/zh/ascend_ir/features/basic/post_grad_custom_pass.md` | — |
| 冗余 NoOp 算子消除 | `docs/zh/ascend_ir/features/basic/remove_noop_ops.md` | — |
| run-eagerly | `docs/zh/ascend_ir/features/basic/run_eagerly.md` | — |
| Python 层日志 | `docs/zh/ascend_ir/features/basic/python_log_print.md` | — |
| C++ 层日志 | `docs/zh/ascend_ir/features/basic/cplus_log_print.md` | — |
| 图结构 dump | `docs/zh/ascend_ir/features/basic/graph_dump.md` | — |
| 算子输入输出 dump（Eager） | `docs/zh/ascend_ir/features/basic/data_dump_eager.md` | — |
| Debug 信息保存 | `docs/zh/ascend_ir/features/basic/debug_save.md` | — |

### 高级功能

| 功能 | 文档路径 | 配置项 |
|------|---------|--------|
| Dynamo 导图（离线） | `docs/zh/ascend_ir/features/advanced/dynamo_export.md` | `config.export` |
| 模型编译缓存 | `docs/zh/ascend_ir/features/advanced/compile_cache.md` | `config.experimental_config` |
| 图内 Tensor 打印 | `docs/zh/ascend_ir/features/advanced/tensor_print.md` | `torchair.ops.npu_print` |
| 图内多流表达 | `docs/zh/ascend_ir/features/advanced/multi_stream.md` | scope API |
| 算子 Converter 支持度导出 | `docs/zh/ascend_ir/features/advanced/converter_export.md` | `config.debug` |
| 算子输入输出 dump（图模式） | `docs/zh/ascend_ir/api/scope/data_dump.md` | scope API |
| 动态 shape 图分档执行 | `docs/zh/ascend_ir/features/advanced/dynamic_gears_merge_policy.md` | `set_dim_gears` API |
| 图编译统计信息导出 | `docs/zh/ascend_ir/features/advanced/export_compile_stat.md` | `config.debug` |
| 图单流执行 | `docs/zh/ascend_ir/features/advanced/single_stream.md` | `config.ge_config` |
| 图编译多级优化选项 | `docs/zh/ascend_ir/features/advanced/oo_level.md` | `config.ge_config.oo_level` |
| 算子融合规则（fusion_switch_file） | `docs/zh/ascend_ir/features/advanced/fusion_switch_file.md` | `config.fusion_config` |
| 算子融合规则（optimization_switch） | `docs/zh/ascend_ir/features/advanced/optimization_switch.md` | `config.fusion_config` |
| 固定权重类输入地址 | `docs/zh/ascend_ir/features/advanced/frozen_parameter.md` | `config.experimental_config.frozen_parameter` |
| 图模式编译节点遍历选项 | `docs/zh/ascend_ir/features/advanced/topology_sorting_strategy.md` | `config.ge_config` |
| 计算与通信并行 | `docs/zh/ascend_ir/features/advanced/cc_parallel.md` | `config.experimental_config` |
| 算子在线编译选项 | `docs/zh/ascend_ir/features/advanced/jit_compile.md` | `config.ge_config` |
| RefData 类型转换 | `docs/zh/ascend_ir/features/advanced/ref_data.md` | `config.experimental_config` |
| Tiling 调度优化 | `docs/zh/ascend_ir/features/advanced/tiling_schedule_optimize.md` | `config.experimental_config` |
| View 类算子优化 | `docs/zh/ascend_ir/features/advanced/view_optimize.md` | `config.experimental_config` |
| 静态模型算子下限 | `docs/zh/ascend_ir/features/advanced/static_model_ops_lower_limit.md` | `config.experimental_config` |
| 图内标定 SuperKernel 范围 | `docs/zh/ascend_ir/features/advanced/super_kernel_scope.md` | scope API |
| AI Core / Vector Core 限核 | `docs/zh/ascend_ir/features/advanced/limit_cores.md` | scope API |
| 图内算子不超时配置 | `docs/zh/ascend_ir/features/advanced/op_never_timeout.md` | scope API |

### API 参考

| API | 文档路径 |
|-----|---------|
| torchair.get_npu_backend | `docs/zh/ascend_ir/api/torchair/get_npu_backend.md` |
| torchair.get_compiler | `docs/zh/ascend_ir/api/torchair/get_compiler.md` |
| CompilerConfig 类 | `docs/zh/ascend_ir/api/torchair/compiler_config.md` |
| dynamo_export | `docs/zh/ascend_ir/api/torchair/dynamo_export.md` |
| register_fx_node_ge_converter | `docs/zh/ascend_ir/api/torchair/register_fx_node_ge_converter.md` |
| use_internal_format_weight | `docs/zh/ascend_ir/api/torchair/use_internal_format_weight.md` |
| register_replacement | `docs/zh/ascend_ir/api/torchair/register_replacement-0.md` |
| patch_for_hcom | `docs/zh/ascend_ir/api/torchair/patch_for_hcom.md` |
| torchair API 概览 | `docs/zh/ascend_ir/api/torchair/torchair.md` |
| npu_print | `docs/zh/ascend_ir/api/ops/npu_print.md` |
| record | `docs/zh/ascend_ir/api/ops/record.md` |
| wait | `docs/zh/ascend_ir/api/ops/wait.md` |
| npu_fused_infer_attention_score | `docs/zh/ascend_ir/api/ops/npu_fused_infer_attention_score.md` |
| npu_fused_infer_attention_score_v2 | `docs/zh/ascend_ir/api/ops/npu_fused_infer_attention_score_v2.md` |
| cache_compile | `docs/zh/ascend_ir/api/inference/cache_compile.md` |
| readable_cache | `docs/zh/ascend_ir/api/inference/readable_cache.md` |
| set_dim_gears | `docs/zh/ascend_ir/api/inference/set_dim_gears.md` |
| npu_stream_switch | `docs/zh/ascend_ir/api/scope/npu_stream_switch.md` |
| npu_wait_tensor | `docs/zh/ascend_ir/api/scope/npu_wait_tensor.md` |
| super_kernel | `docs/zh/ascend_ir/api/scope/super_kernel.md` |
| limit_core_num | `docs/zh/ascend_ir/api/scope/limit_core_num.md` |
| op_never_timeout | `docs/zh/ascend_ir/api/scope/op_never_timeout.md` |
| data_dump（scope） | `docs/zh/ascend_ir/api/scope/data_dump.md` |
| API 总览 | `docs/zh/ascend_ir/api/api.md` |
| API 列表 | `docs/zh/ascend_ir/api/api_list.md` |

### torchair.ge 命名空间

| API | 文档路径 |
|-----|---------|
| DataType 类 | `docs/zh/ascend_ir/api/ge/datatype.md` |
| Format 类 | `docs/zh/ascend_ir/api/ge/format.md` |
| Tensor 类 | `docs/zh/ascend_ir/api/ge/tensor.md` |
| TensorSpec 类 | `docs/zh/ascend_ir/api/ge/tensorspec.md` |
| Const | `docs/zh/ascend_ir/api/ge/Const.md` |
| Cast | `docs/zh/ascend_ir/api/ge/Cast.md` |
| Clone | `docs/zh/ascend_ir/api/ge/Clone.md` |
| custom_op | `docs/zh/ascend_ir/api/ge/custom_op.md` |
| torchair.ge 概览 | `docs/zh/ascend_ir/api/ge/torchair-ge.md` |

### LLM DataDist

| API | 文档路径 |
|-----|---------|
| create_npu_tensors | `docs/zh/ascend_ir/api/llm_datadist/create_npu_tensors.md` |
| LLM DataDist 概览 | `docs/zh/ascend_ir/api/llm_datadist/torchair-llm_datadist.md` |

## 性能优化

### 编译缓存（首次编译时间过长）

→ 读取 `docs/zh/ascend_ir/features/advanced/compile_cache.md`，引导配置。

### 执行优化（推理延迟高 / Device 利用率低）

以下优化项按推荐优先级排列：

1. **图编译多级优化** — 设置 O1/O3 优化级别（读取 `docs/zh/ascend_ir/features/advanced/oo_level.md`）
2. **算子融合规则** — 配置 fusion_switch_file 或 optimization_switch（读取 `docs/zh/ascend_ir/features/advanced/fusion_switch_file.md` 或 `docs/zh/ascend_ir/features/advanced/optimization_switch.md`）
3. **固定权重地址** — 加速图下发（读取 `docs/zh/ascend_ir/features/advanced/frozen_parameter.md`）
4. **计算与通信并行** — 重叠计算和集合通信（读取 `docs/zh/ascend_ir/features/advanced/cc_parallel.md`）
5. **多流并行** — 图内多流表达（读取 `docs/zh/ascend_ir/features/advanced/multi_stream.md`）
6. **SuperKernel** — 标定 SuperKernel 范围（读取 `docs/zh/ascend_ir/features/advanced/super_kernel_scope.md`）
7. **Tiling 调度优化** — 优化 Tiling 调度（读取 `docs/zh/ascend_ir/features/advanced/tiling_schedule_optimize.md`）
8. **View 算子优化** — 优化 View 类算子（读取 `docs/zh/ascend_ir/features/advanced/view_optimize.md`）
9. **限核设置**（读取 `docs/zh/ascend_ir/features/advanced/limit_cores.md`）

### 内存优化（OOM）

→ 建议检查 `config.experimental_config` 相关配置，或考虑切换到 npugraph_ex 模式使用内存复用功能。

## 调试定位

### 入图失败 / 断图

按以下步骤逐一排查：

1. 模型在单算子模式（Eager）下能否正常运行？
   - 不能 → 先解决 Eager 模式问题，参考 torch_npu 文档
   - 能 → 继续下一步

2. 使用 `backend="aot_eager"` 编译是否成功？
   ```python
   opt_model = torch.compile(model, backend="aot_eager")
   ```
   - 失败 → FX 图本身有问题，需检查脚本
   - 成功 → 继续下一步

3. 使用 NPU backend 编译是否成功？
   - 失败 → 可能存在断图或 Converter 缺失问题
   - 读取 `docs/zh/ascend_ir/features/advanced/converter_export.md` 确认哪些算子缺少 Converter
   - 读取 `docs/zh/appendix/cases/graph_failed_cases.md` 分析原因
   - 成功 → 继续下一步

4. 判断问题出在 TorchAir Converter 转换阶段还是底层算子编译/执行阶段
   - 开启日志（读取 `docs/zh/ascend_ir/features/basic/python_log_print.md` 和 `docs/zh/ascend_ir/features/basic/cplus_log_print.md`）
   - 读取 `docs/zh/ascend_ir/features/advanced/export_compile_stat.md` 获取编译统计
   - 读取 `docs/zh/appendix/cases/cases.md` 获取定位案例

### 精度问题（图模式和 Eager 模式结果不一致）

1. 首先确认 Eager 模式下精度是否正常
   - 不正常 → Eager 模式本身有精度问题，与图模式无关
   - 正常 → 继续

2. 使用 `backend="aot_eager"` 对比结果
   - 有差异 → Dynamo 导致的精度问题
   - 无差异 → 继续

3. 使用 NPU backend，开启算子 dump 对比
   - 读取 `docs/zh/ascend_ir/api/scope/data_dump.md`（图模式 dump）
   - 读取 `docs/zh/ascend_ir/features/basic/data_dump_eager.md`（Eager dump）
   - 参考精度案例（读取 `docs/zh/appendix/cases/accuracy_cases.md`）

### 运行时报错

→ 读取 `docs/zh/appendix/faq.md` + `docs/zh/appendix/cases/cases.md`

算子超时 → 读取 `docs/zh/ascend_ir/features/advanced/op_never_timeout.md`

## 自定义算子入图

max-autotune 模式要求所有算子都有对应的 Ascend IR Converter 才能入图。除了 Meta 推导函数，还需实现 Converter。

### 算子类型确认

- **In-place 算子**（会修改输入数据，如 `add_`、`kv_cache` 原地修改）→ `mutates_args` 需声明被修改的参数名，`register_fake` 返回 `None`。函数化转换由 TorchAir 自动完成，无需手动实现
  - 读取 `docs/zh/custom_op_graph/in_place_op_cases.md`

- **Out-of-place 算子**（结果写入新 tensor，如 `add`）→ `mutates_args=()`，`register_fake` 返回与输出同 shape/dtype 的空 tensor
  - 读取 `docs/zh/custom_op_graph/non_in_place_op_cases.md`

### 已有 Eager 实现，适配入图

根据算子注册方式选择适配路径：

- **`torch.library.custom_op` 注册（Python 层）**：
  - `register_fake` 写在用户脚本内，与算子定义同文件
  - 读取 `docs/zh/custom_op_graph/op_adapt_torchair.md` + 对应算子类型文档（`non_in_place_op_cases.md` / `in_place_op_cases.md`）

- **`op_plugin` 注册（C++ 层）**：
  - `register_fake` 常见位置：`pytorch/third_party/op-plugin/op_plugin/python/meta/_fake_registrations.py`（作为默认提示，用户可指定其他位置）
  - 读取 `docs/zh/custom_op_graph/op_plugin_adapt_torchair.md`

register_fake 编写策略：向用户请求 kernel 实现或算子签名（输入/输出 tensor 的 shape、dtype 关系），据此编写 Meta 推导函数；若用户无法提供，给出骨架并标注 `# TODO: 根据算子逻辑推导输出 shape/dtype`。

完成 `register_fake` 后，还需实现 Converter（见下方）。

### Converter 开发

- GE Converter 注册 → 读取 `docs/zh/ascend_ir/api/torchair/register_fx_node_ge_converter.md`
- GE 自定义算子 → 读取 `docs/zh/ascend_ir/api/ge/custom_op.md`
- 通用参考文档：`docs/zh/custom_op_graph/overview.md`、`docs/zh/custom_op_graph/op_adapt_torchair.md`

## 决策流程

### 场景 1：编写基础 max-autotune 推理脚本
→ 读 `docs/zh/ascend_ir/quick_start.md`，使用代码骨架

### 场景 2：优化推理性能
1. 判断优化方向：
   - GE 图编译优化级别 → 读 `docs/zh/ascend_ir/features/advanced/oo_level.md`
   - 算子融合规则 → 读 `docs/zh/ascend_ir/features/advanced/fusion_switch_file.md` 或 `docs/zh/ascend_ir/features/advanced/optimization_switch.md`
   - 固定权重加速下发 → 读 `docs/zh/ascend_ir/features/advanced/frozen_parameter.md`
   - 计算与通信并行 → 读 `docs/zh/ascend_ir/features/advanced/cc_parallel.md`
   - 多流并行 → 读 `docs/zh/ascend_ir/features/advanced/multi_stream.md`
   - 限核控制 → 读 `docs/zh/ascend_ir/features/advanced/limit_cores.md`
   - SuperKernel 优化 → 读 `docs/zh/ascend_ir/features/advanced/super_kernel_scope.md`
   - Tiling 调度优化 → 读 `docs/zh/ascend_ir/features/advanced/tiling_schedule_optimize.md`
   - View 算子优化 → 读 `docs/zh/ascend_ir/features/advanced/view_optimize.md`
   - 图单流执行 → 读 `docs/zh/ascend_ir/features/advanced/single_stream.md`

### 场景 3：编译缓存加速启动
→ 读 `docs/zh/ascend_ir/features/advanced/compile_cache.md` + `docs/zh/ascend_ir/api/inference/cache_compile.md`

### 场景 4：动态 shape / 分档执行
→ 读 `docs/zh/ascend_ir/features/advanced/dynamic_gears_merge_policy.md` + `docs/zh/ascend_ir/api/inference/set_dim_gears.md`

### 场景 5：离线导图（Dynamo Export）
→ 读 `docs/zh/ascend_ir/features/advanced/dynamo_export.md` + `docs/zh/ascend_ir/api/torchair/dynamo_export.md`

### 场景 6：调试定位
1. 判断问题类型：
   - 算子 Converter 不支持 → 读 `docs/zh/ascend_ir/features/advanced/converter_export.md`
   - 需要 dump 算子数据 → 读 `docs/zh/ascend_ir/api/scope/data_dump.md`
   - 图内打印 Tensor → 读 `docs/zh/ascend_ir/features/advanced/tensor_print.md`
   - 图编译统计信息 → 读 `docs/zh/ascend_ir/features/advanced/export_compile_stat.md`
   - 算子超时 → 读 `docs/zh/ascend_ir/features/advanced/op_never_timeout.md`

### 场景 7：自定义算子入图（Converter 开发）
→ 读 `docs/zh/custom_op_graph/overview.md` → 根据算子类型读对应子文档

### 场景 8：自定义 GE Converter 注册
→ 读 `docs/zh/ascend_ir/api/torchair/register_fx_node_ge_converter.md` + `docs/zh/ascend_ir/api/ge/custom_op.md`

## 重要约束

- **beta 特性**，主要专注于推理场景
- 所有算子必须有对应的 Ascend IR Converter 才能入图
- 每个进程 **只支持 1 张 NPU 卡**