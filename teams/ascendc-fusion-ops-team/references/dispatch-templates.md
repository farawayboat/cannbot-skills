# MasterAgent 调度模板

> 本文件包含所有子 Agent 的 Task() 调度模板。
> MasterAgent 在执行到对应 Step 时，Read 本文件获取模板，填入变量后调度。
>
> **变量说明**：`{op_name}`, `{repo}`, `{category}`, `{ref_op_1}`, `{ref_op_2}`, `{target_soc}`, `{ttk_mode}` 等由 MasterAgent 根据上下文填入。
>
> **PLATFORM_DIR**：由 MasterAgent 根据目标平台设置。
> - ascend950 → `docs/knowledge/950`
> - ascend910b → `docs/knowledge/910b`
>
> 模板中 `${PLATFORM_DIR}` 由 MasterAgent 在填入变量时替换为实际路径（如 `docs/knowledge/950`）。
> 平台无关的文件（如 `operator_classification.md`）仍使用根路径 `docs/knowledge/`。

## 知识加载策略（所有模板通用）

> 子 Agent 启动时按此分级策略加载知识，避免上下文膨胀：
> - **立即读取**：spec.json, design.md, op_issues.json, api_whitelist.md
> - **按需读取（遇到相关问题时 Grep）**：pitfalls_*.md, hardware_spec.md
> - **禁止主动读取（仅 knowledge_match 推荐时）**：完整 api_reference_*.md

---

## 资料搜集模板（设计前置，并行 dispatch）

> 以下 5 个模板在 Step 2.1a 中由 MasterAgent 一条消息并行 dispatch。
> 每个子 agent 只读资料并返回摘要，不做任何修改。

### 参考算子源码阅读模板

```
Task(prompt = """
Task: 阅读参考算子 {ref_op} 的源码，提取关键设计摘要。
源码路径: {workspace_root}/{repo}/{category}/{ref_op}/
要求返回（总计不超过 200 行）:
1. 文件结构（列出所有文件及其职责）
2. TilingData 关键字段
3. Tiling 策略（UB 预算、核间分配、full-load/loop 判断）
4. Kernel 计算流程（关键 API 调用序列）
5. 特殊处理（数值稳定性、对齐、padding）
只读代码，不做修改。
""", subagent_type = "general-purpose", model = "sonnet")
```

### 平台硬件与 API 约束阅读模板

```
Task(prompt = """
Task: 阅读 {platform} 平台的硬件规格和 API 约束文档，提取与 {op_name} 算子设计相关的要点。
文档路径: docs/knowledge/{platform_dir}/hardware_spec.md, api_whitelist.md, api_reference_host.md, api_reference_sync.md
要求返回: 硬件关键参数、可用 API 列表、API 限制
""", subagent_type = "general-purpose", model = "sonnet")
```

### Pitfalls 经验文档阅读模板

```
Task(prompt = """
Task: 阅读 Pitfalls 经验文档，筛选与 {op_name}（{op_description}）相关的条目。
文档路径: docs/knowledge/{platform_dir}/pitfalls_api.md, pitfalls_dtype.md, pitfalls_structure.md, pitfalls_tiling.md, pitfalls_runtime.md
要求返回: 仅列出相关条目（编号+标题+要点），按相关度排序。
""", subagent_type = "general-purpose", model = "sonnet")
```

### 算子结构规范阅读模板

```
Task(prompt = """
Task: 阅读算子结构规范文档，提取 {kernel_mode} 模式下的文件组织和编码规范要点。
文档路径: docs/knowledge/{platform_dir}/op_structure_guide_{kernel_mode}.md, coding_conventions.md, repo_cmake_conventions.md
要求返回: 标准目录结构、关键编码规范、CMakeLists.txt 要点
""", subagent_type = "general-purpose", model = "sonnet")
```

### Tiling 策略阅读模板

```
Task(prompt = """
Task: 阅读 Tiling 策略文档，提取与 {op_pattern}（{op_description}）相关的设计要点。
文档路径: docs/knowledge/{platform_dir}/tiling_strategies.md, tiling_pattern_{matched_pattern}.md, tiling_checklist.md
要求返回: 推荐 tiling 策略、UB 内存预算方法、核间分配策略、相关检查项
""", subagent_type = "general-purpose", model = "sonnet")
```

---

## Step 3a-predispatch：知识匹配（MasterAgent 执行）

> **在 dispatch Step 3a 之前**，MasterAgent 运行知识匹配，将结果注入 Task prompt。

```bash
python scripts/fusion_ops/knowledge_match.py \
  --spec output/{op_name}/spec.json \
  --design output/{op_name}/design.md \
  --platform-dir ${PLATFORM_DIR} \
  --agent implementer --top 5 --format read_instructions
```

将输出追加到下方 Task prompt 的末尾（`{knowledge_match_output}` 占位符处）。

---

## Step 3a-task：Phase 1 单 Task 实现（Host + Skeleton）

> MasterAgent 按 per-Task 粒度调度。每个 Task 一次独立 sub-agent 调用。
> sub-agent 只写当前 Task 的代码后返回，**不做编译**（编译由 MasterAgent 在 sub-agent 返回后执行）。
> MasterAgent 需在 `{task_text}` 处粘贴当前 Task 的完整文本（从 implementation_plan.md 中提取）。

```
Task(prompt = """
你是算子实现工程师。请先读取你的系统指令：
Read("agents/fusion-ops/implementer/main.md")

## Phase 参数
phase = 1

## 当前 Task（只执行这一个，完成后立即返回）

{task_text}

## 重要约束
- 只写上述 Task 指定的文件，不要修改其他文件
- 写完代码后立即返回，不要执行编译（编译由 MasterAgent 执行）
- 不要继续执行下一个 Task


## 知识资源（写代码前必须全部 Read，跳过 = 代码必错）
1. [强制] 见下方「平台专用文档」— api_reference.md（路径因平台而异）
2. [强制] Read("${PLATFORM_DIR}/coding_conventions.md") ← 命名规范、文件结构
3. [强制] Read("${PLATFORM_DIR}/api_reference_host.md") ← host 侧 API
4. [建议] Read("${PLATFORM_DIR}/op_structure_guide_regbase.md（kernel_mode=="regbase"）或 op_structure_guide_dag.md（kernel_mode=="dag"）") ← 目录结构
5. [Phase1] Read("${PLATFORM_DIR}/regbase/pitfalls_structure.md") + Read("${PLATFORM_DIR}/regbase/pitfalls_tiling.md")

## 平台专用文档（根据 target_soc 选择，必须执行 Read）
如果 target_soc 包含 ascend950：
- [强制] Read("${PLATFORM_DIR}/regbase/api_reference.md") ← regbase API 正确语法
- 如果 kernel_mode == "regbase"：Read("agents/fusion-ops/implementer/950-regbase.md")
  - 如果 kernel_mode == "dag"：Read("agents/fusion-ops/implementer/950-dag.md") + Read("agents/fusion-ops/implementer/950-regbase.md")
如果 target_soc 包含 ascend910b：
- [强制] Read("${PLATFORM_DIR}/api_reference.md") ← membase API 参考

## 平台提示
- target_soc: {target_soc}
- category: {category}

## 输入文件（请自行读取）
- output/{op_name}/spec.json
- output/{op_name}/design.md（只看 Phase 1 章节）

## 参考算子
- 架构参考（文件结构、API 用法）：{workspace_root}/{repo}/{category}/{ref_op_1}/
- 性能参考（归约策略、批处理模式）：{perf_ref_path}
注意：当两者冲突时，以性能参考和知识文档为准。参考算子用于学习架构模式，不是复制算法和性能模式。

## 算法卡片（融合算子必读，非融合可跳过）
{algorithm_cards_section}

**硬约束：对于卡片中有完整代码的部分（Kernel 计算流程、TilingData 定义、CopyIn/CopyOut 模式、CalcElement 等），必须直接复制代码并改名适配当前算子，禁止"理解后重新实现"。**
- 先 Read 卡片 → 找到对应代码段 → 复制到当前文件 → 改函数名/变量名/类型参数
- 不确定的 API 用法：以卡片中的代码为准，不要自己猜

## 骨架文件（已由 generate_skeleton.py 自动生成，请勿覆盖）
- CMakeLists.txt、{op}_def.cpp、{op}_infershape.cpp、binary.json、simplified_key.ini

## 问题记录（读写）
- output/{op_name}/op_issues.json
启动时 Read（如存在），遇到问题时追加。

## 输出
写入：{workspace_root}/{repo}/{category}/{op_name}/

## 返回格式
完成后报告：
- 写入/修改了哪些文件
- 遇到的问题和决策
- 需要 MasterAgent 关注的事项

{knowledge_match_output}
""", subagent_type = "general-purpose")
```

---

## Step 3a-compile：Phase 1 编译验证

MasterAgent 执行：
```bash
bash build.sh --pkg --soc={target_soc} --ops={op_name} -j16
python scripts/fusion_ops/gate/check.py --gate post_compile --op {op_name} --repo-path {workspace_root}/{repo} --soc {target_soc}
```

失败 → 调度 compile_debugger（phase=1）：

```
Task(prompt = """
请先读取你的系统指令：
Read("agents/fusion-ops/compile-debugger.md")

## Phase 参数
phase = 1（只修 host/骨架代码，禁止写 kernel 计算逻辑）

## Pitfalls（Phase 1 只读 structure + tiling）
- ${PLATFORM_DIR}/regbase/pitfalls_structure.md
- ${PLATFORM_DIR}/regbase/pitfalls_tiling.md

## 错误信息
{error_log}

## 代码目录
{workspace_root}/{repo}/{category}/{op_name}/

## 设计文档
output/{op_name}/design.md

## 问题记录（读写）
- output/{op_name}/op_issues.json
启动时 Read（如存在），修复后追加问题记录。
""", subagent_type = "general-purpose")
```

---

## Step 3-fix：编译失败修复（implementer 级）

> 编译失败后的第一级修复。MasterAgent 将编译错误日志和当前 Task 文本传入，由 implementer 修复。
> 如果此级修复后仍编译失败，MasterAgent 升级到 compile_debugger（Step 3a-compile 模板）。
> Phase 1 和 Phase 2 共用此模板，通过 `{phase}` 变量区分。

```
Task(prompt = """
你是算子实现工程师。请先读取你的系统指令：
Read("agents/fusion-ops/implementer/main.md")

## 任务类型
compile_fix（编译错误修复）

## Phase 参数
phase = {phase}

## 当前 Task（修复范围限定在此 Task 涉及的文件）

{task_text}

## 编译错误日志

```
{error_log}
```

## 重要约束
- 只修改上述 Task 涉及的文件，不要修改其他文件
- 修复后立即返回，不要执行编译（编译由 MasterAgent 执行）
- 不要引入新功能，只修复编译错误
- 如果 phase=1：禁止写 kernel 计算逻辑
- 如果 phase=2：禁止修改 tiling 文件和 _struct.h

## 知识资源（请自行读取，重点关注与错误相关的章节）
- ${PLATFORM_DIR}/coding_conventions.md
- ${PLATFORM_DIR}/regbase/pitfalls_structure.md + pitfalls_tiling.md（Phase 1）
- ${PLATFORM_DIR}/regbase/pitfalls_api.md + pitfalls_dtype.md + pitfalls_runtime.md（Phase 2）

## 平台专用文档（根据 target_soc 选择）
如果 target_soc 包含 ascend950：
- 如果 kernel_mode == "regbase"：Read("agents/fusion-ops/implementer/950-regbase.md")
  - 如果 kernel_mode == "dag"：Read("agents/fusion-ops/implementer/950-dag.md") + Read("agents/fusion-ops/implementer/950-regbase.md")
- Read("${PLATFORM_DIR}/regbase/api_reference.md")
如果 target_soc 包含 ascend910b：
- Read("${PLATFORM_DIR}/api_reference.md")

## 算子代码目录
- {workspace_root}/{repo}/{category}/{op_name}/

## 设计文档
- output/{op_name}/design.md

## 问题记录（读写）
- output/{op_name}/op_issues.json
启动时 Read（如存在），修复后追加问题记录。

## 返回格式
完成后报告：
- 修改了哪些文件的哪些位置
- 错误原因分析
- 修复方案说明
""", subagent_type = "general-purpose")
```

---

## Step 3a-review：Phase 1 骨架审查（lite 模式）

> Phase 1 编译通过后、Phase 2 开始前执行。只检查骨架的 TilingKey、API 合规、架构一致性。

```
Task(prompt = """
你是算子 Spec 合规审查师。请先读取你的系统指令：
Read("agents/fusion-ops/spec-reviewer.md")

## 审查模式
review_mode = phase1_lite

## 知识资源（请自行读取）
- ${PLATFORM_DIR}/regbase/api_whitelist.md（ascend950）或 ${PLATFORM_DIR}/api_whitelist.md（ascend910b）

## 输入文件（请自行读取）
- output/{op_name}/design.md

## 算子代码目录（请自行读取 Phase 1 产出的文件）
- {workspace_root}/{repo}/{category}/{op_name}/

## 任务
Phase 1 骨架已编译通过。在 Phase 2 填充 kernel 前，验证骨架与 design.md 的一致性。
只执行以下 3 项检查（其余标记 SKIPPED）：

3. TilingKey 编码一致性（tiling 代码中的 SetTilingKey 值 vs design.md 定义表）
7. API 合规性（tiling/host 代码的 API 调用 vs api_whitelist）
8. 设计架构一致性（buffer 数量/命名/内存空间/大小计算 vs design.md 内存规划章节）

## 输出
写入：output/{op_name}/spec_review_phase1.json
""", subagent_type = "general-purpose", model = "sonnet")
```

---

## Step 3b-predispatch：知识匹配（MasterAgent 执行）

> **在 dispatch Step 3b 之前**，MasterAgent 运行知识匹配，将结果注入 Task prompt。

```bash
python scripts/fusion_ops/knowledge_match.py \
  --spec output/{op_name}/spec.json \
  --design output/{op_name}/design.md \
  --platform-dir ${PLATFORM_DIR} \
  --agent implementer --top 5 --format read_instructions
```

将输出追加到下方 Task prompt 的末尾（`{knowledge_match_output}` 占位符处）。

---

## Step 3b-task：Phase 2 单 Task 实现（Kernel Implementation）

> MasterAgent 按 per-Task 粒度调度。每个 Task 一次独立 sub-agent 调用。
> sub-agent 只写当前 Task 的代码后返回，**不做编译**（编译由 MasterAgent 在 sub-agent 返回后执行）。
> MasterAgent 需在 `{task_text}` 处粘贴当前 Task 的完整文本（从 implementation_plan.md 中提取）。

```
Task(prompt = """
你是算子实现工程师。请先读取你的系统指令：
Read("agents/fusion-ops/implementer/main.md")

## Phase 参数
phase = 2

## 当前 Task（只执行这一个，完成后立即返回）

{task_text}

## 重要约束
- 只写上述 Task 指定的文件，不要修改其他文件
- 写完代码后立即返回，不要执行编译（编译由 MasterAgent 执行）
- 不要继续执行下一个 Task
- 禁止修改 tiling 文件和 _struct.h


## 知识资源（写 kernel 计算代码前必须全部 Read，跳过 = 代码必错）
1. [强制] 见下方「平台专用文档」— api_reference.md（路径因平台而异）
2. [强制] Read("${PLATFORM_DIR}/coding_conventions.md") ← 命名规范
3. [强制] Read("${PLATFORM_DIR}/regbase/pitfalls_api.md") ← API 陷阱
4. [强制] Read("${PLATFORM_DIR}/regbase/pitfalls_dtype.md") ← dtype 陷阱
5. [强制] Read("${PLATFORM_DIR}/regbase/pitfalls_runtime.md") ← 运行时陷阱

## 平台专用文档（根据 target_soc 选择）
如果 target_soc 包含 ascend950：
- [强制] Read("${PLATFORM_DIR}/regbase/api_reference.md") ← regbase MicroAPI 正确语法
- 如果 kernel_mode == "regbase"：Read("agents/fusion-ops/implementer/950-regbase.md")
  - 如果 kernel_mode == "dag"：Read("agents/fusion-ops/implementer/950-dag.md") + Read("agents/fusion-ops/implementer/950-regbase.md")
如果 target_soc 包含 ascend910b：
- Read("${PLATFORM_DIR}/api_reference.md")  ← membase API 参考

## 平台提示
- target_soc: {target_soc}
- category: {category}

## 输入文件（请自行读取）
- output/{op_name}/spec.json
- output/{op_name}/design.md（只看 Phase 2 章节）

## 参考算子
- 架构参考（文件结构、API 用法）：{workspace_root}/{repo}/{category}/{ref_op_1}/
- 性能参考（归约策略、批处理模式）：{perf_ref_path}
注意：当两者冲突时，以性能参考和知识文档为准。参考算子用于学习架构模式，不是复制算法和性能模式。

## 算法卡片（融合算子必读，非融合可跳过）
{algorithm_cards_section}

**硬约束：对于卡片中有完整代码的部分（Kernel 计算流程、TilingData 定义、CopyIn/CopyOut 模式、CalcElement 等），必须直接复制代码并改名适配当前算子，禁止"理解后重新实现"。**
- 先 Read 卡片 → 找到对应代码段 → 复制到当前文件 → 改函数名/变量名/类型参数
- 位操作代码（指数提取、scale 计算等）尤其必须照抄，不要自己推导
- 不确定的 API 用法：以卡片中的代码为准，不要自己猜

## 前置条件
Phase 1 代码已编译通过。先 Read 已有的 kernel 骨架文件了解结构后再填充。

## 输出
写入：{workspace_root}/{repo}/{category}/{op_name}/

## 问题记录（读写）
- output/{op_name}/op_issues.json
启动时 Read（如存在），遇到问题时追加。

## 返回格式
完成后报告：
- 写入/修改了哪些文件
- 遇到的问题和决策
- 需要 MasterAgent 关注的事项

{knowledge_match_output}
""", subagent_type = "general-purpose")
```

---

## Step 3.5：Spec 合规审查

> **并行 dispatch**：本模板与 cross_reviewer / validator 可在同一条消息中并行 dispatch。

```
Task(prompt = """
你是算子 Spec 合规审查师。请先读取你的系统指令：
Read("agents/fusion-ops/spec-reviewer.md")

## 知识资源（请自行读取）
- ${PLATFORM_DIR}/op_structure_guide_regbase.md（kernel_mode=="regbase"）或 op_structure_guide_dag.md（kernel_mode=="dag"）
- ${PLATFORM_DIR}/pitfalls_*.md
- ${PLATFORM_DIR}/regbase/api_whitelist.md（ascend950）或 ${PLATFORM_DIR}/api_whitelist.md（ascend910b）

## 输入文件（请自行读取）
- output/{op_name}/spec.json
- output/{op_name}/design.md

## 算子代码目录（请自行读取所有实现文件）
- {workspace_root}/{repo}/{category}/{op_name}/

## 问题记录（只读）
- output/{op_name}/op_issues.json
启动时 Read（如存在），审查时重点关注 issues 涉及的文件和区域。

## 任务
对照 spec.json + design.md，执行 8 项合规审查：
1. 算法正确性（kernel 计算流程 vs design.md）
2. dtype 覆盖完整性（spec.json 每个 dtype 有实现路径）
3. TilingKey 编码一致性（代码 vs design.md）
4. 文件清单匹配（实际文件 vs design.md）
5. 多做/少做检查（spec 以外的逻辑 / 遗漏 spec 要求）
6. 性能规格一致性（spec.json 优化建议 vs design.md 性能策略）
7. API 合规性（kernel API vs api_whitelist，禁止跨平台 API 混用）
8. 设计架构一致性（buffer 分配、内存空间、数据流 vs design.md）

## 输出
写入：output/{op_name}/spec_review.json
""", subagent_type = "general-purpose", model = "sonnet")
```

---

## Step 3.5-fix-predispatch：知识匹配（MasterAgent 执行）

> **在 dispatch Step 3.5-fix 之前**，MasterAgent 运行知识匹配，将结果注入 Task prompt。

```bash
python scripts/fusion_ops/knowledge_match.py \
  --spec output/{op_name}/spec.json \
  --design output/{op_name}/design.md \
  --platform-dir ${PLATFORM_DIR} \
  --agent implementer --top 5 --format read_instructions
```

将输出追加到下方 Task prompt 的末尾（`{knowledge_match_output}` 占位符处）。

---

## Step 3.5-fix：Spec 审查偏差修复

> MasterAgent 读取 spec_review.json 后，如果 verdict == "DEVIATION"，按以下模板调度 implementer 修复。
> 变量 `{deviations_json}` 由 MasterAgent 从 spec_review.json 的 `deviations` 数组中提取并序列化。

```
Task(prompt = """
你是算子实现工程师。请先读取你的系统指令：
Read("agents/fusion-ops/implementer/main.md")

## 任务类型
spec_review_fix（审查偏差修复）

## 知识资源（请自行读取）
- ${PLATFORM_DIR}/regbase/api_whitelist.md（ascend950）或 ${PLATFORM_DIR}/api_whitelist.md（ascend910b）
- ${PLATFORM_DIR}/pitfalls_*.md（按 deviation 涉及的主题选读）

## 平台专用文档（根据 target_soc 选择）
如果 target_soc 包含 ascend950：
- 如果 kernel_mode == "regbase"：Read("agents/fusion-ops/implementer/950-regbase.md")
  - 如果 kernel_mode == "dag"：Read("agents/fusion-ops/implementer/950-dag.md") + Read("agents/fusion-ops/implementer/950-regbase.md")
- Read("${PLATFORM_DIR}/regbase/api_reference.md")
如果 target_soc 包含 ascend910b：
- Read("${PLATFORM_DIR}/api_reference.md")

## 设计文档（请自行读取，修复必须与设计一致）
- output/{op_name}/design.md

## 审查偏差（必须逐项修复）

以下是 spec_reviewer 发现的偏差，按严重性降序排列。请逐项修复：

{deviations_json}

## 修复规则

1. **critical 偏差必须全部修复**，不可跳过
2. **warning 偏差尽量修复**，如有充分理由认为当前实现更优，在输出中说明理由
3. **api_compliance critical**（跨平台 API 混用）：必须替换为当前平台的等价 API，参考 api_whitelist.md
4. **architecture_consistency critical**（buffer/内存空间错误）：必须对齐 design.md 的内存规划章节
5. 修复后不得引入新问题：不改动无关代码，不修改 tiling 文件
6. 每个修复项说明：改了什么文件的什么位置、为什么这样改

## 算子代码目录
- {workspace_root}/{repo}/{category}/{op_name}/

## 问题记录（读写）
- output/{op_name}/op_issues.json
启动时 Read（如存在），修复后追加问题记录。

## 输出
修复后写入代码文件。同时写入修复报告：
output/{op_name}/spec_fix_report.json

报告格式：
{
  "fixes": [
    {
      "deviation_check_id": "api_compliance",
      "severity": "critical",
      "action": "replaced RegTensor with LocalTensor in kernel.h:42",
      "files_modified": ["op_kernel/example.h"]
    }
  ],
  "unfixed_warnings": [
    {
      "deviation_check_id": "...",
      "reason": "当前实现更优的理由"
    }
  ]
}

{knowledge_match_output}
""", subagent_type = "general-purpose")
```

---

## Step 4：代码验证

> **并行 dispatch**：本模板与 cross_reviewer / spec_reviewer 可在同一条消息中并行 dispatch。

```
Task(prompt = """
你是代码验证工程师。请先读取你的系统指令：
Read("agents/fusion-ops/validator.md")

## 知识资源（请自行读取）
- ${PLATFORM_DIR}/pitfalls_*.md

## 代码目录（请自行读取所有生成的文件）
- {workspace_root}/{repo}/{category}/{op_name}/

## 目标平台
- target_soc: {target_soc}

## 任务
执行完整 5 阶段验证流程：
1. Phase 1: 结构验证（validate_op.py）+ 跨文件一致性检查，发现问题直接修改代码
2. Phase 2: 检查已有 UT（Step 2.7 预生成），不足则补充生成
3. Phase 3: 生成 aclnn Example
4. Phase 4: 编译验证（ophost_test）
5. Phase 5: 执行 UT + Example + 输出验证报告

## 输出
写入：output/{op_name}/validation_report.md
""", subagent_type = "general-purpose", model = "sonnet")
```

---

## Step 6：精度测试

```
Task(prompt = """
你是算子测试用例生成与执行工程师。请先读取你的系统指令：
Read("agents/fusion-ops/tester.md")

## 知识资源（请自行读取）
- skills/ascendc-ttk/references/ttk_guide.md
- ${PLATFORM_DIR}/hardware_spec.md
- ${PLATFORM_DIR}/pitfalls_*.md
- docs/knowledge/operator_classification.md

## 参考 TTK 预置用例（请浏览格式）
- {workspace_root}/opstest/tbetoolkits/examples/case_store/op/

## 输入文件（请自行读取）
- output/{op_name}/spec.json

## 任务
1. 搜索 TTK 预置用例（{workspace_root}/opstest/ 下），如已有则复用
2. 如无预置用例，根据 spec.json 生成 TTK 兼容 CSV
3. 执行 TTK 测试（模式：{ttk_mode}，SoC：{target_soc}）
4. 解析结果，生成精度测试报告

## 输出
- CSV 写入：output/{op_name}/generated_testcases.csv
- 报告写入：output/{op_name}/precision_report.json
""", subagent_type = "general-purpose", model = "sonnet")
```

---

## 架构审查（Architect）

```
Task(prompt = """
你是架构审查者。请先读取你的系统指令：
Read("agents/fusion-ops/architect.md")

## 变更的 git diff
```diff
{git_diff_output}
```

## 变更涉及的文件（请自行 Read 全文获取上下文）
{changed_file_list}

## 变更原因
{change_reason}

## 输出
1. 按 5 个维度审查，输出审查结果
2. 写入：reviews/review_{timestamp}.json
""", subagent_type = "general-purpose", model = "sonnet")
```

---

## 精度调试：precision_debugger 调度模板

> MasterAgent 在 Step 4.4/4.5 精度测试失败后、或模式 2 精度调试循环中调度。
> `{round}` 为当前调试轮次（从 0 开始）。首轮不传 summary_path。

```
Task(prompt = """
请先读取你的系统指令：
Read("agents/fusion-ops/precision-debugger.md")

## 调试轮次
round = {round}

## 精度测试报告（请自行读取）
- output/{op_name}/precision_report.json

## 上轮修复摘要（round > 0 时读取，了解已尝试的修复）
- output/{op_name}/precision_fix_summary.json

## 代码目录（请自行读取算子源文件）
- {workspace_root}/{repo}/{category}/{op_name}/

## 设计文档（如存在，请自行读取）
- output/{op_name}/design.md
- output/{op_name}/spec.json

## 问题记录（读写）
- output/{op_name}/op_issues.json
启动时 Read（如存在），修复后追加问题记录。

## 知识资源
PLATFORM_DIR={PLATFORM_DIR}

## 输出（必须同时写两个文件）
1. 完整报告：output/{op_name}/precision_debug_report.md
2. 轻量摘要：output/{op_name}/precision_fix_summary.json

## 重要约束
- 只做分析 + 改代码 + 写报告，不要执行编译或测试（由 MasterAgent 调度）
- round > 0 时，先读 precision_fix_summary.json 的 history 数组，避免重复尝试已失败的修复
""", subagent_type = "general-purpose")
```

---

## 精度调试循环：tester 回归测试模板

> 精度调试循环中，MasterAgent 编译完成后调度 tester 执行回归测试。
> 与 Step 4.5 的初次精度测试不同：此模板强调 pre-flight 检查和 post-verify 验证。

```
Task(prompt = """
你是算子测试用例生成与执行工程师。请先读取你的系统指令：
Read("agents/fusion-ops/tester.md")

## 任务类型
precision_regression（精度调试循环中的回归测试）

## 知识资源（请自行读取）
- skills/ascendc-ttk/references/ttk_guide.md
- ${PLATFORM_DIR}/hardware_spec.md
- ${PLATFORM_DIR}/pitfalls_*.md

## 输入文件（请自行读取）
- output/{op_name}/spec.json

## 已有测试用例（优先复用，避免重新生成）
- output/{op_name}/generated_testcases.csv

## 测试方法偏好
{test_method_preference}
（空 = tester 自行决定；ttk / cannsim = 指定方式）

## 环境参数
- op_name: {op_name}
- target_soc: {target_soc}
- cann_path: {cann_path}
- vendor: {vendor}
- repo_path: {workspace_root}/{repo}

## 重要：Pre-flight 和 Post-verify 协议
本次为回归测试，必须严格执行 pre-flight（C1-C6）和 post-verify（P1-P6）检查。
详见 tester.md 中的「测试执行协议」章节。

## 输出
- 报告写入：output/{op_name}/precision_report.json
  （必须包含 preflight、postverify、provenance 字段）
""", subagent_type = "general-purpose", model = "sonnet")
```

---

## Cross Reviewer：设计交叉审查（design_review）

```
Task(prompt = """
你是产物交叉审查师。请先读取你的系统指令：
Read("agents/fusion-ops/cross-reviewer.md")

## 审查模式
review_mode = design_review

## 输入文件（请自行读取）
- output/{op_name}/spec.json
- output/{op_name}/design.md

## 问题记录（读写）
- output/{op_name}/op_issues.json

## 知识匹配（启动时运行，读取匹配到的条目）
python scripts/fusion_ops/knowledge_match.py \
  --spec output/{op_name}/spec.json \
  --design output/{op_name}/design.md \
  --platform-dir ${PLATFORM_DIR} \
  --agent cross_reviewer --top 5

## PLATFORM_DIR
${PLATFORM_DIR}

## 输出
写入：output/{op_name}/cross_review_design.json
""", subagent_type = "general-purpose")
```

---

## Cross Reviewer：代码交叉审查（code_review）

> **并行 dispatch**：本模板与 spec_reviewer / validator 可在同一条消息中并行 dispatch。

```
Task(prompt = """
你是产物交叉审查师。请先读取你的系统指令：
Read("agents/fusion-ops/cross-reviewer.md")

## 审查模式
review_mode = code_review

## 输入文件（请自行读取）
- output/{op_name}/design.md
- output/{op_name}/spec.json

## 算子代码目录（请自行读取所有实现文件）
- {workspace_root}/{repo}/{category}/{op_name}/

## 问题记录（读写）
- output/{op_name}/op_issues.json

## 知识匹配（启动时运行，读取匹配到的条目）
python scripts/fusion_ops/knowledge_match.py \
  --spec output/{op_name}/spec.json \
  --design output/{op_name}/design.md \
  --platform-dir ${PLATFORM_DIR} \
  --agent cross_reviewer --top 5

## PLATFORM_DIR
${PLATFORM_DIR}

## 输出
写入：output/{op_name}/cross_review_code.json
""", subagent_type = "general-purpose")
```

---

## Cross Reviewer：设计审查偏差修复（MasterAgent 直接执行）

> 设计审查偏差由 MasterAgent 直接修复，不再 dispatch 子 agent。
> MasterAgent 读取 cross_review_design.json，按 issues 修改 design.md。
> 参考 teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md。

---

## Modification Mode：需求分析（MasterAgent 直接执行）

> 模式 6（修改已有算子）Step 1。MasterAgent 直接执行，不 dispatch 子 agent。
> MasterAgent Read("teams/ascendc-fusion-ops-team/references/guidelines/spec-guidelines.md")，按其规则执行。
> 额外读取已有代码（_def.cpp, CMakeLists.txt, kernel 文件），理解现有接口后生成 spec.json（含 modification_context 字段）。

---

## Modification Mode：算子设计（MasterAgent 直接执行）

> 模式 6 Step 2.1。MasterAgent 直接执行，不 dispatch 子 agent。
> MasterAgent Read("teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md")，按其规则执行。
> 并行 dispatch 资料搜集子 agent（与新建模式 Step 2.1a 相同），汇总后直接写 design.md。
> design.md 必须包含"变更说明"章节：已有架构概述、变更点列表、不变点列表、新增文件列表、回归风险分析。

---

## Modification Mode：实施计划（MasterAgent 直接执行）

> 模式 6 Step 2.5。MasterAgent 直接执行，不 dispatch 子 agent。
> MasterAgent Read("teams/ascendc-fusion-ops-team/references/guidelines/planning-guidelines.md")，按其规则执行。
> 每个 Task 必须包含：操作类型（modify/create/config）+ 保护约束 + 变更内容。
> 产出：output/{op_name}/implementation_plan.md + plan_progress.json

---

## Modification Mode：per-Task 增量实现

> 模式 5 Step 3 的 per-Task 调度模板。与新建模式的 Step 3a-task / 3b-task 类似，但额外传入修改约束。

```
Task(prompt = """
你是算子实现工程师。请先读取你的系统指令：
Read("agents/fusion-ops/implementer/main.md")

## 工作模式
workflow_mode = modification
这是对已有算子的增量修改，不是从零写代码。

## 当前 Task（只执行这一个，完成后立即返回）

{task_text}

## Edit-only 协议（操作类型为 modify 时必须遵守）
- 修改前必须 Read 目标文件的完整内容，理解现有逻辑
- 只用 Edit 工具做增量修改，禁止用 Write 覆盖整个文件
- Edit 的 old_string 必须足够长以唯一定位
- 严格遵守 Task 中的"保护约束"，不改动约束指定的内容

## 操作类型为 create 时
- 可以用 Write 创建新文件

## 知识资源（写代码前必须 Read）
- ${PLATFORM_DIR}/regbase/api_reference.md（ascend950）或 ${PLATFORM_DIR}/api_reference.md（ascend910b）
- ${PLATFORM_DIR}/coding_conventions.md

## 平台专用文档
如果 target_soc 包含 ascend950：
- 如果 kernel_mode == "regbase"：Read("agents/fusion-ops/implementer/950-regbase.md")

## 输入文件（请自行读取）
- output/{op_name}/spec.json
- output/{op_name}/design.md

## 算子代码目录
- {workspace_root}/{repo}/{category}/{op_name}/

## 问题记录（读写）
- output/{op_name}/op_issues.json

## 返回格式
- 修改了哪些文件的哪些位置（标注 Edit 的 old_string 概要）
- 保护约束是否全部遵守
- 遇到的问题和决策

{knowledge_match_output}
""", subagent_type = "general-purpose")
```
