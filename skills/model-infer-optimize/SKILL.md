---
name: model-infer-optimize
description: 模型端到端优化技能。编排分析、实施、验证三类 subagent，按阶段对模型执行 NPU 推理优化，每阶段验证达标后再进入下一阶段。触发：用户请求优化模型推理性能、端到端优化、全流程 NPU 适配，如"帮我优化XX模型"、"提升推理速度"、"做NPU适配优化"、"对XX模型做全流程优化"、"模型性能优化"。
---

# 模型端到端优化技能

## 概述

本技能编排三个专业化 subagent（model-infer-analyzer / model-infer-implementer / model-infer-reviewer）对目标模型按阶段执行 NPU 推理优化。

```
阶段 0: 模型分析
阶段 1: KVCache + FA
阶段 2: 融合算子
阶段 3: 图模式适配
阶段 4: 优化总结
```

每个优化阶段遵循统一流程：分析 → 方案确认 → 实施 → 验证 → 阶段总结。

---

## 重要原则

- **严格按阶段流程执行**：逐阶段推进，每阶段完成分析→用户确认→实施→验证→总结的完整流程后才能进入下一阶段，不可跳过或并行
- **保持模型完整性**：不为通过验证而简化模型实现、删减功能或降低优化标准
- **主 agent 只做编排**：主 agent 负责派发 subagent、呈现报告、用户确认，不直接修改模型代码或自行实施优化。FAIL 后必须派发 implementer 修复，不能自己改代码
- **implementer 自验证检查**：implementer 返回后，读 progress.md 自验证 section，确认五项（参考 skill、代码加载、编译、推理、输出）完整且与常驻区环境一致（如常驻区有 NPU 环境则推理项不应为空）。缺失或矛盾 → 拒绝重派。不自行审查代码替代验证
- **验证前提检查**：任何验证结果的前提是被测代码确实被执行。验证前先确认修改后的代码被加载和走到（如检查日志中的模型路径、关键优化标记）
- **异常把控**：主 agent 对各阶段 subagent 报告中的异常保持敏感（分析结论不合理、性能数据与改动预期不符、精度异常等），不接受未经调查的报告，要求 subagent 重新调查
- **subagent 派发规范**：dispatch prompt 只包含下文各阶段 prompt 模板的内容，填入具体值（模型目录、config 参数、背景现象）后发出，禁止追加模板之外的内容（如根因猜测、搜索路径、代码片段、调研步骤）。技术方案通过 progress.md 传递，诊断和实施由 subagent 按 skill 流程自主完成

---

## 共享状态文件

`{model_dir}/progress.md`：常驻区（Phase 0 分析 + 进度概览表）+ 工作区（当前阶段记录）。初始模板见 `templates/progress_template.md`。

`{model_dir}/progress_history.md`：历史归档，仅 Grep 查找。

**读写规则**：常驻区由 Phase 0 写入，后续只有主 agent 更新概览表。工作区由各 subagent 追加，写入前先读取现有内容。

**阶段推进**：每阶段验证通过后，主 agent 更新概览表 → 调用 `scripts/archive_progress.py` 归档工作区 → 清空工作区。Phase 0 不归档。

---

## 工作流程

### 阶段 0：模型分析

在进行任何优化之前，先对模型进行全面分析，建立优化基线。

#### 0.1 启动分析 subagent

派发 model-infer-analyzer：

```
任务: 模型架构全面分析
分析内容:
  - 架构类型（LLM / MoE / Diffusion / 多模态）
  - 网络结构拆解（Embedding → Transformer Blocks → Output Head）
  - Prefill / Decode 分支差异
  - 关键模块：Attention 类型（GQA/MHA/MLA）、FFN/MoE 结构、特殊模块。架构识别必须基于实际 config 值（config.json / model.config），不能仅从代码类定义推断——注意可配置开关（如 use_mla、n_routed_experts）
  - 运行环境：硬件平台、量化模式、执行模式
  - 记录当前性能基线（如模型可运行）：确认模型能正常加载和推理，记录精度基线（标准输入输出）和性能基线（Prefill 耗时、Decode 单步耗时、Decode 吞吐、显存）。若现有代码无 warmup 须加入，warmup 须覆盖所有计时路径（Prefill + Decode），编译开销不计入
  - 若模型当前无法运行（未适配、无环境等），记录具体原因和缺失项，标注"无基线"
输出:
  - 使用 templates/progress_template.md 创建 {model_dir}/progress.md，将分析结果写入常驻区（模型信息、并行策略、进度概览）
  - 使用 templates/optimization_report_template.md 初始化 optimization_report.md
```

#### 0.2 阶段总结

主 agent 执行：
1. 将 analyzer 返回的分析结果呈现给用户确认
2. 若 analyzer 报告"无基线"（模型无法运行），使用提问工具向用户说明当前状态（如未适配 NPU、缺少环境、代码不完整等），询问：
   - 用户自行修正后重新执行阶段 0
   - 或由 agent 调用 model-migrator 完成基础迁移适配后再记录基线（TODO: 确认迁移流程与优化流程的衔接方式）
3. 确认后进入阶段 1

---

### 阶段 1：KVCache 静态化 + FA 算子替换

> KVCache 模式选型（连续缓存 / PA / MLA 压缩）会影响 FA 算子的调用方式和参数配置。
> 后续阶段 2 的融合算子优化专注于 Attention Core 之外的模块。

#### 1.1 启动分析 subagent

派发 model-infer-analyzer：

```
必须使用 skill: /model-infer-kvcache（关注选型分析部分）
任务: KVCache 模式分析和选型
分析内容:
  - 根据模型 Attention 架构选择 KVCache 模式（连续缓存 / PA / MLA）
  - 确定对应的 FA 算子版本和 layout
  - 评估 Prefill / Decode 差异对缓存策略的影响
```

#### 1.2 方案确认

主 agent 使用提问工具向用户逐条确认关键决策：

1. **KVCache 模式**：连续缓存 / PA / MLA？（影响后续所有缓存和 FA 实现）
2. **MLA absorb 路径**（仅 MLA 模式）：是否使用 absorb？（影响 FA 入参和 rope 处理方式）
3. **FA 算子选择**：如 npu_fused_infer_attention_score / npu_fused_infer_attention_score_v2 等
4. 其他需用户确认的方案细节（如数据 layout、Prefill/Decode 差异策略等）

用户确认后进入实施。

#### 1.3 启动实施 subagent

派发 model-infer-implementer：

```
必须使用 skill: /model-infer-kvcache（关注实施和代码模板部分）
任务: 阶段 1 KVCache + FA 改造（至少包含以下内容）
阶段要点:
  - 按已确认的 KVCache 模式和 FA 算子方案实施
  - 实施缓存初始化、更新逻辑、FA 入参构造
  - 适配 Prefill / Decode 差异
  - 静态化完成后替换 Attention Core 为 FA 算子
自验证:
  - 编译通过、推理无 crash、输出合理
  - 实施记录写入 progress.md 工作区
```

> **验收 gate**：执行"implementer 自验证检查"（见重要原则）。不通过 → 拒绝重派。

#### 1.4 启动验证 subagent

派发 model-infer-reviewer：

```
任务: KVCache + FA 改造后验证
约束: 禁止修改模型代码和自行调试，仅返回验证报告
至少包含以下验证:
验证内容:
  - 精度: 运行推理，Prefill/Decode 输出与基线对比
  - 性能: 运行推理，对比改造前后的 Prefill 耗时和 Decode 单步耗时
  - 结果写入 progress.md 工作区（精度验证 + 性能验证 section）
检查项:
  - KVCache 模式选型、静态化实现及 FA 算子替换已完成
  - Prefill 和 Decode 阶段缓存逻辑差异已正确处理
```

#### 1.5 阶段总结

主 agent 执行：
1. reviewer 报告 FAIL → 派发 model-infer-implementer（调试 KVCache/FA 精度问题，使用 /model-infer-kvcache-debug）→ 重新派发 model-infer-reviewer 验证，最多 5 轮
2. 5 轮仍未解决 → 回退问题模块或整阶段改动 → 向用户报告阻塞点，请求决策
3. 调试发现需更换 KVCache 方案 → 回到 1.3 重新实施
4. 精度达标但性能未提升 → 派发 model-infer-analyzer（排查性能问题：部署配置、前置处理开销、测试方法、NPU 利用率等）→ 将分析和建议呈现给用户决策
5. 全部通过后，综合 analyzer/implementer/reviewer 的结果，输出阶段总结报告
6. 呈现给用户确认，询问是否 commit 当前阶段修改（推荐 commit 方便回溯），确认后进入下一阶段

---

### 阶段 2：融合算子优化

> 若阶段 1 已完成 FA 算子替换，则本阶段跳过 FA 算子本身，但 Attention 子链路（RoPE 融合、KV write 融合、QK Norm 等）仍需分析和优化。

#### 2.1 启动分析 subagent

派发 model-infer-analyzer：

```
必须使用 skill: /model-infer-fusion（关注分析匹配部分，步骤 1-4）
任务: 融合算子匹配分析
分析内容:
  - 拆解模型各模块，识别可替换的计算模式
  - 匹配仓库已有模型的融合算子用法
  - 若阶段 1 已完成 FA 替换（见 progress.md），跳过 FA 算子本身，但 Attention 子链路仍需分析
  - 覆盖所有模块：Attention 子链路（RoPE、KV write、QK Norm）、MoE、FFN、Norm 等
  - 输出候选替换清单（原算子 → NPU 融合算子 → 替换理由）
```

#### 2.2 方案确认

主 agent 使用提问工具向用户分模块确认关键决策：

1. **Attention 子链路替换**：RoPE 融合、KV write 融合、QK Norm 等（注意：仅跳过已在阶段 1 完成的 FA 算子，子链路仍需分析）
2. **MoE / FFN 模块替换**：MoE routing、grouped_matmul、激活函数融合等
3. **Norm / 其他模块替换**：RMSNorm、残差流融合等
4. **跳过模块的理由**：是否认可各跳过理由？（不能仅因"改动大"跳过）
5. 其他需用户确认的方案细节（如替换优先级、特殊算子参数选择等）

用户确认后进入实施。

#### 2.3 启动实施 subagent

派发 model-infer-implementer：

```
必须使用 skill: /model-infer-fusion（关注实施替换部分，步骤 5）
任务: 阶段 2 融合算子优化（至少包含以下内容）
阶段要点:
  - 若阶段 1 已完成 FA 替换（见 progress.md），跳过 FA 算子本身，Attention 子链路仍需优化
  - 覆盖所有模块：Attention 子链路、MoE、FFN、Norm 等
自验证:
  - 编译通过、推理无 crash、输出合理
  - 实施记录写入 progress.md 工作区
```

> **验收 gate**：执行"implementer 自验证检查"（见重要原则）。不通过 → 拒绝重派。

#### 2.4 启动验证 subagent

派发 model-infer-reviewer：

```
任务: 融合算子替换后验证
约束: 禁止修改模型代码和自行调试，仅返回验证报告
至少包含以下验证:
验证内容:
  - 精度: 运行推理，每个替换模块独立对比替换前后的输出
  - 性能: 运行推理，整体 Prefill/Decode 耗时对比替换前
  - 结果写入 progress.md 工作区（精度验证 + 性能验证 section）
检查项:
  - 所有模块的分析与替换决策已完成
  - 每个替换模块均有精度和性能对比结果
  - 跳过的模块有硬约束理由（不能仅因"改动大"跳过）
```

#### 2.5 阶段总结

主 agent 执行：
1. reviewer 报告 FAIL → 派发 model-infer-implementer（修复对应模块的融合算子精度问题）→ 重新派发 model-infer-reviewer 验证，最多 5 轮
2. 5 轮仍未解决 → 回退问题模块或整阶段改动 → 向用户报告阻塞点，请求决策
3. 精度达标但性能未提升 → 派发 model-infer-analyzer（排查性能问题：部署配置、前置处理开销、测试方法、NPU 利用率等）→ 将分析和建议呈现给用户决策
4. 全部通过后，综合 analyzer/implementer/reviewer 的结果，输出阶段总结报告
5. 呈现给用户确认，询问是否 commit 当前阶段修改（推荐 commit 方便回溯），确认后进入下一阶段

---

### 阶段 3：图模式适配优化

#### 3.1 启动分析 subagent

派发 model-infer-analyzer：

```
必须使用 skill: /model-infer-graph-mode（关注分析和方案设计部分）
任务: 图模式适配方案分析
分析内容:
  - 分析模型中的图中断点（dynamic shape、数据依赖控制流等）
  - 评估图模式适配方案（npugraph_ex / GE 图模式）
  - 图模式仅适用于 Decode 阶段，Prefill 禁止使用
```

#### 3.2 方案确认

主 agent 使用提问工具向用户逐条确认关键决策：

1. **图模式后端**：npugraph_ex / GE 图模式？
2. **图中断点处理**：analyzer 识别的图中断点及解决方案是否认可？
3. 其他需用户确认的方案细节（如 mark_static 处理、编译缓存策略等）

用户确认后进入实施。

#### 3.3 启动实施 subagent

派发 model-infer-implementer：

```
必须使用 skill: /model-infer-graph-mode（关注实施和代码改造部分）
任务: 阶段 3 图模式适配（至少包含以下内容）
阶段要点:
  - 图模式仅适用于 Decode 阶段，Prefill 禁止使用
自验证:
  - 编译通过、图编译无 graph break、推理无 crash
  - 实施记录写入 progress.md 工作区
```

> **验收 gate**：执行"implementer 自验证检查"（见重要原则）。不通过 → 拒绝重派。

#### 3.4 启动验证 subagent

派发 model-infer-reviewer：

```
任务: 图模式适配后验证
约束: 禁止修改模型代码和自行调试，仅返回验证报告
至少包含以下验证:
验证内容:
  - 精度: 运行推理，图模式 Decode 输出与 eager 模式对比
  - 性能: 运行推理，本阶段增量 + 相对原始基线的累计变化
  - 结果写入 progress.md 工作区（精度验证 + 性能验证 section）
检查项:
  - Decode 阶段已启用图模式
  - Prefill 阶段未使用图模式
  - 性能同时记录本阶段增量和累计变化
```

#### 3.5 阶段总结

主 agent 执行：
1. reviewer 报告 FAIL → 派发 model-infer-implementer（修复图模式适配问题，如图中断、精度偏差）→ 重新派发 model-infer-reviewer 验证，最多 5 轮
2. 5 轮仍未解决 → 回退问题模块或整阶段改动 → 向用户报告阻塞点，请求决策
3. 精度达标但性能未提升 → 派发 model-infer-analyzer（排查性能问题：部署配置、前置处理开销、测试方法、NPU 利用率等）→ 将分析和建议呈现给用户决策
4. 全部通过后，综合 analyzer/implementer/reviewer 的结果，输出阶段总结报告
5. 呈现给用户确认，询问是否 commit 当前阶段修改（推荐 commit 方便回溯），确认后进入总结阶段

---

### 阶段 4：优化总结

使用 `templates/optimization_report_template.md` 模板，将完整的优化报告写入模型目录：

```
models/{model_name}/optimization_report.md
```

报告应包含：
- 模型分析概要
- 各阶段的优化措施、精度验证结果、性能验证结果
- 功能问题记录表（问题描述、影响范围、处理方式、状态）
- 性能问题记录表（瓶颈描述、优化措施、优化前后数据、增益）
- 累计优化效果（相对原始基线的总提升）
- 遗留问题与后续建议

> 报告内容从 progress.md（常驻区）+ progress_history.md（Read 全文，一次性）中提取整理。

---


