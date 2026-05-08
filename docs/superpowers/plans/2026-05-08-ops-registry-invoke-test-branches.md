# Ops Registry Invoke Test Branches Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the ops-registry-invoke workflow changes described in `docs/superpowers/specs/2026-05-08-ops-registry-invoke-test-branches-design.md`.

**Architecture:** Keep the existing primary-agent orchestration model. Add a CP1-post black-box branch, a CP2-post white-box branch, and a post-basic-acceptance merge-and-execute gate before CP3; extend existing tester responsibilities instead of adding a new agent.

**Tech Stack:** Markdown workflow docs, Mermaid diagrams, CANNBot agent/task prompt conventions, repository shell test suite.

---

## File Structure

- Modify `plugins-official/ops-registry-invoke/workflow/SKILL.md`
  - Owns the user-facing workflow, phase gates, branch ordering, and checkpoint wording.
- Modify `plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md`
  - Owns subagent invocation payloads and resume mapping.
- Modify `plugins-official/ops-registry-invoke/agents/ascendc-ops-tester.md`
  - Owns tester scenes and declared skills.
- Modify `plugins-official/ops-registry-invoke/workflow/resources/data-flow.md`
  - Owns input/output paths, report names, and tag mapping.
- Modify `plugins-official/ops-registry-invoke/workflow/resources/development-log-template.md`
  - Owns LOG.md progress rows, recovery fields, and deliverable tracking.
- Modify `plugins-official/ops-registry-invoke/workflow/resources/error-handling.md`
  - Owns retry and CP3 blocking rules.
- Test through existing repository checks only; no new executable framework is required.

---

### Task 1: Update Main Workflow Ordering

**Files:**
- Modify: `plugins-official/ops-registry-invoke/workflow/SKILL.md:48`

- [ ] **Step 1: Replace the overall Mermaid flow**

Replace the current `### 总体流程` Mermaid block with:

````markdown
```mermaid
graph LR
    A[阶段一<br/>需求与设计] --> CP1{⛔CP1确认}
    CP1 --> B[阶段二<br/>开发]
    B --> CP2{⛔CP2确认}
    WB[C-Whitebox<br/>ascendc-whitebox-design]
    BB[1.4B 黑盒用例<br/>ascendc-st-design] --> TM[测试分支<br/>汇合并执行]
    WB --> TM
    CP2 --> BA[基础用例<br/>验收]
    BA --> TM
    TM -->|⚪CP3确认| D[3.1性能验收]
    TM -->|跳过| E[阶段四<br/>上库]
    D -->|⚪CP4确认| E
    E -->|⚪CP5确认| F[✅ 完成]

    CP1 -.新增并行.-> BB
    CP2 -.新增.-> WB
    WB -.未通过回到.-> B

    style BB fill:#dcfce7
    style WB fill:#dcfce7
    style TM fill:#dcfce7
    style F fill:#4caf50
```
````

- [ ] **Step 2: Update checkpoint descriptions**

Replace the CP descriptions with:

```markdown
**确认点说明**：
- CP1：需求分析后确认进入设计；CP1 通过后同步启动黑盒用例分支
- CP2：设计完成后确认进入开发；CP2 通过后启动 C-Whitebox 分支和基础用例验收准备
- CP3：基础用例验收完成，且黑盒/白盒测试分支汇合并执行后，确认是否继续性能验收
- CP4：性能验收后确认进入上库（仅当执行性能验收时）
- CP5：代码检视后确认
```

- [ ] **Step 3: Run focused Markdown checks**

Run:

```bash
git diff --check -- plugins-official/ops-registry-invoke/workflow/SKILL.md
```

Expected: no output and exit code 0.

- [ ] **Step 4: Commit**

```bash
git add plugins-official/ops-registry-invoke/workflow/SKILL.md
git commit -m "docs: update ops registry test branch workflow"
```

---

### Task 2: Add Workflow Phase Details

**Files:**
- Modify: `plugins-official/ops-registry-invoke/workflow/SKILL.md:73`
- Modify: `plugins-official/ops-registry-invoke/workflow/SKILL.md:203`
- Modify: `plugins-official/ops-registry-invoke/workflow/SKILL.md:380`
- Modify: `plugins-official/ops-registry-invoke/workflow/SKILL.md:453`

- [ ] **Step 1: Add phase-three detail showing basic acceptance before CP3**

Replace the phase-three details block with:

````markdown
<details>
<summary>📊 阶段三：验收阶段</summary>

```mermaid
graph TB
    C1[基础用例验收] --> C2[测试分支汇合并执行]
    C2 --> CP3{⚪ CP3<br/>用户确认}
    CP3 -->|继续| C3[3.1 性能达标验收]
    CP3 -->|跳过| End[进入阶段四]
    C3 --> CP4{⚪ CP4<br/>用户确认}
    CP4 -->|通过| End

    style C2 fill:#dcfce7
    style CP3 fill:#ffd93d
    style CP4 fill:#ffd93d
```

**关键步骤**：
1. **基础用例验收**：完成当前迭代已有 UT/ST 基础用例验收。
2. **测试分支汇合并执行**：汇合黑盒、白盒测试分支并执行可运行测试项。
3. **⚪ CP3 用户确认**：展示基础用例、黑盒、白盒汇总结果，询问是否继续性能验收。
4. **3.1 性能达标验收**：性能符合预期或达到对标水平（可选）。

**说明**：CP3 位于基础用例验收和测试分支汇合执行之后。

</details>
```
````

- [ ] **Step 2: Rename 1.4 to 1.4B and move it after CP1**

Replace the `## 1.4 测试设计` section header and entry lines with:

```markdown
## 1.4B 黑盒用例设计

**进入条件**：CP1 用户确认通过（与阶段二开发并行，不阻塞阶段二启动）

**Subagent**：`ascendc-ops-tester` (scene: blackbox-design) - [详细调用参数](resources/task-prompts.md#14b-黑盒用例设计)

**Checklist**：
- [ ] 黑盒测试设计文档已生成
- [ ] L0/L1/L2 黑盒用例已生成
- [ ] 覆盖报告已生成
```

Keep CP2 wording tied to `1.3R` design review, not to black-box completion.

- [ ] **Step 3: Add C-Whitebox to stage-two track table**

In the stage-two track table, add:

```markdown
| **C-Whitebox** | 白盒设计与用例生成 | `ascendc-ops-tester` | CP2 确认 |
```

Update the execution-mode sentence to:

```markdown
**执行模式**：阶段二保持 A1-Main/A2/B 迭代开发；CP2 后并行准备 C-Whitebox。迭代三基础用例验收完成后，再汇合黑盒与白盒测试分支并执行，执行结果进入 CP3。
```

- [ ] **Step 4: Add C-Whitebox after CP2**

Immediately after the stage-two track table, add:

```markdown
## C-Whitebox 白盒设计与用例生成

**进入条件**：CP2 用户确认通过

**Subagent**：`ascendc-ops-tester` (scene: whitebox-design) - [详细调用参数](resources/task-prompts.md#c-whitebox-白盒设计与用例生成)

**Checklist**：
- [ ] `tests/whitebox/path_list.json` 已生成
- [ ] `tests/whitebox/param_def.json` 已生成
- [ ] `tests/whitebox/cases.json` 已生成
- [ ] `tests/whitebox/test_{op_name}.py` 已生成
- [ ] `tests/whitebox/review_report.json` 已生成
```

- [ ] **Step 5: Add test branch merge execution before CP3**

Under `# 阶段三：验收阶段`, before `## 3.1 性能达标验收（可选）`, add:

```markdown
## 3.0 测试分支汇合并执行

**进入条件**：迭代三测试工程师验收通过（基础用例验收完成）+ 1.4B 黑盒用例设计完成 + C-Whitebox 完成

**Subagent**：`ascendc-ops-tester` (scene: test-branch-merge-exec) - [详细调用参数](resources/task-prompts.md#30-测试分支汇合并执行)

**⚠️ 汇合执行通过判定**：检查报告 `**状态**:` 字段 = `✅通过`。黑盒和白盒测试项必须有执行结果，无法执行的项必须记录环境原因。**失败处理**：如状态 = `❌失败`，禁止触发 CP3。

**⚪ CP3 用户确认**：向用户展示基础用例验收、黑盒测试、白盒测试汇总结果，询问是否继续性能验收。

**Git 操作**：`git add operators/{operator_name}/ && git commit -m "feat({operator_name}): 测试分支汇合执行完成" && git tag operators/{operator_name}/test-branches-passed`
```

- [ ] **Step 6: Update 3.1 entry condition**

Replace the 3.1 entry condition with:

```markdown
**进入条件**：CP3 用户确认继续性能验收，且需求文档包含性能指标
```

- [ ] **Step 7: Run focused checks**

```bash
git diff --check -- plugins-official/ops-registry-invoke/workflow/SKILL.md
```

Expected: no output and exit code 0.

- [ ] **Step 8: Commit**

```bash
git add plugins-official/ops-registry-invoke/workflow/SKILL.md
git commit -m "docs: add ops registry test branch gates"
```

---

### Task 3: Add Task Prompt Entries

**Files:**
- Modify: `plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md:5`
- Modify: `plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md:219`
- Modify: `plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md:386`

- [ ] **Step 1: Extend the resume mapping table**

Add these rows to the mapping table:

```markdown
| 1.4B 黑盒用例设计 | `ascendc-ops-tester` | 读取日志继续，确认 CP1 已通过 |
| C-Whitebox 白盒设计与用例生成 | `ascendc-ops-tester` | 读取日志继续，确认 CP2 已通过 |
| 3.0 测试分支汇合并执行 | `ascendc-ops-tester` | 读取日志继续，确认基础用例验收已完成 |
```

- [ ] **Step 2: Replace 1.4 prompt with 1.4B black-box prompt**

Replace the existing `## 1.4 测试设计` prompt block with:

````markdown
## 1.4B 黑盒用例设计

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
- 日志摘要：输出到响应末尾（格式见\"Subagent 日志摘要输出要求\"）

【验收标准】
- L0/L1/L2 黑盒用例已生成
- 正常、边界、异常场景均有覆盖
- 精度标准已从 REQUIREMENTS.md 读取并写入 TEST.md
- 日志摘要已输出
  "
}
```
````

- [ ] **Step 3: Add C-Whitebox prompt**

Add this block after the B-ST prompt:

````markdown
## C-Whitebox 白盒设计与用例生成

```
Task 调用参数：
{
  "description": "白盒设计与用例生成",
  "subagent_type": "ascendc-ops-tester",
  "prompt": "
scene: whitebox-design

执行完整白盒流程，生成最终 cases 和 pytest。

【输入】
- 算子目录：operators/{operator_name}/
- 源码路径：operators/{operator_name}/op_host/ 和 operators/{operator_name}/op_kernel/
- 目标平台：优先读取 REQUIREMENTS.md 或 DESIGN.md，缺失时默认 ascend950
- 覆盖档位：medium

【输出】
- operators/{operator_name}/tests/whitebox/path_list.json
- operators/{operator_name}/tests/whitebox/param_def.json
- operators/{operator_name}/tests/whitebox/test_design.md
- operators/{operator_name}/tests/whitebox/verification_report.json
- operators/{operator_name}/tests/whitebox/cases.json
- operators/{operator_name}/tests/whitebox/coverage_report.json
- operators/{operator_name}/tests/whitebox/review_report.json
- operators/{operator_name}/tests/whitebox/test_{op_name}.py
- 日志摘要：输出到响应末尾（格式见\"Subagent 日志摘要输出要求\"）

【验收标准】
- verification_report.json 不存在阻塞 fail
- cases.json、coverage_report.json、review_report.json 已生成
- python -m py_compile test_{op_name}.py 通过
- pytest --collect-only test_{op_name}.py 通过；如果环境缺少依赖，必须记录未执行原因
  "
}
```
````

- [ ] **Step 4: Add 3.0 merge execution prompt**

Add this block before `## 3.1 性能达标验收`:

````markdown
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
- 白盒目录：operators/{operator_name}/tests/whitebox/

【输出】
- 测试分支汇合执行报告：operators/{operator_name}/tests/reports/test-branches-merge-exec-report.md
- 日志摘要：输出到响应末尾（格式见\"Subagent 日志摘要输出要求\"）

【报告格式】（必须包含以下字段）
```
**状态**: ✅通过 / ❌失败

**汇总摘要**:
| 验收项 | 结果 | 详情 |
|-------|------|------|
| 基础用例验收 | 通过/失败 | iter3-acceptance-report.md |
| 黑盒测试分支 | 通过/失败/未执行 | 用例数与原因 |
| 白盒测试分支 | 通过/失败/未执行 | 用例数与原因 |

**关键指标**:
- 基础用例通过率: X%
- 黑盒用例总数: X, 通过: Y, 失败: Z, 未执行: N
- 白盒用例总数: X, 通过: Y, 失败: Z, 未执行: N
```

【验收标准】
- 基础用例验收报告状态为 ✅通过
- 黑盒和白盒测试项均有执行结果或明确未执行原因
- 如存在失败项，状态必须为 ❌失败
- 日志摘要已输出
  "
}
```
````

- [ ] **Step 5: Run focused checks**

```bash
git diff --check -- plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md
```

Expected: no output and exit code 0.

- [ ] **Step 6: Commit**

```bash
git add plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md
git commit -m "docs: add ops registry test branch prompts"
```

---

### Task 4: Extend Tester Agent Scenes

**Files:**
- Modify: `plugins-official/ops-registry-invoke/agents/ascendc-ops-tester.md:1`

- [ ] **Step 1: Update metadata**

Change the description to:

```yaml
description: Ascend C 算子测试工程师，支持黑盒设计、ST测试工程开发、测试执行、白盒设计和测试分支汇合执行场景。
```

Add skills:

```yaml
  - ascendc-whitebox-design
  - ascendc-npu-arch
```

- [ ] **Step 2: Update scene routing table**

Replace the scene routing table with:

```markdown
| 优先级 | 判断条件 | 执行动作 |
|--------|---------|---------|
| 1 | 主 Agent 明确指定场景（`scene: blackbox-design` / `scene: test-development` / `scene: test-execution` / `scene: whitebox-design` / `scene: test-branch-merge-exec`） | 按指定场景执行 |
| 2 | 用户提供算子接口文档/需求分析文档/算子设计文档，需要生成黑盒测试用例 | 黑盒设计场景 → 调用 `ascendc-st-design` 技能 |
| 3 | 已有测试设计文档和测试用例表，需要开发 ST 测试工程 | 测试工程开发场景 → 执行测试工程开发流程 |
| 4 | 已有 ST 测试工程，需要执行测试和验收 | 测试执行场景 → 执行测试和验收流程 |
| 5 | CP2 后需要基于源码生成白盒设计、cases.json、pytest | 白盒设计场景 → 调用 `ascendc-whitebox-design` 技能 |
| 6 | 基础用例验收后需要汇合黑盒、白盒并执行 | 测试分支汇合执行场景 → 汇总并验收 |
```

- [ ] **Step 3: Add white-box design scene**

Append:

```markdown
## 场景四：白盒设计与用例生成

**触发条件**：主 Agent 指定 `scene: whitebox-design`，且 CP2 已通过。

**执行方式**：
- 读取 `REQUIREMENTS.md`、`DESIGN.md` 和算子源码路径。
- 使用 `ascendc-npu-arch` 确认平台架构，缺失时默认 `ascend950`。
- 调用 `ascendc-whitebox-design`，执行完整流程，生成 `cases.json` 和 `test_{op_name}.py`。

**输出物**：
- `operators/{operator_name}/tests/whitebox/path_list.json`
- `operators/{operator_name}/tests/whitebox/param_def.json`
- `operators/{operator_name}/tests/whitebox/test_design.md`
- `operators/{operator_name}/tests/whitebox/verification_report.json`
- `operators/{operator_name}/tests/whitebox/cases.json`
- `operators/{operator_name}/tests/whitebox/coverage_report.json`
- `operators/{operator_name}/tests/whitebox/review_report.json`
- `operators/{operator_name}/tests/whitebox/test_{op_name}.py`
```

- [ ] **Step 4: Add merge execution scene**

Append:

```markdown
## 场景五：测试分支汇合并执行

**触发条件**：主 Agent 指定 `scene: test-branch-merge-exec`，且基础用例验收已完成。

**执行方式**：
- 检查 `iter3-acceptance-report.md` 状态为 `✅通过`。
- 检查 `TEST.md`、`tests/st/testcases/`、`tests/whitebox/` 是否存在。
- 执行可运行的黑盒、白盒测试项。
- 无法执行的测试项必须记录环境原因和恢复建议。
- 输出 `tests/reports/test-branches-merge-exec-report.md`，并包含可解析 `**状态**:` 字段。

**失败判定**：
- 基础用例验收未通过。
- 黑盒或白盒产物缺失。
- 任一可执行测试项失败。
- 存在未执行项但未记录原因。
```

- [ ] **Step 5: Run focused checks**

```bash
git diff --check -- plugins-official/ops-registry-invoke/agents/ascendc-ops-tester.md
```

Expected: no output and exit code 0.

- [ ] **Step 6: Commit**

```bash
git add plugins-official/ops-registry-invoke/agents/ascendc-ops-tester.md
git commit -m "docs: extend ops tester test branch scenes"
```

---

### Task 5: Update Data Flow And Log Template

**Files:**
- Modify: `plugins-official/ops-registry-invoke/workflow/resources/data-flow.md:7`
- Modify: `plugins-official/ops-registry-invoke/workflow/resources/development-log-template.md:40`

- [ ] **Step 1: Update data-flow track legend**

Change the track legend to:

```markdown
**轨道代号**：A1-Main (主线代码) | A2 (UT开发) | B (C++ ST测试) | 1.4B (黑盒用例) | C-Whitebox (白盒设计与用例)
```

- [ ] **Step 2: Add data-flow rows**

Add rows for:

```markdown
| **第一阶段：设计** | CP1 后并行 | **1.4B** | 黑盒用例设计 | REQUIREMENTS.md + aclnn{OperatorName}.md + DESIGN.md | TEST.md + 黑盒用例 + 覆盖报告 | `operators/{operator_name}/docs/` + `operators/{operator_name}/tests/st/` |
| **第二阶段：开发** | CP2 后 | **C-Whitebox** | 白盒设计与用例生成 | 算子源码 + REQUIREMENTS.md + DESIGN.md | cases.json + test_{op_name}.py + 白盒报告 | `operators/{operator_name}/tests/whitebox/` |
| **第三阶段：验收** | 3.0 测试分支汇合并执行 | - | 基础用例验收后汇合黑盒和白盒 | iter3-acceptance-report.md + 黑盒产物 + 白盒产物 | test-branches-merge-exec-report.md | `operators/{operator_name}/tests/reports/` |
```

- [ ] **Step 3: Update file path quick table**

Add:

```markdown
| **第二阶段** | 白盒测试目录 | `operators/{operator_name}/tests/whitebox/` |
| | 白盒用例定义 | `operators/{operator_name}/tests/whitebox/cases.json` |
| | 白盒 pytest | `operators/{operator_name}/tests/whitebox/test_{op_name}.py` |
| **第三阶段** | 测试分支汇合执行报告 | `operators/{operator_name}/tests/reports/test-branches-merge-exec-report.md` |
```

- [ ] **Step 4: Update tag table**

Add:

```markdown
| `operators/{operator_name}/test-branches-passed` | 测试分支汇合执行通过 | CP3 前置锚点 |
```

- [ ] **Step 5: Update log template progress rows**

In `development-log-template.md`, add rows:

```markdown
| ├─ 1.4B 黑盒用例设计 | ⬜ 未开始 | - | - | CP1 后并行 |
| ├─ C-Whitebox 白盒设计与用例生成 | ⬜ 未开始 | - | - | CP2 后启动 |
| ├─ 3.0 测试分支汇合并执行 | ⬜ 未开始 | - | - | 基础用例验收后、CP3 前 |
```

- [ ] **Step 6: Update deliverable records**

Add:

```markdown
- 黑盒用例：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/st/testcases/`
- 白盒测试目录：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/whitebox/`
- 测试分支汇合执行报告：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/reports/test-branches-merge-exec-report.md`
```

- [ ] **Step 7: Run focused checks**

```bash
git diff --check -- plugins-official/ops-registry-invoke/workflow/resources/data-flow.md plugins-official/ops-registry-invoke/workflow/resources/development-log-template.md
```

Expected: no output and exit code 0.

- [ ] **Step 8: Commit**

```bash
git add plugins-official/ops-registry-invoke/workflow/resources/data-flow.md plugins-official/ops-registry-invoke/workflow/resources/development-log-template.md
git commit -m "docs: update ops registry test branch data flow"
```

---

### Task 6: Update Error Handling

**Files:**
- Modify: `plugins-official/ops-registry-invoke/workflow/resources/error-handling.md:135`

- [ ] **Step 1: Rename test design error section**

Change `### 1.4 测试设计` to:

```markdown
### 1.4B 黑盒用例设计
```

- [ ] **Step 2: Add white-box error section**

Add:

```markdown
### C-Whitebox 白盒设计与用例生成

#### 常见错误类型

| 错误类型 | 典型表现 | 严重程度 |
|---------|---------|---------|
| 源码路径分析失败 | path_list.json 生成失败 | 高 |
| 参数空间不完整 | param_def.json 缺少参数或约束 | 高 |
| 白盒验证阻塞 | verification_report.json 存在 fail | 高 |
| pytest 生成失败 | test_{op_name}.py 语法错误或无法收集 | 高 |

#### 回退策略

1. 路径或参数分析失败时，回到白盒设计分析步骤重跑。
2. verification_report.json 存在 fail 时，修正路径、参数或约束后重跑。
3. pytest 生成失败时，修正 pytest 生成逻辑或约束定义后重跑。
4. 连续三轮失败后创建 issue，并阻塞测试分支汇合并执行。
```

- [ ] **Step 3: Add merge execution error section**

Add:

```markdown
### 3.0 测试分支汇合并执行

#### 常见错误类型

| 错误类型 | 典型表现 | 严重程度 |
|---------|---------|---------|
| 基础用例验收未完成 | iter3-acceptance-report.md 缺失或失败 | 高 |
| 黑盒产物缺失 | TEST.md 或 tests/st/testcases/ 缺失 | 高 |
| 白盒产物缺失 | cases.json 或 test_{op_name}.py 缺失 | 高 |
| 执行失败 | 黑盒或白盒测试存在失败项 | 高 |
| 未执行原因缺失 | 环境缺失但报告未说明原因 | 中 |

#### 回退策略

1. 基础用例验收未完成时，先回到迭代三测试工程师验收。
2. 黑盒产物缺失时，重跑 1.4B 黑盒用例设计。
3. 白盒产物缺失时，重跑 C-Whitebox。
4. 执行失败时，记录失败摘要和 issue 链接，阻塞 CP3。
5. 环境缺失时，记录未执行原因和恢复建议；禁止把未执行项计为通过。
```

- [ ] **Step 4: Update retry threshold table**

Add:

```markdown
| 黑盒用例设计失败 | 2轮 | 设计或约束问题需及时回到文档修订 |
| 白盒设计失败 | 3轮 | 路径和参数空间可能需要多轮收敛 |
| 测试分支汇合执行失败 | 2轮 | CP3 前置门禁，失败需阻塞 |
```

- [ ] **Step 5: Run focused checks**

```bash
git diff --check -- plugins-official/ops-registry-invoke/workflow/resources/error-handling.md
```

Expected: no output and exit code 0.

- [ ] **Step 6: Commit**

```bash
git add plugins-official/ops-registry-invoke/workflow/resources/error-handling.md
git commit -m "docs: add ops registry test branch error handling"
```

---

### Task 7: Final Verification

**Files:**
- Test all modified docs and repository checks.

- [ ] **Step 1: Validate Mermaid blocks**

Extract the Mermaid blocks from:

```bash
python3 - <<'PY'
from pathlib import Path
for path in [
    Path('plugins-official/ops-registry-invoke/workflow/SKILL.md'),
    Path('docs/superpowers/specs/2026-05-08-ops-registry-invoke-test-branches-design.md'),
]:
    text = path.read_text(encoding='utf-8')
    count = text.count('```mermaid')
    print(f'{path}: {count} mermaid block(s)')
PY
```

Expected: both files print at least one Mermaid block.

- [ ] **Step 2: Run whitespace check**

```bash
git diff --check
```

Expected: no output and exit code 0.

- [ ] **Step 3: Run fast tests**

```bash
./tests/run-tests.sh --fast
```

Expected summary:

```text
Tests run: 9
Passed:    9
Failed:    0
STATUS: PASSED
```

- [ ] **Step 4: Commit any verification-only doc fixes**

Only if verification required more doc edits:

```bash
git add plugins-official/ops-registry-invoke docs/superpowers/specs docs/superpowers/plans
git commit -m "docs: finalize ops registry test branch plan"
```

- [ ] **Step 5: Push PR branch**

```bash
git push
```

Expected remote output includes:

```text
View merge request for docs/ops-registry-test-branches:
  https://gitcode.com/cann/cannbot-skills/merge_requests/177
```

---

## Self-Review

- Spec coverage: Tasks cover the CP1 black-box branch, CP2 white-box branch, basic acceptance before merge execution, CP3 gating, tester scene expansion, prompts, data flow, logs, errors, and verification.
- Placeholder scan: No placeholder markers or open-ended implementation steps remain.
- Type and name consistency: Scene names are `blackbox-design`, `whitebox-design`, and `test-branch-merge-exec`; report path is `operators/{operator_name}/tests/reports/test-branches-merge-exec-report.md`; tag is `operators/{operator_name}/test-branches-passed`.
