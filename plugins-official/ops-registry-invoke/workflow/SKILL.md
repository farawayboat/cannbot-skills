---
name: ops-registry-invoke-workflow
description: 此技能默认不触发。
---

## 核心原则

1. **测试驱动** - 验收标准先行，功能实现在后
2. **阶段递进** - 骨架→整合→全量，按序迭代，禁止跳阶段
3. **阶段门控** - 每阶段必须通过验证，方可进入下一阶段
4. **设计锁定** - 详细设计审批后锁定，变更需审批并更新文档
5. **测试锁定** - 测试设计审批后锁定，变更需审批并更新文档
6. **版本管理** - 独立分支开发，阶段 Checkpoint commit + tag，可追溯可回退

## 主 Agent 职责边界

**本 Agent（primary）负责**：
- 流程控制：阶段推进、并行调度、验证结果判定
- 用户交互：需求收集、确认点询问、进度汇报
- 日志管理：汇总 Subagent 日志摘要，统一写入 LOG.md

**Subagent 负责**：
- 具体执行：需求分析、方案设计、代码开发、测试开发、验证执行
- 自主决策：技术选型、实现细节、问题处理
- 结果交付：按报告规范输出通过/失败状态

**调用原则**：Task 调用时仅定义输入、输出、验收标准，**严禁**干涉实现细节

---

## 通用检查项

所有阶段完成后，主 Agent 更新 LOG.md 时必须执行：

**⚠️ 问题分离检查**：
1. 检查 Subagent 【日志摘要】中的问题字段
2. 如包含 issue 链接但文件不存在 → 要求 Subagent 创建
3. 确认 `./issues/` 目录下已有对应 issue 文件后，LOG.md 中只放链接

**拒绝恢复流程**（详见 [task-prompts.md](resources/task-prompts.md#拒绝恢复流程)）：
- 最多重试 2 次
- 超过后主 Agent 使用 Write 工具直接创建 issue 文件

---

## 工作流程概览

### 总体流程

```mermaid
graph LR
    A["阶段一<br/>需求与设计"] --> CP1{"⛔ CP1确认"}
    CP1 --> B["阶段二<br/>开发"]
    B --> CP2{"⛔ CP2确认"}
    B1["白盒设计<br/>ascendc-whitebox-design"]
    A1["黑盒用例<br/>ascendc-st-design"] --> T["测试分支<br/>汇合并执行"]
    B1 --> T
    CP2 --> C["基础用例<br/>验收"]
    C --> T
    T --> CP3{"⚪ CP3确认"}
    CP3 -->|继续| D["3.1 性能验收"]
    CP3 -->|跳过| E["阶段四<br/>上库"]
    D -->|⚪ CP4确认| E
    E -->|⚪ CP5确认| F["✅ 完成"]

    CP1 -.新增并行.-> A1
    CP2 -.新增.-> B1

    style A1 fill:#dcfce7
    style B1 fill:#dcfce7
    style T fill:#dcfce7
    style CP3 fill:#ffd93d
    style F fill:#4caf50
```

**图例**：⛔ 必需确认  ⚪ 可选确认

**确认点说明**：
- CP1：需求与设计完成后，由用户确认是否进入开发；CP1 通过后同步启动黑盒用例分支
- CP2：代码开发完成后确认进入基础用例验收；CP2 通过后启动白盒设计与用例生成分支
- CP3：基础用例验收完成，且黑盒/白盒测试分支汇合并执行后，确认是否继续性能验收
- CP4：性能验收后确认进入上库（仅当执行性能验收时）
- CP5：上库前最终确认

**流程状态硬门禁**：
- 新人 worker 启动工作流后必须先创建 `operators/{operator_name}/tests/reports/` 并立即执行 `observe-workflow.py emit ... workflow.start --actor main_agent --status passed`。workflow.start 必须是 `workflow_trace.jsonl` 的第 1 条事件；没有这条事件时禁止创建 CP 报告、禁止写“已完成”摘要、禁止进入任何 CP。
- CP1 通过后，主 Agent 禁止直接调用 `ascendc-st-design`；必须先记录 `cp1.approved`，再调用 `ascendc-ops-tester` 的 `scene: blackbox-design`，由该 tester 调用 `ascendc-st-design` 生成黑盒 TEST/CSV/provenance，并由主 Agent 围绕该动作记录 `blackbox_design.start/pass`。
- CP2 通过后，主 Agent 必须直接编排 `ascendc-whitebox-design`，禁止通过 `ascendc-ops-tester` 间接转派白盒；白盒 start/pass trace 的 actor 必须是 `main_agent`，skill_name 必须是 `ascendc-whitebox-design`。
- basic_acceptance.pass 之后、CP3 之前必须执行 `test_branch_merge.start/pass`；缺少测试分支汇合执行报告、`process_provenance.json` 或 `evidence_index.json` 时禁止询问 CP3。
- `LOG.md` 中的当前阶段、当前任务和文字摘要只作为恢复线索，不能作为 CP2/CP3 放行依据。
- CP2 前主 Agent 必须检查迭代三产物：`iter3-integration-report.md` 状态为 `✅通过`，A1-Main/A2/B 全部完成，且 B 轨道已给出黑盒 CSV `case_id` 覆盖清单、`tests/st/case_manifest.json`、`tests/st/results/st_dev_result.json`、`tests/st/design/provenance.json` 和 `tests/reports/workflow_trace.jsonl`；同时必须执行 `python3 plugins-official/ops-registry-invoke/workflow/resources/validate-workflow-state.py operators/{operator_name} --stage cp2 --require-trace --observer-audit-log /tmp/ops-registry-observer/{operator_name}.audit.jsonl` 并得到 `STATUS: PASSED`。
- CP2 不得由迭代一或迭代二报告替代；如果只存在 `iter1-*` 或 `iter2-*` 报告，必须继续阶段二开发，禁止询问 CP2。
- CP3 前主 Agent 必须检查基础用例验收、白盒产物和测试分支汇合执行报告；缺少 `iter3-acceptance-report.md`、`tests/st/results/st_real_result.json`、`tests/whitebox/cases.json`、`tests/whitebox/provenance.json`、`tests/whitebox/results/pytest_collect.json`、`tests/whitebox/results/pytest_result.json`、`tests/reports/process_provenance.json`、`tests/reports/evidence_index.json`、`tests/reports/workflow_trace.jsonl` 或 `test-branches-merge-exec-report.md` 时，禁止询问 CP3；同时必须执行 `python3 plugins-official/ops-registry-invoke/workflow/resources/validate-workflow-state.py operators/{operator_name} --stage cp3 --require-trace --observer-audit-log /tmp/ops-registry-observer/{operator_name}.audit.jsonl` 并得到 `STATUS: PASSED`。
- 黑盒用例必须从 `tests/st/testcases/` 的 L0/L1/L2 CSV 建立 `case_id` 覆盖账本和 `case_manifest.json`。迭代三和测试分支汇合阶段必须证明每个 required `case_id` 已执行或已被明确路由到 UT/Host 异常验证；机器结果与 manifest 动态对账不一致时报告状态必须为 `❌失败`。
- 白盒 `cases.json` 只是用例定义，不能计为已执行。`pytest_collect.json` 的收集 case_id 必须与 `cases.json` 中启用 case_id 一致，`pytest_result.json` 的通过 case_id 必须覆盖全部启用 case_id；Markdown 报告数字与 JSON/pytest 证据不一致时禁止 CP3。
- 黑盒/白盒流程必须生成 provenance 证据：黑盒 `tests/st/design/provenance.json` 记录 `ascendc-st-design`、`invoked_by=ascendc-ops-tester`、required_steps 和关键输出哈希；白盒 `tests/whitebox/provenance.json` 记录 `ascendc-whitebox-design`、`invoked_by=main_agent`、required_steps 和关键输出哈希；`tests/reports/process_provenance.json` 汇总两份 provenance。该机制用于检测缺失、转派错误、哈希不一致和结果自相矛盾；不等同于受信平台签名审计，不能抵抗同一可写工作区内的恶意伪造。
- 工作流必须生成 `tests/reports/workflow_trace.jsonl` 事件链，并在 CP2/CP3 前使用 `validate-workflow-state.py --require-trace --observer-audit-log /tmp/ops-registry-observer/{operator_name}.audit.jsonl` 校验顺序。主 Agent 在关键动作前后调用 `observe-workflow.py emit` 记录 `workflow.start`、`cp1.approved`、`blackbox_design.start/pass`、`code_dev.iter3.pass`、`cp2.approved`、`whitebox_design.start/pass`、`basic_acceptance.pass`、`test_branch_merge.start/pass`。另一个终端必须先运行 `mkdir -p /tmp/ops-registry-observer && python3 plugins-official/ops-registry-invoke/workflow/resources/observe-workflow.py watch operators/{operator_name} --stage cp3 --follow --audit-log /tmp/ops-registry-observer/{operator_name}.audit.jsonl` 观测过程；validator 会要求 audit log 位于算子目录外，并校验关键事件不是事后同一观察快照批量出现。该机制可发现跳步、顺序错误和 actor/skill 错误；它不是安全审计签名，不能抵抗同一用户权限下的恶意伪造。

### 阶段详情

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

<details>
<summary>📊 阶段二：开发阶段（迭代式开发）</summary>

**迭代总览**：

| 迭代 | 目标 | 第一波（并行） | 第二波 |
|------|------|---------------|--------|
| **迭代一** | 骨架搭建 | A1-Main；B 在黑盒产物可用后启动 | A2 |
| **迭代二** | 策略整合 | A1-Main；B 在黑盒产物可用后启动 | A2 |
| **迭代三** | 全量覆盖 | A1-Main；B 在黑盒产物可用后启动 | A2：全覆盖UT |

**执行模式**：阶段二保持 A1-Main/A2/B 迭代开发；A1-Main 不等待黑盒分支，B 轨道在黑盒 `TEST.md` 与 `tests/st/testcases/` 可用后启动。CP2 后主 Agent 直接编排白盒设计与用例生成，不经由 tester 转派。迭代三基础用例验收完成后，再汇合黑盒与白盒测试分支并执行，执行结果进入 CP3。

</details>

<details>
<summary>📊 阶段四：上库阶段</summary>

```mermaid
graph TB
    D0[4.1 文档与示例] --> D1[4.2 代码检视]
    D1 --> CP5{⚪ CP5<br/>用户确认}
    CP5 -->|通过| D2[4.3 开发总结]
    D2 --> End[✅ 完成]

    style CP5 fill:#ffd93d
```

**关键步骤**：
1. **4.1 文档与示例**：生成算子 README 和调用示例代码
2. **4.2 代码检视**：检查代码规范、与设计文档一致性、潜在问题和风险点
3. **⚪ CP5 用户确认**：展示检视报告，如有修改项需确认修改方案
4. **4.3 开发总结**：更新开发日志，补充完善 aclnnAPI 接口文档

**说明**：4.1 → 4.2 → 4.3 严格串行，代码检视的输入包含 4.1 生成的文档与示例。

</details>

## 任务恢复

**恢复触发条件**（必须同时满足）：
1. `system-reminder` 明确指定日志路径，**或** 用户明确说"继续开发xxx算子"
2. 日志中 `当前开发状态.当前阶段` ≠ "已完成"

**恢复流程**：读取日志 → **调用 subagent 继续**（禁止直接执行）→ 详见 [任务恢复映射表](resources/task-prompts.md#任务恢复映射表)

**不满足恢复条件** → 向用户说明原因并询问意图：
- 未找到日志 / 用户未指定继续 / 算子已完成

---

# 阶段一：需求与设计阶段

## 1.1 开发准备

**进入条件**：用户发起开发请求

**Subagent**：`general` - [**必读**详细调用参数](resources/task-prompts.md#11-开发准备)

**Checklist**：
- [ ] 算子目录已创建(snake_case风格)`operators/{operator_name}`
- [ ] 开发日志`operators/{operator_name}/docs/LOG.md`已创建并记录需求
- [ ] 问题记录目录`operators/{operator_name}/issues/`已创建

**Git 操作**：`git checkout -b operators/{operator_name} && git add operators/{operator_name}/ && git commit -m "feat({operator_name}): 1.1 开发准备完成"`

## 1.2 需求分析

**进入条件**：1.1 开发准备 Checklist 完成

**Subagent**：`ascendc-ops-architect` - [详细调用参数](resources/task-prompts.md#12-需求分析)

**Checklist**：
- [ ] 需求分析文档已生成
- [ ] aclnnAPI 接口文档已生成

**阶段内用户确认**：向用户展示需求分析摘要，询问 `需求分析已完成，是否批准进入方案设计阶段？`

**需求分析反馈**：用户提出修改意见时，调用 `ascendc-ops-architect` 修订文档并追加修订记录，修订后重新确认。

**Git 操作**：`git add operators/{operator_name}/ && git commit -m "feat({operator_name}): 需求分析完成" && git tag operators/{operator_name}/requirements-approved`

## 1.3 方案设计

**进入条件**：1.2 需求分析完成

**Subagent**：`ascendc-ops-architect` (scene: design) - [详细调用参数](resources/task-prompts.md#13-方案设计)

**Checklist**：
- [ ] 详细设计文档已生成

## 1.3R 方案评审

**进入条件**：1.3 方案设计完成（DESIGN.md 已生成）

**Subagent**：`ascendc-ops-architect` (scene: design-review) - [详细调用参数](resources/task-prompts.md#13r-方案评审)

> 评审方法、维度、报告格式、强制规则详见 `ascendc-ops-architect` Agent 定义中的场景三。

**Checklist**：
- [ ] 方案评审报告 `DESIGN_REVIEW.md` 已生成，含 `**状态**:` 字段

**失败处理**：
- 状态=❌失败 → 主 Agent **自动**调用 `ascendc-ops-architect` 按评审意见修订 DESIGN.md，修订后重跑 1.3R
- **最多重试 2 次**；超过后按 [通用检查项 → 拒绝恢复流程](#通用检查项) 归档 issue 并汇报用户
- ⚠️ 评审未通过禁止触发 CP1

**⛔ CP1 用户确认**：**前置条件**：1.3R 方案评审状态=✅通过。向用户展示需求分析、aclnnAPI 接口文档、详细设计和方案评审报告，询问 `需求、接口、设计和评审结果已完成，是否批准进入开发阶段？`

**CP1 反馈**：用户提出修改意见时，调用对应 Subagent 修订文档并追加修订记录，修订后重新确认。

**Git 操作**：`git add operators/{operator_name}/ && git commit -m "feat({operator_name}): 方案设计完成" && git tag operators/{operator_name}/design-approved`

**CP1 通过后即时动作**：
1. 主 Agent 立即执行 `observe-workflow.py emit operators/{operator_name} cp1.approved --actor user --status passed`。
2. 主 Agent 立即执行 `observe-workflow.py emit operators/{operator_name} blackbox_design.start --actor ascendc-ops-tester --skill-name ascendc-st-design --status started`。
3. 主 Agent 调用 `ascendc-ops-tester`，任务参数必须包含 `scene: blackbox-design`，让 tester 调用 `ascendc-st-design` 生成黑盒证据。
4. 黑盒证据通过 schema 自检后，主 Agent 执行 `observe-workflow.py emit operators/{operator_name} blackbox_design.pass --actor ascendc-ops-tester --skill-name ascendc-st-design --status passed`。

## 黑盒用例设计

**进入条件**：CP1 用户确认通过（与阶段二开发并行，不阻塞阶段二启动）

**子 Agent**：`ascendc-ops-tester` (scene: blackbox-design) - [详细调用参数](resources/task-prompts.md#黑盒用例设计)

**Checklist**：
- [ ] 黑盒测试设计文档已生成
- [ ] L0/L1/L2 黑盒 CSV 用例已生成，且每个 CSV 至少包含 `case_id`、输入参数和期望结果/异常信息
- [ ] 覆盖报告已生成
- [ ] 黑盒用例总数、L0/L1/L2 分级数量已记录到 LOG.md 和后续 B 轨道输入摘要

---

# 阶段二：开发阶段

**进入条件**：CP1 用户确认通过

**轨道代号说明**：

| 代号 | 含义 | Subagent | 进入条件 |
|------|------|----------|----------|
| **A1-Main** | 主线代码开发 | `ascendc-ops-developer` | CP1 确认 |
| **A2** | UT开发 | `ascendc-ops-developer` | A1-Main 编译通过 |
| **B** | ST用例开发 | `ascendc-ops-tester` | 黑盒 `TEST.md` 与 `tests/st/testcases/` 可用 |
| **白盒设计与用例生成** | 白盒设计与用例生成 | 主 Agent 直接编排 `ascendc-whitebox-design` | CP2 确认 |

**执行模式**：阶段二保持 A1-Main/A2/B 迭代开发；A1-Main 不等待黑盒分支，B 轨道在黑盒 `TEST.md` 与 `tests/st/testcases/` 可用后启动。CP2 后主 Agent 直接编排白盒设计与用例生成，不经由 tester 转派。迭代三基础用例验收完成后，再汇合黑盒与白盒测试分支并执行，执行结果进入 CP3。

## 白盒设计与用例生成

**进入条件**：CP2 用户确认通过

**执行方式**：主 Agent 直接编排 `ascendc-whitebox-design` - [详细调用参数](resources/task-prompts.md#白盒设计与用例生成)

**调度约束**：不得通过 `ascendc-ops-tester` 间接调用白盒技能，避免 tester 子 Agent 再派生内部子 Agent。

**Checklist**：
- [ ] `tests/whitebox/path_list.json` 已生成
- [ ] `tests/whitebox/param_def.json` 已生成
- [ ] `tests/whitebox/cases.json` 已生成
- [ ] `tests/whitebox/test_{op_name}.py` 已生成
- [ ] `tests/whitebox/review_report.json` 已生成
- [ ] `tests/whitebox/coverage_report.json` 已生成
- [ ] `tests/whitebox/results/pytest_collect.json` 已生成，收集 case_id 与 `cases.json` 动态对账一致
- [ ] `tests/whitebox/results/pytest_result.json` 已生成，通过 case_id 与 `cases.json` 动态对账一致
- [ ] `tests/whitebox/provenance.json` 已生成，`skill_name=ascendc-whitebox-design`，`invoked_by=main_agent`，关键输出 sha256 与文件内容一致
- [ ] `tests/reports/workflow_trace.jsonl` 已记录 `whitebox_design.start/pass`，且白盒 actor 为 `main_agent`；外部 observer audit 已逐步观察到 CP2、白盒和汇合事件
- [ ] `python -m py_compile tests/whitebox/test_{op_name}.py` 通过，或报告中记录环境阻塞原因
- [ ] `pytest --collect-only tests/whitebox/test_{op_name}.py` 通过，且收集项数量等于 `cases.json` 中启用用例数量；如环境阻塞，报告状态必须为 `❌失败` 或明确标注不可放行

---

## 迭代一：骨架搭建

**目标**：单TilingKey骨架

### 第一波并行启动

**⚠️ 强制要求**：A1-Main 必须在 CP1 通过后启动；B 轨道在黑盒 `TEST.md` 与 `tests/st/testcases/` 可用后启动，如产物已齐备可与 A1-Main 同轮并行。

**任务列表**：

| 代号 | 任务 | Subagent | 详细调用参数 | 条件 |
|------|------|----------|--------------|------|
| **A1-Main** | 单TilingKey骨架开发 | `ascendc-ops-developer` | [链接](resources/task-prompts.md#新算子开发) | 总是执行 |
| **B** | L0标准用例开发 | `ascendc-ops-tester` | [链接](resources/task-prompts.md#b-st测试工程开发) | 黑盒 `TEST.md` + L0/L1 用例可用 |

### 第二波启动

**触发条件**：A1-Main 编译通过

| 代号 | 任务 | Subagent | 详细调用参数 | 条件 |
|------|------|----------|--------------|------|
| **A2** | 核心路径UT | `ascendc-ops-developer` | [链接](resources/task-prompts.md#a2-ut开发) | 总是执行 |

**A2 验收标准**：
- ✅ op_host 核心路径UT通过（P0必须）
- ⚪ op_api 基础UT通过（P1按需，如实现则必须通过）

> 符号说明：✅ = 必须通过；⚪ = 按需实现，如实现则必须通过

### 主Agent验证项（第一波）

- [ ] A1-Main 编译日志存在且无错误
- [ ] Kernel二进制文件已生成

### 主Agent验证项（第二波）

- [ ] A2 UT测试报告存在
- [ ] A2 UT测试结果为通过
- [ ] B ST测试工程文件已生成
- [ ] B Mock编译+CPU Golden自测通过
- [ ] B L0标准用例（基础shape + 单dtype）已实现

### 汇合验证

**触发条件**：A1-Main编译通过 ✓ + A2 UT通过 ✓ + B用例开发完成 ✓

**Subagent**：`ascendc-ops-developer` - [详细调用参数](resources/task-prompts.md#联调验证)

**⚠️ 汇合验证通过判定**：检查报告 `**状态**:` 字段 = `✅通过`，ST通过率 = 100%（报告格式详见 task-prompts.md#汇合验证）。**失败处理**：如状态 = `❌失败`，**禁止进入测试工程师验收**，调用 developer 调试修复

**说明**：汇合验证是开发联调，侧重"ST在NPU上精度验证通过"。**禁止仅编译通过或CPU Mock通过**，报告放 `tests/reports/`

### 测试工程师验收

**触发条件**：汇合验证通过（`iter1-integration-report.md` 状态 = ✅通过）

**Subagent**：`ascendc-ops-tester` - [详细调用参数](resources/task-prompts.md#测试工程师验收)

**⚠️ 验收通过判定**：检查报告 `**状态**:` 字段 = `✅通过`，ST通过率 = 100%（报告格式详见 task-prompts.md#测试工程师验收）。**失败处理**：如状态 = `❌失败`，**禁止进入迭代二**，汇报用户决策（可能存在任务偏差）

**说明**：迭代验收使用 **C++ 测试**（快速验证），报告放 `tests/reports/`

**主 Agent 日志更新**：
- 更新 LOG.md "开发状态"表格中对应任务的状态（⬜ → ✅）+ 填写完成时间
- 更新"交付物清单"中新增文件的路径和状态
- 在"开发记录"区追加 2-3 行摘要（时间 + 阶段 + 关键结论）
- 执行 **[通用检查项 → 问题分离检查](#通用检查项)**

**Git 操作**：`git add operators/{operator_name}/ && git commit -m "feat({operator_name}): 迭代一验收通过" && git tag operators/{operator_name}/iter1-passed`

---

## 迭代二：策略整合

**目标**：多TilingKey整合

### 第一波并行启动

**⚠️ 强制要求**：A1-Main 必须在 CP1 通过后启动；B 轨道在黑盒 `TEST.md` 与 `tests/st/testcases/` 可用后启动，如产物已齐备可与 A1-Main 同轮并行。

**任务列表**：

| 代号 | 任务 | Subagent | 详细调用参数 | 条件 |
|------|------|----------|--------------|------|
| **A1-Main** | 多TilingKey实现 | `ascendc-ops-developer` | [链接](resources/task-prompts.md#新算子开发) | 总是执行 |
| **B** | C++多shape用例开发 | `ascendc-ops-tester` | [链接](resources/task-prompts.md#b-st测试工程开发) | 黑盒 `TEST.md` + 对应用例可用 |

### 第二波启动

**触发条件**：A1-Main 编译通过

| 代号 | 任务 | Subagent | 详细调用参数 | 条件 |
|------|------|----------|--------------|------|
| **A2** | Tiling分支UT覆盖 | `ascendc-ops-developer` | [链接](resources/task-prompts.md#a2-ut开发) | 总是执行 |

**A2 验收标准**：
- ✅ op_host Tiling分支UT覆盖达标（P0必须）
- ⚪ op_api 参数校验UT覆盖（P1按需，如实现则必须通过）

> 符号说明：✅ = 必须通过；⚪ = 按需实现，如实现则必须通过

### 主Agent验证项（第一波）

- [ ] A1-Main 编译日志存在且无错误
- [ ] Kernel二进制文件已生成

### 主Agent验证项（第二波）

- [ ] A2 UT测试报告存在
- [ ] A2 UT测试结果为通过
- [ ] B C++多shape用例已添加
- [ ] B C++ Mock编译+CPU Golden自测通过

### 汇合验证

**触发条件**：A1-Main编译通过 ✓ + A2 UT通过 ✓ + B用例开发完成 ✓

**Subagent**：`ascendc-ops-developer` - [详细调用参数](resources/task-prompts.md#联调验证)

**⚠️ 汇合验证通过判定**：检查报告 `**状态**:` 字段 = `✅通过`，ST通过率 = 100%（报告格式详见 task-prompts.md#汇合验证）。**失败处理**：如状态 = `❌失败`，**禁止进入测试工程师验收**，调用 developer 调试修复

**说明**：汇合验证是开发联调，侧重"ST在NPU上精度验证通过"。**禁止仅编译通过或CPU Mock通过**，报告放 `tests/reports/`

### 测试工程师验收

**触发条件**：汇合验证通过（`iter2-integration-report.md` 状态 = ✅通过）

**Subagent**：`ascendc-ops-tester` - [详细调用参数](resources/task-prompts.md#测试工程师验收)

**⚠️ 验收通过判定**：检查报告 `**状态**:` 字段 = `✅通过`，ST通过率 = 100%（报告格式详见 task-prompts.md#测试工程师验收）。**失败处理**：如状态 = `❌失败`，**禁止进入迭代三**，汇报用户决策（可能存在任务偏差）

**说明**：迭代验收使用 **C++ 测试**（快速验证），报告放 `tests/reports/`

**主 Agent 日志更新**：
- 更新 LOG.md "开发状态"表格中对应任务的状态（⬜ → ✅）+ 填写完成时间
- 更新"交付物清单"中新增文件的路径和状态
- 在"开发记录"区追加 2-3 行摘要（时间 + 阶段 + 关键结论）
- 执行 **[通用检查项 → 问题分离检查](#通用检查项)**

**Git 操作**：`git add operators/{operator_name}/ && git commit -m "feat({operator_name}): 迭代二验收通过" && git tag operators/{operator_name}/iter2-passed`

---

## 迭代三：全量覆盖

**目标**：全功能实现

### 第一波并行启动

**⚠️ 强制要求**：A1-Main 必须在 CP1 通过后启动；B 轨道在黑盒 `TEST.md` 与 `tests/st/testcases/` 可用后启动，如产物已齐备可与 A1-Main 同轮并行。

**任务列表**：

| 代号 | 任务 | Subagent | 详细调用参数 | 条件 |
|------|------|----------|--------------|------|
| **A1-Main** | 全功能实现 | `ascendc-ops-developer` | [链接](resources/task-prompts.md#新算子开发) | 总是执行 |
| **B** | C++全量用例开发 | `ascendc-ops-tester` | [链接](resources/task-prompts.md#b-st测试工程开发) | 黑盒 `TEST.md` + 全量用例可用 |

### 第二波启动

**触发条件**：A1-Main 编译通过

| 代号 | 任务 | Subagent | 详细调用参数 |
|------|------|----------|--------------|
| **A2** | 全覆盖UT | `ascendc-ops-developer` | [链接](resources/task-prompts.md#a2-ut开发) |

**A2 验收标准**：
- ✅ op_host UT全覆盖且无回归（P0必须）
- ⚪ op_api UT全覆盖（P1按需，如实现则必须通过）

> 符号说明：✅ = 必须通过；⚪ = 按需实现，如实现则必须通过

### 主Agent验证项（第一波）

- [ ] A1-Main 编译日志存在且无错误
- [ ] Kernel二进制文件已生成

### 主Agent验证项（第二波）

- [ ] A2 UT测试报告存在
- [ ] A2 UT测试结果为通过
- [ ] B C++全dtype + 边界 + 广播用例已添加
- [ ] B C++ Mock编译+CPU Golden自测通过（全量）
- [ ] B 黑盒全量覆盖清单已生成，L0/L1/L2 CSV 中的 `case_id` 全部执行或路由验证，缺口数 = 0

### 汇合验证

**触发条件**：A1-Main编译通过 ✓ + A2 UT通过 ✓ + B用例开发完成 ✓

**Subagent**：`ascendc-ops-developer` - [详细调用参数](resources/task-prompts.md#联调验证)

**⚠️ 汇合验证通过判定**：检查报告 `**状态**:` 字段 = `✅通过`，ST通过率 = 100%（报告格式详见 task-prompts.md#汇合验证）。**失败处理**：如状态 = `❌失败`，**禁止进入基础用例验收**，调用 developer 调试修复

**说明**：汇合验证是开发联调，侧重"ST在NPU上精度验证通过"。**禁止仅编译通过或CPU Mock通过**，报告放 `tests/reports/`

**⛔ CP2 用户确认**：**前置条件**：阶段二代码开发完成，A1-Main/A2/B 开发期产物齐备，`iter3-integration-report.md` 状态 = `✅通过`，ST 通过率 = 100%，B 轨道黑盒 `case_manifest.json` 与 L0/L1/L2 CSV `case_id` 一致，`tests/st/results/st_dev_result.json` 覆盖全部 required `case_id`，`tests/st/design/provenance.json` 证明黑盒由 `ascendc-ops-tester` 调用 `ascendc-st-design` 生成且关键输出哈希一致，`tests/reports/workflow_trace.jsonl` 已记录 CP1 后黑盒启动/完成和迭代三完成事件，且 CP2 工作流状态验证器 `--require-trace --observer-audit-log /tmp/ops-registry-observer/{operator_name}.audit.jsonl` 输出 `STATUS: PASSED`。仅有迭代一或迭代二报告、仅执行 L0、B 轨道未比对 CSV `case_id`、缺少 `case_coverage.md` / `case_manifest.json` / `st_dev_result.json` / `provenance.json` / `workflow_trace.jsonl`，或验证器失败时禁止触发 CP2。向用户展示代码变更摘要、构建结果、开发期验证结果、黑盒覆盖清单、验证器输出和剩余风险，询问 `代码开发已完成，是否批准进入基础用例验收并启动白盒设计？`

**CP2 反馈**：用户提出修改意见时，调用对应 Subagent 修订代码、测试工程或文档，修订后重新确认。

**CP2 通过后动作**：
- 进入基础用例验收。
- 主 Agent 直接编排白盒设计与用例生成。
- 在 LOG.md 的确认点门禁记录中写入 CP2 验证器命令（含 `--require-trace --observer-audit-log`）和 `STATUS: PASSED` 输出摘要。

### 基础用例验收

**触发条件**：CP2 用户确认通过 + 汇合验证通过（`iter3-integration-report.md` 状态 = ✅通过）

**Subagent**：`ascendc-ops-tester` - [详细调用参数](resources/task-prompts.md#测试工程师验收)

**⚠️ 验收通过判定**：检查报告 `**状态**:` 字段 = `✅通过`，ST通过率 = 100%，且迭代三验收报告已列出黑盒 CSV `case_id` 总数、执行数、路由验证数、缺口数（报告格式详见 task-prompts.md#测试工程师验收）。**失败处理**：如状态 = `❌失败` 或缺口数不为 0，**禁止进入测试分支汇合并执行**，汇报用户决策（可能存在任务偏差）

**说明**：迭代验收使用 **C++ 测试**（快速验证），报告放 `tests/reports/`

**主 Agent 日志更新**：
- 更新 LOG.md "开发状态"表格中对应任务的状态（⬜ → ✅）+ 填写完成时间
- 更新"交付物清单"中新增文件的路径和状态
- 在"开发记录"区追加 2-3 行摘要（时间 + 阶段 + 关键结论）
- 执行 **[通用检查项 → 问题分离检查](#通用检查项)**

**Git 操作**：`git add operators/{operator_name}/ && git commit -m "feat({operator_name}): 迭代三验收通过" && git tag operators/{operator_name}/iter3-passed`

---

---

# 阶段三：验收阶段

---

## 3.0 测试分支汇合并执行

**进入条件**：基础用例验收通过 + 黑盒用例设计完成 + 白盒设计与用例生成完成。主 Agent 必须逐项检查：
- `tests/reports/iter3-acceptance-report.md` 存在且 `**状态**:` = `✅通过`
- `docs/TEST.md` 存在
- `tests/st/testcases/` 存在 L0/L1/L2 CSV，且 CSV 用例总数 > 0
- `tests/st/design/provenance.json` 存在，且声明 `skill_name=ascendc-st-design`、`invoked_by=ascendc-ops-tester`
- `tests/whitebox/path_list.json`、`param_def.json`、`test_design.md`、`verification_report.json`、`cases.json`、`coverage_report.json`、`review_report.json`、`test_{op_name}.py`、`provenance.json` 存在
- `tests/reports/workflow_trace.jsonl` 存在，且已记录 `cp2.approved`、`whitebox_design.start/pass`、`basic_acceptance.pass`；`/tmp/ops-registry-observer/{operator_name}.audit.jsonl` 存在且位于算子目录外
- 不得以 `iter1-*` 或 `iter2-*` 报告替代迭代三基础验收

**子 Agent**：`ascendc-ops-tester` (scene: test-branch-merge-exec) - [详细调用参数](resources/task-prompts.md#30-测试分支汇合并执行)

**⚠️ 汇合执行通过判定**：检查报告 `**状态**:` 字段 = `✅通过`。黑盒分支必须汇总 `case_manifest.json` 中 required case_id 的定义数、执行数、路由验证数和失败数，并用 `tests/st/results/st_real_result.json` 对账；白盒分支必须汇总 `cases.json` 定义数、`pytest_collect.json` 收集数、`pytest_result.json` 通过数和 review 结论。`process_provenance.json` 必须引用黑盒/白盒 provenance，且 `evidence_index.json` 必须引用 `process_provenance.json`。`workflow_trace.jsonl` 和外部 observer audit log 必须共同证明白盒在 CP2 后由主 Agent 直接启动，测试分支汇合在基础用例验收后执行，且关键事件不是事后批量补写。黑盒/白盒产物缺失、provenance 缺失或哈希不一致、trace/audit 缺失或顺序错误、仅执行 L0、仅有迭代一报告、白盒未生成 `cases.json` 或 pytest evidence 时，报告状态必须为 `❌失败`。无法执行的测试项必须记录环境原因，但不得把未执行项计为通过。汇合报告生成后，主 Agent 必须执行 `python3 plugins-official/ops-registry-invoke/workflow/resources/validate-workflow-state.py operators/{operator_name} --stage cp3 --require-trace --observer-audit-log /tmp/ops-registry-observer/{operator_name}.audit.jsonl`；只有报告状态和验证器输出均通过，才允许触发 CP3。**失败处理**：如状态 = `❌失败` 或验证器失败，禁止触发 CP3。

**⚪ CP3 用户确认**：向用户展示基础用例验收、黑盒测试、白盒测试汇总结果，以及 CP3 验证器 `STATUS: PASSED` 输出，询问是否继续性能验收。

**Git 操作**：`git add operators/{operator_name}/ && git commit -m "feat({operator_name}): 测试分支汇合执行完成" && git tag operators/{operator_name}/test-branches-passed`

## 3.1 性能达标验收（可选）

**进入条件**：CP3 用户确认继续性能验收，且需求文档包含性能指标

**Subagent**：`ascendc-ops-developer` - [详细调用参数](resources/task-prompts.md#31-性能达标验收)

**⚠️ 验收通过判定**：检查报告 `**状态**:` 字段 = `✅通过`（报告格式详见 task-prompts.md#31-性能达标验收）。**失败处理**：如状态 = `❌失败`，**禁止进入上库阶段**，汇报用户决策

**说明**：性能验收是阶段三的可选验收，报告放 `docs/`（最终交付物）

**⚪ CP4 用户确认**：向用户展示性能验收结果，询问是否进入上库阶段

**Git 操作**（仅当执行性能验收时）：`git add operators/{operator_name}/ && git commit -m "feat({operator_name}): 性能验收通过" && git tag operators/{operator_name}/performance-passed`

**主 Agent 日志更新**：
- 更新 LOG.md "开发状态"表格中对应任务的状态（⬜ → ✅）+ 填写完成时间
- 更新"交付物清单"中新增文件的路径和状态
- 在"开发记录"区追加 2-3 行摘要（时间 + 阶段 + 关键结论）
- 执行 **[通用检查项 → 问题分离检查](#通用检查项)**

---

# 阶段四：上库阶段

## 4.1 文档与示例

**进入条件**：阶段三验收通过

**Subagent**：`general` - [**必读**详细调用参数](resources/task-prompts.md#41-文档与示例)

**Checklist**：
- [ ] 算子 README.md 已生成
- [ ] 调用示例代码已生成（examples/目录）
- [ ] 示例构建脚本已生成（examples/CMakeLists.txt + examples/run.sh）
- [ ] 调用示例代码编译运行通过

> **Git 说明**：4.1 和 4.2 的变更随 4.3 统一提交。

## 4.2 代码检视

**进入条件**：4.1 文档与示例完成

**Subagent**：`ascendc-ops-reviewer` - [详细调用参数](resources/task-prompts.md#42-代码检视)

**说明**：代码检视报告放 `docs/`（最终交付物）

**⚪ CP5 用户确认**：向用户展示检视报告，如有修改项需确认修改方案

## 4.3 开发总结

**进入条件**：4.2 代码检视通过

**Subagent**：`general` - [详细调用参数](resources/task-prompts.md#43-开发总结)

**Checklist**：
- [ ] 开发总结完成

**主 Agent 日志更新**：
- 更新 LOG.md "开发状态"表格中对应任务的状态（⬜ → ✅）+ 填写完成时间
- 更新"交付物清单"中新增文件的路径和状态
- 在"开发记录"区追加 2-3 行摘要（时间 + 阶段 + 关键结论）
- 执行 **[通用检查项 → 问题分离检查](#通用检查项)**

**Git 操作**：`git add operators/{operator_name}/ && git commit -m "feat({operator_name}): 上库完成" && git tag operators/{operator_name}/done && git checkout main && git merge operators/{operator_name} --no-ff -m "feat({operator_name}): 合并算子开发分支" && git checkout operators/{operator_name}`

---

## 可用资料

| 资源 | 路径 | 说明 |
|-----|------|------|
| **Task调用参数** | [resources/task-prompts.md](resources/task-prompts.md) | 各阶段Subagent详细调用参数（含环境检查、模板等引用） |
| **数据流说明** | [resources/data-flow.md](resources/data-flow.md) | 各阶段输入输出文件说明 |
| **错误处理指南** | [resources/error-handling.md](resources/error-handling.md) | 各阶段错误类型、回退策略 |
| API 文档 | `asc-devkit/docs/api/context/` | Ascend C API |
