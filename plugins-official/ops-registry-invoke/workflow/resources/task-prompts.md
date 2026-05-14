# Task 调用参数详情

本文档包含主Agent调用的所有Subagent详细参数。

## 任务恢复映射表

| 中断阶段 | Subagent | 恢复说明 |
|---------|----------|---------|
| 1.1 开发准备 | `general` | 读取日志继续 |
| 1.2 需求分析 | `ascendc-ops-architect` | 读取日志继续 |
| 1.3 方案设计 | `ascendc-ops-architect` (scene: design) | 读取日志继续 |
| 1.3R 方案评审 | `ascendc-ops-architect` (scene: design-review) | 读取日志继续（失败时重跑前确认 1.3 已按 DESIGN_REVIEW 修复） |
| 黑盒用例设计 | `ascendc-ops-tester` | 读取日志继续，确认 CP1 已通过 |
| 白盒设计与用例生成 | 主 Agent 直接编排 `ascendc-whitebox-design` | 读取日志继续，确认 CP2 已通过 |
| 2-迭代一-A1-Main | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代一-A2 | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代一-B | `ascendc-ops-tester` | 读取日志继续 |
| 2-迭代二-A1-Main | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代二-A2 | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代二-B | `ascendc-ops-tester` | 读取日志继续 |
| 2-迭代三-A1-Main | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代三-A2 | `ascendc-ops-developer` | 读取日志继续 |
| 2-迭代三-B | `ascendc-ops-tester` | 读取日志继续 |
| 2-汇合验证 | `ascendc-ops-developer` | 读取日志继续 |
| 2-测试工程师验收 | `ascendc-ops-tester` | 读取日志继续 |
| 3.0 测试分支汇合并执行 | `ascendc-ops-tester` | 读取日志继续，确认基础用例验收已完成 |
| 3.1 性能验收 | `ascendc-ops-developer` | 读取日志继续 |
| 4.1 文档与示例 | `general` | 读取日志继续 |
| 4.2 代码检视 | `ascendc-ops-reviewer` | 读取日志继续 |
| 4.3 开发总结 | `general` | 读取日志继续 |

## 开发日志记录原则

所有 Subagent 更新 LOG.md 时遵循：
- **只记结论**：状态变化、关键决策用 1-2 行摘要
- **问题另存**：满足以下任一条件时，**必须**创建 `./issues/issue_{YYYYMMDD}_{关键词}_序号.md`（如 `issue_20260403_opbuild-dt-float16_01.md`）：
  - 排查过程超过 2 轮尝试
  - 涉及底层 API 行为与文档不符
  - 可能复现或需要后续跟进

- **简单问题无需创建 issue**：
  - 命令拼写错误、文档查看遗漏
  - 1 次尝试即解决的环境配置问题
  - 明显的代码笔误
- **日志只放链接**：LOG.md 中只记录问题摘要 + issue 链接
- **不放代码**：代码片段放 commit 或设计文档
- **不放结果**：测试结果放 `./tests/reports/` 目录

## Subagent 日志摘要输出要求

每个 Subagent 任务完成后，必须在输出末尾追加【日志摘要】段落，格式如下：

```markdown
---
## 日志摘要（供主 Agent 写入 LOG.md）
- **状态**: ✅完成 / ❌失败
- **关键结论**: 1 行摘要
- **新增文件**: 相对路径列表
- **问题**:
  - 简单问题（1 行可描述）：直接写解决方案
  - 复杂问题：必须已创建 `./issues/issue_{YYYYMMDD}_{关键词}_序号.md`（如 `issue_20260403_opbuild-dt-float16_01.md`），此处只放链接
```

**注意**：Subagent 不直接修改 LOG.md，由主 Agent 汇总后按模板结构更新。
**强制**：如有复杂问题但 issue 文件不存在，主 Agent 必须拒绝该日志摘要并要求 Subagent 创建。

**主 Agent Git 操作**：基于日志摘要中的「新增文件」列表执行 `git add` + `git commit`，Checkpoint 点额外执行 `git tag`（详见 [SKILL.md](../SKILL.md) 各阶段「Git 操作」段）。

## 工作流 Trace 事件记录

主 Agent 必须用 `observe-workflow.py` 记录关键事件链，供另一个终端实时观测流程是否跳步或顺序错误。trace 文件为 `operators/{operator_name}/tests/reports/workflow_trace.jsonl`。外部观察终端必须同时写入算子目录外的 audit log，默认路径为 `/tmp/ops-registry-observer/{operator_name}.audit.jsonl`。

启动哨兵：主 Agent 确定 `{operator_name}` 后，第一项持久化 workflow 动作必须是创建 `operators/{operator_name}/tests/reports/` 并记录 `workflow.start`。`workflow.start` 必须是 trace 第 1 条事件；如果 trace 不存在或第一条不是 `workflow.start`，必须从干净算子目录重启 workflow，不得补写报告绕过。

调度链约束：
- CP1 通过后先记录 `cp1.approved`，再记录 `blackbox_design.start`，然后调用 `ascendc-ops-tester` 的 `scene: blackbox-design`；主 Agent 不得直接调用 `ascendc-st-design`。
- CP2 通过后先记录 `cp2.approved`，然后主 Agent 直接编排 `ascendc-whitebox-design`；不得通过 `ascendc-ops-tester` 间接转派白盒。
- 基础用例验收通过后先记录 `basic_acceptance.pass`，随后必须记录并执行 `test_branch_merge.start/pass`，再进入 CP3 验证。

外部观测命令：

```bash
mkdir -p /tmp/ops-registry-observer
python3 plugins-official/ops-registry-invoke/workflow/resources/observe-workflow.py watch operators/{operator_name} --stage cp3 --follow --audit-log /tmp/ops-registry-observer/{operator_name}.audit.jsonl
```

关键事件命令按流程顺序记录：

```bash
python3 plugins-official/ops-registry-invoke/workflow/resources/observe-workflow.py emit operators/{operator_name} workflow.start --actor main_agent --status passed
python3 plugins-official/ops-registry-invoke/workflow/resources/observe-workflow.py emit operators/{operator_name} cp1.approved --actor user --status passed
python3 plugins-official/ops-registry-invoke/workflow/resources/observe-workflow.py emit operators/{operator_name} blackbox_design.start --actor ascendc-ops-tester --skill-name ascendc-st-design --status started
python3 plugins-official/ops-registry-invoke/workflow/resources/observe-workflow.py emit operators/{operator_name} blackbox_design.pass --actor ascendc-ops-tester --skill-name ascendc-st-design --status passed
python3 plugins-official/ops-registry-invoke/workflow/resources/observe-workflow.py emit operators/{operator_name} code_dev.iter3.pass --actor main_agent --status passed
python3 plugins-official/ops-registry-invoke/workflow/resources/observe-workflow.py emit operators/{operator_name} cp2.approved --actor user --status passed
python3 plugins-official/ops-registry-invoke/workflow/resources/observe-workflow.py emit operators/{operator_name} whitebox_design.start --actor main_agent --skill-name ascendc-whitebox-design --status started
python3 plugins-official/ops-registry-invoke/workflow/resources/observe-workflow.py emit operators/{operator_name} whitebox_design.pass --actor main_agent --skill-name ascendc-whitebox-design --status passed
python3 plugins-official/ops-registry-invoke/workflow/resources/observe-workflow.py emit operators/{operator_name} basic_acceptance.pass --actor ascendc-ops-tester --status passed
python3 plugins-official/ops-registry-invoke/workflow/resources/observe-workflow.py emit operators/{operator_name} test_branch_merge.start --actor ascendc-ops-tester --status started
python3 plugins-official/ops-registry-invoke/workflow/resources/observe-workflow.py emit operators/{operator_name} test_branch_merge.pass --actor ascendc-ops-tester --status passed
```

CP2 前必须执行 `validate-workflow-state.py operators/{operator_name} --stage cp2 --require-trace --observer-audit-log /tmp/ops-registry-observer/{operator_name}.audit.jsonl`；CP3 前必须执行 `validate-workflow-state.py operators/{operator_name} --stage cp3 --require-trace --observer-audit-log /tmp/ops-registry-observer/{operator_name}.audit.jsonl`。trace 缺失、audit log 缺失或位于算子目录内、hash 链被改、黑盒/白盒 actor 或 skill 错误、白盒早于 CP2、测试分支汇合早于基础验收、关键事件在同一观察快照中批量出现时，不得进入对应确认点。

黑盒 `provenance.json` 必须使用结构化 schema。禁止使用旧格式的字符串数组 `required_steps` 或字典 `outputs`。最小结构如下，`sha256` 必须来自当前文件内容：

```json
{
  "schema_version": 1,
  "status": "passed",
  "skill_name": "ascendc-st-design",
  "skill_source": "ops/ascendc-st-design/SKILL.md",
  "skill_sha256": "<sha256>",
  "invoked_by": "ascendc-ops-tester",
  "scene": "blackbox-design",
  "required_steps": [
    {"name": "requirements_read", "status": "passed"},
    {"name": "case_generation", "status": "passed"},
    {"name": "coverage_review", "status": "passed"}
  ],
  "output_paths": [
    {"path": "tests/st/case_manifest.json", "sha256": "<sha256>"},
    {"path": "tests/st/results/st_dev_result.json", "sha256": "<sha256>"}
  ]
}
```

白盒 `provenance.json` 必须使用结构化 schema。`invoked_by` 固定为 `main_agent`，不得写 `ascendc-ops-tester`：

```json
{
  "schema_version": 1,
  "status": "passed",
  "skill_name": "ascendc-whitebox-design",
  "skill_source": "ops/ascendc-whitebox-design/SKILL.md",
  "skill_sha256": "<sha256>",
  "invoked_by": "main_agent",
  "scene": "whitebox-design",
  "required_steps": [
    {"name": "path_analysis", "status": "passed"},
    {"name": "param_definition", "status": "passed"},
    {"name": "test_design", "status": "passed"},
    {"name": "case_generation", "status": "passed"},
    {"name": "pytest_generation", "status": "passed"},
    {"name": "pytest_execution", "status": "passed"}
  ],
  "output_paths": [
    {"path": "tests/whitebox/cases.json", "sha256": "<sha256>"},
    {"path": "tests/whitebox/results/pytest_collect.json", "sha256": "<sha256>"},
    {"path": "tests/whitebox/results/pytest_result.json", "sha256": "<sha256>"}
  ]
}
```

**拒绝恢复流程**：
1. 主 Agent 检查 Subagent 【日志摘要】中的问题链接
2. 如 issue 文件不存在，通知 Subagent 创建
3. Subagent 创建 issue 文件后重新输出日志摘要
4. 主 Agent 确认 issue 文件存在后写入 LOG.md
5. 最多重试 2 次，超过后主 Agent 使用 **Write 工具直接创建** issue 文件（基于日志摘要内容，调用 `general` subagent）

## 报告格式通用规范

所有验收报告必须包含以下字段，供主 Agent 解析判断：

```markdown
**状态**: ✅通过 / ❌失败

**验证摘要**:
| 验证项 | 结果 | 详情 |
|-------|------|------|
| ... | 通过/失败 | ... |

**关键指标**:
- 总用例数: X
- 通过数: Y
- 失败数: Z
- 通过率: X%

**失败用例**（如有）:
- 列出失败的测试用例及原因
```

**⚠️ 重要约束**：
- 如有失败用例，状态必须标记为 `❌失败`，禁止标记为 `✅通过`
- 仅编译通过不等于验证通过，必须实际运行测试

---

## 1.1 开发准备

```
Task 调用参数：
{
  "description": "开发准备",
  "subagent_type": "general",
  "prompt": "
执行开发准备任务。

【输入】
- 用户原始需求：{用户输入}
- 算子名称：{operator_name} (snake_case 风格，文档和测试 fixture 不写入具体算子名)
- 环境检查指南：使用 ascendc-env-check skill

【输出】
- 开发日志：operators/{operator_name}/docs/LOG.md
- 问题目录：operators/{operator_name}/issues/

【验收标准】
- 开发日志文件已创建
- 问题目录已创建
- 用户原始需求已完整记录
- 环境检查已执行（使用 ascendc-env-check skill，芯片号、CANN包版本、路径、NPU设备信息等已记录）
  "
}
```

## 1.2 需求分析

```
Task 调用参数：
{
  "description": "需求分析",
  "subagent_type": "ascendc-ops-architect",
  "prompt": "
scene: requirement-analysis

执行需求分析任务。

【输入】
- 用户原始需求：从开发日志 operators/{operator_name}/docs/LOG.md 读取
- 算子名称：{operator_name}

【输出】
- 需求分析文档：operators/{operator_name}/docs/REQUIREMENTS.md
- aclnnAPI 接口文档：operators/{operator_name}/docs/aclnn{OperatorName}.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 需求文档包含：算子功能描述、数学公式、输入输出规格、支持数据类型、精度要求、芯片类型、可行性评估
- aclnnAPI 接口文档包含：产品支持情况、功能说明、函数原型、参数说明、返回值、约束说明（调用示例占位）
- 日志摘要已输出
  "
}
```

## 1.3 方案设计

```
Task 调用参数：
{
  "description": "方案设计",
  "subagent_type": "ascendc-ops-architect",
  "prompt": "
scene: design

执行方案设计任务。

【输入】
- 需求分析文档：operators/{operator_name}/docs/REQUIREMENTS.md
- 算子目录：operators/{operator_name}/

【输出】
- 详细设计文档：operators/{operator_name}/docs/DESIGN.md
- 迭代执行计划：operators/{operator_name}/docs/PLAN.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
1. 详细设计文档包含：Tiling策略规划、Kernel模板选择、数据类型支持方案、API映射方案、数据流设计、内存管理策略
2. 迭代执行计划包含：迭代计划、迭代目标、迭代结果判定规则
3. 日志摘要已输出
  "
}
```

## 1.3R 方案评审

```
Task 调用参数：
{
  "description": "方案设计评审",
  "subagent_type": "ascendc-ops-architect",
  "prompt": "
scene: design-review

执行方案设计评审任务（CP1 前置、不触达用户）。

评审方法论、评审维度、报告格式、强制规则详见 `ascendc-ops-architect` Agent 定义中的场景三。

【输入】
- 需求文档：operators/{operator_name}/docs/REQUIREMENTS.md
- 详细设计文档：operators/{operator_name}/docs/DESIGN.md
- 迭代执行计划：operators/{operator_name}/docs/PLAN.md

【输出】
- 方案评审报告：operators/{operator_name}/docs/DESIGN_REVIEW.md
- 日志摘要：输出到响应末尾（格式见本文档顶部『Subagent 日志摘要输出要求』）

【主 Agent 处理规则】（供调用方参考、非本任务执行项）
- 状态=✅ → 进入 CP1 用户确认
- 状态=❌ → 主 Agent 自动回调 architect (scene: design) 按 DESIGN_REVIEW.md 修订 DESIGN.md，修订后重跑 1.3R；最多重试 2 次
- 禁止把 ❌ 报告直接抛给用户
  "
}
```

## 黑盒用例设计

```
Task 调用参数：
{
  "description": "黑盒用例设计",
  "subagent_type": "ascendc-ops-tester",
  "prompt": "
scene: blackbox-design

执行黑盒用例设计任务。

【输入】
- 需求分析文档：operators/{operator_name}/docs/REQUIREMENTS.md
- ACLNN 接口文档：operators/{operator_name}/docs/aclnn{OperatorName}.md
- 详细设计文档：operators/{operator_name}/docs/DESIGN.md

【输出】
- 测试设计文档：operators/{operator_name}/docs/TEST.md
- 黑盒用例：operators/{operator_name}/tests/st/testcases/
- 覆盖报告：operators/{operator_name}/tests/st/design/
- 黑盒 provenance：operators/{operator_name}/tests/st/design/provenance.json（结构化 schema，`invoked_by=ascendc-ops-tester`）
- 日志摘要：输出到响应末尾（格式见\"Subagent 日志摘要输出要求\"）

【验收标准】
- L0/L1/L2 黑盒用例已生成
- 正常、边界、异常场景均有覆盖
- 精度标准已从 REQUIREMENTS.md 读取并写入 TEST.md
- provenance.json 已按结构化 schema 写入 status、skill_source、skill_sha256、scene、required_steps 对象列表和 output_paths 哈希列表
- 日志摘要已输出
  "
}
```

## 新算子开发

```
Task 调用参数：
{
  "description": "迭代 {N} 新算子开发",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
执行 迭代 {N} 新算子开发任务。

【输入】
- 详细设计文档：operators/{operator_name}/docs/DESIGN.md
- 算子目录：operators/{operator_name}/

【输出】
- 算子代码：operators/{operator_name}/（Kernel、Tiling、aclnn等）
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 自定义算子包编译通过
- Kernel二进制成功生成
- 日志摘要已输出
  "
}
```

## A2-UT开发

```
Task 调用参数：
{
  "description": "迭代 {N} UT开发",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
UT开发

执行 迭代 {N} UT开发任务。

【输入】
- 详细设计文档：operators/{operator_name}/docs/DESIGN.md
- 算子目录：operators/{operator_name}/（已编译通过）

【输出】
- UT用例：operators/{operator_name}/tests/ut/
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 迭代一：核心路径UT通过
- 迭代二：Tiling分支UT覆盖达标
- 迭代三：UT全覆盖且无回归
- 日志摘要已输出
  "
}
```

## B-ST测试工程开发

```
Task 调用参数：
{
  "description": "迭代 {N} C++ ST测试工程开发",
  "subagent_type": "ascendc-ops-tester",
  "prompt": "
scene: test-development

执行 迭代 {N} C++ ST测试工程开发任务。

【输入】
- 需求文档（含ACLNN接口定义）：operators/{operator_name}/docs/REQUIREMENTS.md
- 测试设计文档：operators/{operator_name}/docs/TEST.md
- 测试用例：operators/{operator_name}/tests/st/testcases/（L0/L1/L2 CSV，按实际文件名读取）
- 算子目录：operators/{operator_name}/

【输出】
- C++ ST测试工程：operators/{operator_name}/tests/st/
  - test_aclnn_${op_name}.cpp
  - CMakeLists.txt
  - run.sh
  - case_coverage.md（记录 CSV `case_id` 到 C++ 用例/UT 路由的覆盖关系）
  - case_manifest.json（从 L0/L1/L2 CSV 规范化生成，记录 required、level、accepted_routes）
  - results/st_dev_result.json（开发期执行证据，逐条记录 case_id、status、route、smoke_only）
  - design/provenance.json（结构化 schema，记录 `ascendc-st-design` 调用来源、required_steps 对象列表、output_paths 哈希列表）
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 迭代一：L0 CSV 中的标准用例已实现，Mock编译+CPU Golden自测通过，case_manifest.json 与 CSV L0 case_id 一致，st_dev_result.json 覆盖 L0 required case_id
- 迭代二：L0 + L1 CSV 中的功能/精度用例已实现，case_manifest.json 与 CSV 累计 case_id 一致，st_dev_result.json 覆盖累计 required case_id
- 迭代三：L0/L1/L2 CSV 全量用例已执行或路由验证，case_manifest.json 与全量 CSV case_id 一致，st_dev_result.json 覆盖全量 required case_id，case_coverage.md 中全量未覆盖数 = 0
- L2 异常用例如不适合在 ST 中直接执行，必须路由到 UT/Host 参数校验，并在 case_coverage.md 写明证据报告路径
- Mock 结果如果没有调用待测 registry 工程实现，必须在 result JSON 中标记 `smoke_only: true`，不得计入有效通过数
- provenance.json 必须声明 `status=passed`、`skill_name=ascendc-st-design`、`skill_source=ops/ascendc-st-design/SKILL.md`、`skill_sha256`、`invoked_by=ascendc-ops-tester`、`scene=blackbox-design`，并用对象列表 `required_steps` 和 `output_paths` 为 `case_manifest.json` 与 `st_dev_result.json` 记录 sha256；哈希不一致时不得输出通过结论
- 日志摘要已输出

⚠️ **注意**：不得只硬编码少量 L0 用例后声明 B 轨道完成。所有 C++ 测试用例名称或日志必须包含来源 `case_id`，便于验收阶段比对 CSV 与实际执行结果。
  "
}
```

## 白盒设计与用例生成

```
主 Agent 直接编排参数：
skill: ascendc-whitebox-design

执行完整白盒流程，生成最终 cases 和 pytest。不得通过 `ascendc-ops-tester` 间接调用。

【输入】
- 算子目录：operators/{operator_name}/
- 源码路径：operators/{operator_name}/op_host/ 和 operators/{operator_name}/op_kernel/
- 目标平台：优先读取 REQUIREMENTS.md 或 DESIGN.md，缺失时默认 ascend950
- 覆盖档位：medium
- 输出目录：operators/{operator_name}/tests/whitebox/
- Step 4 闸门：本主工作流已要求一次跑完整流程，允许生成 cases.json、coverage_report.json、review_report.json 和 test_{op_name}.py

【输出】
- operators/{operator_name}/tests/whitebox/path_list.json
- operators/{operator_name}/tests/whitebox/param_def.json
- operators/{operator_name}/tests/whitebox/test_design.md
- operators/{operator_name}/tests/whitebox/verification_report.json
- operators/{operator_name}/tests/whitebox/cases.json
- operators/{operator_name}/tests/whitebox/coverage_report.json
- operators/{operator_name}/tests/whitebox/review_report.json
- operators/{operator_name}/tests/whitebox/test_{op_name}.py
- operators/{operator_name}/tests/whitebox/provenance.json
- operators/{operator_name}/tests/whitebox/results/pytest_collect.json
- operators/{operator_name}/tests/whitebox/results/pytest_result.json
- 主 Agent 汇总白盒执行摘要到 LOG.md

【验收标准】
- verification_report.json 存在且状态通过，未列出阻塞 fail
- cases.json、coverage_report.json、review_report.json 已生成，medium 档位下 cases.json 用例数不得少于 50
- provenance.json 必须声明 `status=passed`、`skill_name=ascendc-whitebox-design`、`skill_source=ops/ascendc-whitebox-design/SKILL.md`、`skill_sha256`、`invoked_by=main_agent`、`scene=whitebox-design`，并用对象列表 `required_steps` 和 `output_paths` 为 `cases.json`、`pytest_collect.json`、`pytest_result.json` 记录 sha256；不得由 `ascendc-ops-tester` 间接转派生成
- coverage_report.json 中 pairwise 平均覆盖率不得低于 95%，review_report.json 中 blocking_issues 必须为 0
- python -m py_compile test_{op_name}.py 通过
- pytest --collect-only test_{op_name}.py 通过，并生成 pytest_collect.json；收集到的 case_id 必须与 cases.json 中启用 case_id 动态一致
- pytest test_{op_name}.py 通过，并生成 pytest_result.json；通过的 case_id 必须覆盖 cases.json 中全部启用 case_id
- 不能把 cases.json 的条目数直接写成白盒通过数；Markdown 报告数字必须来自 pytest_collect.json / pytest_result.json
- 白盒设计必须由主 Agent 直接编排完成，不得通过 `ascendc-ops-tester` 间接转派
```

## 联调验证

```
Task 调用参数：
{
  "description": "迭代 {N} 联调验证",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
执行 迭代 {N} 联调验证任务。

【输入】
- 算子目录：operators/{operator_name}/
- 迭代编号：{N}

【输出】
- 联调验证报告：operators/{operator_name}/tests/reports/iter{N}-integration-report.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【报告格式】（必须包含以下字段）
```
**状态**: ✅通过 / ❌失败

**验证摘要**:
| 验证项 | 结果 | 详情 |
|-------|------|------|
| UT验证 | 通过/失败 | 通过率: X% |
| ST验证 | 通过/失败 | 通过率: X% |
| 前序回归 | 通过/失败/不适用 | - |

**关键指标**:
- UT 总用例数: X, 通过: Y, 失败: Z
- ST 总用例数: X, 通过: Y, 失败: Z
- ST 通过率: X%
```

【验收标准】
1. UT验证和ST验证通过（NPU结果与golden数据比对）
2. 当前迭代用例通过（迭代1/2：增量用例；迭代3：全量）
3. 前序迭代用例无回归（仅迭代2/3需要）
4. 日志摘要已输出

⚠️ **仅编译通过不等于验证通过，必须实际运行测试并确认通过率 = 100%**
  "
}
```

## 测试工程师验收

```
Task 调用参数：
{
  "description": "迭代 {N} 测试工程师验收",
  "subagent_type": "ascendc-ops-tester",
  "prompt": "
scene: test-execution

执行 迭代 {N} 测试工程师验收任务。

【测试方式】使用 **C++ 原生测试**（快速验证）
- 执行命令：cd operators/{operator_name}/tests/st && bash run.sh --real
- 如脚本不支持 --real，必须记录实际执行命令、NPU/ACLNN 调用证据和原因；仅 Mock 结果不得作为迭代三验收通过依据

【输入】
- 算子目录：operators/{operator_name}/
- 迭代编号：{N}
- 汇合验证结果：operators/{operator_name}/tests/reports/iter{N}-integration-report.md
- 测试设计文档：operators/{operator_name}/docs/TEST.md
- 黑盒 CSV 用例：operators/{operator_name}/tests/st/testcases/
- B 轨道覆盖清单：operators/{operator_name}/tests/st/case_coverage.md
- 黑盒 manifest：operators/{operator_name}/tests/st/case_manifest.json

【输出】
- 迭代验收报告：operators/{operator_name}/tests/reports/iter{N}-acceptance-report.md
- 黑盒真实执行证据：operators/{operator_name}/tests/st/results/st_real_result.json
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【报告格式】（必须包含以下字段）
```
**状态**: ✅通过 / ❌失败

**验收摘要**:
| 验收项 | 结果 | 详情 |
|-------|------|------|
| 用例覆盖 | 通过/失败 | 覆盖率: X% |
| ST通过率 | 通过/失败 | 通过率: X% (Y/Z) |
| 回归测试 | 通过/失败/不适用 | 通过率: X% |
| 黑盒CSV覆盖 | 通过/失败 | 期望: X, 执行: Y, 路由验证: Z, 缺口: N |

**关键指标**:
- 总用例数: X
- 通过数: Y
- 失败数: Z
- 通过率: X%
- CSV case_id 总数: X
- 已执行 case_id 数: Y
- 路由验证 case_id 数: Z
- 未覆盖 case_id 数: N
```

【验收标准】
- 迭代一：L0 CSV 用例覆盖完整，ST通过率 = 100%
- 迭代二：L0 + L1 CSV 用例覆盖完整，多shape/TilingKey分支覆盖达标，累计通过率 = 100%
- 迭代三：L0/L1/L2 CSV 全量 required case_id 均已执行或路由验证，st_real_result.json 覆盖 case_manifest.json 中全部 required case_id，累计通过率 = 100%（无回归）
- 迭代三报告写为通过前，必须执行 `python3 plugins-official/ops-registry-invoke/workflow/resources/validate-workflow-state.py operators/{operator_name} --stage cp2 --require-trace --observer-audit-log /tmp/ops-registry-observer/{operator_name}.audit.jsonl`；若输出不是 `STATUS: PASSED`，验收报告状态必须为 ❌失败，并粘贴验证器错误摘要
- 如果实际执行日志无法列出 case_id，或 case_manifest.json / st_dev_result.json / st_real_result.json 与 CSV 不一致，报告状态必须为 ❌失败
- 仅执行 L0 或只存在 iter1 报告时，不得声明基础用例验收通过
- 日志摘要已输出
  "
}
```

---

## 3.0 测试分支汇合并执行

```
Task 调用参数：
{
  "description": "测试分支汇合并执行",
  "subagent_type": "ascendc-ops-tester",
  "prompt": "
scene: test-branch-merge-exec

执行基础用例验收后的测试分支汇合并执行任务。

【输入】
- 算子目录：operators/{operator_name}/
- 基础用例验收报告：operators/{operator_name}/tests/reports/iter3-acceptance-report.md
- 黑盒测试设计：operators/{operator_name}/docs/TEST.md
- 黑盒用例目录：operators/{operator_name}/tests/st/testcases/
- 黑盒覆盖清单：operators/{operator_name}/tests/st/case_coverage.md
- 黑盒 manifest：operators/{operator_name}/tests/st/case_manifest.json
- 黑盒真实执行证据：operators/{operator_name}/tests/st/results/st_real_result.json
- 白盒目录：operators/{operator_name}/tests/whitebox/
- 工作流 trace：operators/{operator_name}/tests/reports/workflow_trace.jsonl
- 外部观察 audit log：/tmp/ops-registry-observer/{operator_name}.audit.jsonl

【输出】
- 测试分支汇合执行报告：operators/{operator_name}/tests/reports/test-branches-merge-exec-report.md
- 流程 provenance 汇总：operators/{operator_name}/tests/reports/process_provenance.json
- 证据索引：operators/{operator_name}/tests/reports/evidence_index.json
- 日志摘要：输出到响应末尾（格式见\"Subagent 日志摘要输出要求\"）

【报告格式】（必须包含以下字段）
**状态**: ✅通过 / ❌失败

**汇总摘要**:
| 验收项 | 结果 | 详情 |
|-------|------|------|
| 基础用例验收 | 通过/失败 | iter3-acceptance-report.md |
| 黑盒测试分支 | 通过/失败/未执行 | L0/L1/L2 case_id 执行、路由和缺口 |
| 白盒测试分支 | 通过/失败/未执行 | cases.json、pytest 收集/执行、review 结论 |

**关键指标**:
- 基础用例通过率: X%
- 黑盒 required case_id 总数: N, 执行通过: M, 失败: F, 未覆盖: K（N/M/F/K 均从 case_manifest.json 与 st_real_result.json 动态计算）
- 白盒启用 case_id 总数: N, pytest 收集: M, pytest 通过: P, 失败: F, 未执行: K（N/M/P/F/K 均从 cases.json、pytest_collect.json、pytest_result.json 动态计算）
- 产物完整性: iter3-acceptance-report.md / TEST.md / case_coverage.md / case_manifest.json / st_real_result.json / st/design/provenance.json / cases.json / coverage_report.json / review_report.json / test_{op_name}.py / whitebox/provenance.json / pytest_collect.json / pytest_result.json / process_provenance.json / evidence_index.json / workflow_trace.jsonl

【验收标准】
- 基础用例验收报告状态为 ✅通过
- 黑盒 L0/L1/L2 CSV 均存在，CSV 总用例数 > 0，case_manifest.json 与 CSV case_id 集合一致，st_real_result.json 覆盖全部 required case_id
- 白盒 path_list.json、param_def.json、test_design.md、verification_report.json、cases.json、coverage_report.json、review_report.json、test_{op_name}.py 均存在，medium 档位下 cases.json 用例数不得少于 50
- coverage_report.json 中 pairwise 平均覆盖率不得低于 95%，verification_report.json/review_report.json 必须为通过，blocking_issues 必须为 0
- py_compile 与 pytest collect-only 通过；pytest_collect.json 的 case_id 必须与 cases.json 中启用 case_id 一致，pytest_result.json 的通过 case_id 必须覆盖全部启用 case_id
- process_provenance.json 必须列出 `tests/st/design/provenance.json` 和 `tests/whitebox/provenance.json`，并记录 sha256；两份 provenance 的 skill_name、invoked_by、required_steps 和关键输出哈希必须通过验证器校验
- workflow_trace.jsonl 必须记录到 `test_branch_merge.pass`，且 `whitebox_design.start/pass` 为 `main_agent + ascendc-whitebox-design`；外部 audit log 必须证明这些事件按观察顺序逐步出现，而不是同一快照批量补写
- 黑盒或白盒产物缺失、仅执行 L0、只有 iter1/iter2 验收报告、白盒 cases.json 缺失时，状态必须为 ❌失败
- 如存在失败项或未覆盖项，状态必须为 ❌失败
- 环境导致无法执行时，必须记录环境原因和未执行数量；未执行项不得计入通过数
- evidence_index.json 必须列出 case_manifest.json、st_real_result.json、pytest_collect.json、pytest_result.json、process_provenance.json，并给出与这些证据一致的动态汇总
- 报告初稿生成后必须执行 `python3 plugins-official/ops-registry-invoke/workflow/resources/validate-workflow-state.py operators/{operator_name} --stage cp3 --require-trace --observer-audit-log /tmp/ops-registry-observer/{operator_name}.audit.jsonl`；若输出不是 `STATUS: PASSED`，必须将报告状态改为 ❌失败，并粘贴验证器错误摘要
- 日志摘要已输出
  "
}
```

## 3.1 性能达标验收

```
Task 调用参数：
{
  "description": "性能达标验收",
  "subagent_type": "ascendc-ops-developer",
  "prompt": "
执行性能达标验收任务。

【输入】
- 算子目录：operators/{operator_name}/
- 需求分析文档：operators/{operator_name}/docs/REQUIREMENTS.md

【输出】
- 最终性能验收报告：operators/{operator_name}/docs/performance-report.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【报告格式】（必须包含以下字段）
```
**状态**: ✅通过 / ❌失败

**性能摘要**:
| 指标 | 目标值 | 实际值 | 达标 |
|------|-------|-------|------|
| 吞吐量 | X GFLOPS | Y GFLOPS | 是/否 |
| 延迟 | X ms | Y ms | 是/否 |

**性能分析**:
- 理论算力利用率: X%
- 内存带宽利用率: X%
```

【验收标准】
- 性能符合预期或达到对标水平
- 日志摘要已输出
  "
}
```

## 4.1 文档与示例

```
Task 调用参数：
{
  "description": "文档与示例生成",
  "subagent_type": "general",
  "prompt": "
执行文档与示例生成任务。

【输入】
- 算子目录：operators/{operator_name}/
- 需求分析文档：operators/{operator_name}/docs/REQUIREMENTS.md
- 详细设计文档：operators/{operator_name}/docs/DESIGN.md
- aclnnAPI 接口文档：operators/{operator_name}/docs/aclnn{OperatorName}.md

【输出】
- 算子 README：operators/{operator_name}/README.md
- 调用示例代码：operators/{operator_name}/examples/test_aclnn_{operator_name}.cpp
- 调用示例代码：operators/{operator_name}/examples/test_geir_{operator_name}.cpp
- 构建脚本：operators/{operator_name}/examples/CMakeLists.txt
- 运行脚本：operators/{operator_name}/examples/run.sh
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- README.md 包含：产品支持情况、功能说明、参数说明、约束说明、调用说明（样例链接指向 examples/）
- examples/test_aclnn_{operator_name}.cpp 已生成，能正确编译并运行通过
- examples/test_geir_{operator_name}.cpp 已生成，能正确编译并运行通过
- 日志摘要已输出
  "
}
```

## 4.2 代码检视

```
Task 调用参数：
{
  "description": "代码检视",
  "subagent_type": "ascendc-ops-reviewer",
  "prompt": "
执行代码检视任务。

【输入】
- 算子目录：operators/{operator_name}/
- 设计文档：operators/{operator_name}/docs/

【输出】
- 代码检视报告：operators/{operator_name}/docs/review-report.md
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 检查代码规范、与设计文档一致性、潜在问题和风险点
- 日志摘要已输出
  "
}
```

## 4.3 开发总结

```
Task 调用参数：
{
  "description": "开发总结",
  "subagent_type": "general",
  "prompt": "
执行开发总结任务。

【输入】
- 算子目录：operators/{operator_name}/

【输出】
- 更新后的 LOG.md
- 更新后的 aclnnAPI 接口文档（补充调用示例代码）
- 日志摘要：输出到响应末尾（格式见"Subagent 日志摘要输出要求"）

【验收标准】
- 开发日志刷新完整
- aclnnAPI 接口文档中的调用示例已补充完整
- 日志摘要已输出
  "
}
```
