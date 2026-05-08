# ops-registry-invoke 测试分支工作流设计

## 新工作流

### Markdown 流程图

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
    T -->|⚪ CP3确认| D["3.1 性能验收"]
    T -->|跳过| E["阶段四<br/>上库"]
    D -->|⚪ CP4确认| E
    E -->|⚪ CP5确认| F["✅ 完成"]

    CP1 -.新增并行.-> A1
    CP2 -.新增.-> B1

    style A1 fill:#dcfce7
    style B1 fill:#dcfce7
    style T fill:#dcfce7
    style F fill:#4caf50
```

**图例**：⛔ 必需确认  ⚪ 可选确认  绿色为新增测试分支

## 背景

`plugins-official/ops-registry-invoke/workflow/SKILL.md` 当前已经覆盖算子开发的需求分析、方案设计、迭代开发、验收和上库流程。测试相关能力主要集中在两个位置：

- 阶段一的 `1.4 测试设计`：由 `ascendc-ops-tester` 调用 `ascendc-st-design` 生成 ST 测试设计和用例。
- 阶段二的 `A2` 与 `B` 轨道：分别完成 UT 开发和 C++ ST 测试工程开发。

当前缺口是：黑盒用例没有明确绑定到 CP1 后的并行分支；白盒测试设计能力已经有 `ascendc-whitebox-design`，但没有由 `ops-registry-invoke` 主工作流直接编排，也没有作为基础用例验收后统一汇合执行的输入。

## 目标

在现有工作流基础上增加两个测试分支：

1. CP1 确认后生成黑盒用例，并与阶段二开发并行。
2. CP2 确认后由主 Agent 直接编排 `ascendc-whitebox-design`，生成白盒设计，并继续生成 `cases.json` 和 `test_{op}.py`。
3. 基础用例验收完成后，将黑盒与白盒测试分支汇合并执行，执行结果进入 CP3 确认。

新增流程必须保持现有架构原则：

- 主 Agent 负责流程控制、用户确认、日志汇总和阶段门禁。
- Subagent 负责具体执行和结果交付。
- 测试设计审批后锁定；如设计变更，必须重新生成或修订测试设计。
- 每个阶段通过报告中的 `**状态**:` 字段进行可解析判定。

## 非目标

本设计不引入新的测试框架，不重写 `ascendc-st-design` 或 `ascendc-whitebox-design` 的内部逻辑，不改变现有 A1/A2/B 三条开发期主轨道的职责。

## 可复用能力

| 能力 | 现有组件 | 用途 |
|---|---|---|
| 黑盒用例生成 | `ascendc-st-design` | 基于需求文档、ACLNN 接口文档和设计文档生成 ST 测试设计、L0/L1/L2 用例和覆盖报告 |
| 黑盒执行者 | `ascendc-ops-tester` | 已有 tester agent，当前支持测试设计、ST 工程开发和测试执行 |
| 白盒设计生成 | 主 Agent 直接编排 `ascendc-whitebox-design` | 分析源码路径、参数空间和约束，生成白盒设计、用例组合和 pytest，避免 tester 子 Agent 再派生子 Agent |
| 平台架构映射 | `ascendc-npu-arch` | 白盒流程需要在 Step 2 前确认平台 npuarch |

## 推荐方案

不新增独立白盒 agent；白盒流程由主 Agent 直接编排 `ascendc-whitebox-design`，`ascendc-ops-tester` 只负责黑盒用例设计和基础用例验收后的测试分支汇合执行。

理由：

- `ascendc-whitebox-design` 自身包含并行源码分析、独立交叉验证和组合审查等内部子 agent 步骤；如果让 `ascendc-ops-tester` 再去调用它，会形成“子 agent 再派生子 agent”的嵌套调度。
- 主 Agent 直接编排白盒 skill，能保留 Step 4 闸门、内部子任务状态和失败回退的可见性。
- tester 仍负责测试职责的收口：黑盒用例产物生成、基础用例验收后的黑盒/白盒产物校验、可运行测试执行和 CP3 前摘要输出。

## 工作流阶段说明

### 阶段一：需求与设计

`1.4 测试设计` 调整为 `黑盒用例设计`，进入条件为“CP1 用户确认通过，且可读取 `REQUIREMENTS.md`、`aclnn{OperatorName}.md`、`DESIGN.md`”。黑盒分支与阶段二开发并行执行，不阻塞阶段二启动；黑盒失败不在总览流程图上画回退线，由主 Agent 在 CP3 前汇总处理。

并行关系：

```text
CP1 用户确认通过
  ├─ 阶段二开发
  └─ 黑盒用例设计
```

CP3 确认前置条件：

- 基础用例验收已完成。
- 黑盒用例设计完成，生成 `docs/TEST.md` 和 `tests/st/testcases/`。
- 白盒设计与用例生成完成。
- 测试分支汇合并执行完成，执行结果已汇总。
- 如阶段一或阶段二修订导致 `DESIGN.md` 或源码变化，必须重跑或修订对应测试分支，确保黑盒、白盒与最终设计和代码一致。

### 阶段二：开发

CP2 用户确认通过后，由主 Agent 直接新增 `白盒设计与用例生成` 分支：

```text
CP2 用户确认通过
  └─ 白盒设计与用例生成
```

`白盒设计与用例生成` 由主 Agent 直接使用 `ascendc-whitebox-design` skill，不通过 `ascendc-ops-tester` 转派。主 workflow 的调用参数需要明确声明“执行完整白盒流程”，允许继续生成 `cases.json`、`coverage_report.json`、`review_report.json` 和 `test_{op}.py`。该声明等价于 `ascendc-whitebox-design` Step 4 闸门的显式跳过条件，避免子流程在 Step 4 停住。

CP2 后 `白盒设计与用例生成` 可与基础用例验收并行准备，但黑盒、白盒测试分支必须等基础用例验收完成后再汇合并执行。

CP3 确认入口从：

```text
CP2 用户确认通过
```

扩展为：

```text
CP2 用户确认通过 + 基础用例验收完成 + 黑盒用例完成 + 白盒设计与用例生成完成 + 测试分支汇合并执行完成
```

## 执行场景设计

`ascendc-ops-tester` 承接黑盒用例设计和测试分支汇合执行；白盒设计与用例生成由主 Agent 直接编排 `ascendc-whitebox-design`。

### scene: blackbox-design

输入：

- `operators/{operator_name}/docs/REQUIREMENTS.md`
- `operators/{operator_name}/docs/aclnn{OperatorName}.md`
- `operators/{operator_name}/docs/DESIGN.md`

执行：

- 调用 `ascendc-st-design`。

输出：

- `operators/{operator_name}/docs/TEST.md`
- `operators/{operator_name}/tests/st/design/`
- `operators/{operator_name}/tests/st/testcases/`
- 日志摘要

验收标准：

- L0/L1/L2 用例已生成。
- 正常、边界、异常场景均有覆盖。
- 精度标准已从需求文档读取并写入 TEST。
- 用例覆盖报告存在。

### 主 Agent 直接编排：白盒设计与用例生成

输入：

- 算子源码路径：`operators/{operator_name}/`
- 目标平台：优先读取 `REQUIREMENTS.md` 或 `DESIGN.md` 中的目标平台；缺失时默认 `ascend950`
- 覆盖档位：默认 `medium`
- 输出目录：`operators/{operator_name}/tests/whitebox/`

执行：

- 主 Agent 直接调用 `ascendc-whitebox-design`。
- 明确采用完整流程，生成最终 cases 和 pytest。
- 不经由 `ascendc-ops-tester` 调用，避免嵌套子 Agent 调度。

输出：

```text
operators/{operator_name}/tests/whitebox/
├── path_list.json
├── param_def.json
├── test_design.md
├── verification_report.json
├── cases.json
├── coverage_report.json
├── review_report.json
└── test_{op_name}.py
```

验收标准：

- `verification_report.json` 不存在阻塞 fail。
- `cases.json` 与 `coverage_report.json` 已生成。
- `review_report.json` 已生成。
- `test_{op_name}.py` 已生成。
- `python -m py_compile test_{op_name}.py` 通过。
- `pytest --collect-only test_{op_name}.py` 通过；如果运行环境缺少 pytest 或算子运行依赖，报告中必须标注环境原因和未执行项。

### scene: test-branch-merge-exec

输入：

- 基础用例验收结果或日志摘要
- `operators/{operator_name}/docs/TEST.md`
- `operators/{operator_name}/tests/st/testcases/`
- `operators/{operator_name}/tests/whitebox/`

执行：

- 校验黑盒与白盒产物完整性。
- 在基础用例验收完成后执行可运行的黑盒、白盒测试分支。
- 对缺少运行环境或依赖的测试项，记录未执行原因，不伪造通过结果。
- 汇总基础用例、黑盒、白盒结果，输出给主 Agent 进入 CP3 确认。

输出：

- 测试分支汇合执行摘要
- 可解析 `**状态**:` 字段

验收标准：

- 基础用例验收结果已纳入汇总。
- 黑盒和白盒测试项均有执行结果或明确未执行原因。
- 汇总状态能被主 Agent 用于 CP3 前置判定。

## 数据流变更

| 阶段 | 分支 | 输入 | 输出 |
|---|---|---|---|
| CP1 后并行 | 黑盒用例设计 | `REQUIREMENTS.md`、`aclnn{OperatorName}.md`、`DESIGN.md` | `TEST.md`、`tests/st/design/`、`tests/st/testcases/` |
| CP2 后 | 白盒设计与用例生成 | 完整算子源码、平台信息、覆盖档位 | `tests/whitebox/` 全量白盒产物 |
| CP2 后 | 基础用例验收 | UT、ST 基础用例、算子构建产物 | 基础用例验收结果 |
| 基础用例验收后 | 测试分支汇合并执行 | 基础用例验收结果、黑盒产物、白盒产物 | 测试分支执行结果与汇总摘要 |

## 错误处理

### 黑盒分支失败

失败类型：

- DESIGN 与 TEST 不一致。
- 参数约束提取不完整。
- L0/L1/L2 用例生成失败。
- 覆盖报告缺失。

处理策略：

1. 不改变主流程图上的阶段流转线，由主 Agent 在 CP3 前阻塞汇合执行。
2. 回到 `黑盒用例设计` 重跑或修订黑盒产物。
3. 如失败原因来自 DESIGN 修订，先完成设计修复，再重跑黑盒设计。
4. 连续两轮失败后，按通用问题分离规则创建 issue 文件，并阻塞 CP3 确认入口。

### 白盒分支失败

失败类型：

- 源码路径分析失败。
- disputed 路径无法自动判定。
- `verification_report.json` 存在阻塞 fail。
- `cases.json` 或 `test_{op}.py` 生成失败。
- pytest 语法或收集检查失败。

处理策略：

1. disputed 路径需要主 Agent 汇总后向用户确认。
2. `verification_report.json` 有 fail 时，回到白盒设计分析步骤，最多重试三轮。
3. `cases.json` 或 pytest 生成失败时，修正 `param_def.json`、约束或 pytest 生成逻辑后重跑白盒分支。
4. 白盒分支未完成时，禁止进入测试分支汇合并执行或 CP3 确认。

### 测试分支汇合执行失败

失败类型：

- 基础用例验收未完成或失败。
- 黑盒、白盒产物缺失或与当前 DESIGN/源码不一致。
- 黑盒或白盒测试执行失败。
- 测试环境缺失且未记录未执行原因。

处理策略：

1. 基础用例验收未完成时，先完成基础用例验收。
2. 黑盒或白盒产物不一致时，分别回到对应分支修订或重跑。
3. 执行失败时，由 `ascendc-ops-tester` 输出失败摘要和 issue 链接，主 Agent 阻塞 CP3 确认。
4. 环境缺失时，必须记录未执行原因和恢复建议；不能将未执行项计为通过。

## 需要修改的文件

| 文件 | 修改内容 |
|---|---|
| `plugins-official/ops-registry-invoke/workflow/SKILL.md` | 更新总览流程图、CP1 后黑盒并行分支、CP2 后白盒设计与用例生成轨道、基础用例验收和 CP3 前测试分支汇合门禁 |
| `plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md` | 新增 `黑盒用例设计` Task 调用参数、`白盒设计与用例生成` 主 Agent 直接编排参数、`测试分支汇合并执行` Task 调用参数 |
| `plugins-official/ops-registry-invoke/workflow/resources/data-flow.md` | 增加黑盒/白盒输入输出、基础用例验收后的测试分支汇合执行和路径速查 |
| `plugins-official/ops-registry-invoke/workflow/resources/development-log-template.md` | 增加黑盒/白盒进度项、基础用例验收后汇合执行状态和交付件记录 |
| `plugins-official/ops-registry-invoke/workflow/resources/error-handling.md` | 增加黑盒/白盒失败处理、汇合执行失败处理和 CP3 阻塞策略 |
| `plugins-official/ops-registry-invoke/agents/ascendc-ops-tester.md` | 增加黑盒和汇合执行场景；不增加 `ascendc-whitebox-design` skill 声明 |

## 验收清单

- 工作流文档能表达两个并行测试分支。
- 黑盒用例设计在 CP1 后与阶段二开发并行启动，并在测试分支汇合并执行前完成。
- 主 Agent 在 CP2 后直接编排白盒分支，并在测试分支汇合并执行前完成。
- 测试分支汇合并执行位于基础用例验收之后、CP3 确认之前。
- `ascendc-ops-tester` 能根据 `scene` 区分黑盒、ST 工程开发、测试执行、基础用例验收后的汇合执行。
- 白盒设计不会通过 tester 子 Agent 间接派发，避免嵌套子 Agent。
- `task-prompts.md` 中每个新增任务都有明确输入、输出和验收标准。
- `data-flow.md`、`development-log-template.md`、`error-handling.md` 与主 workflow 一致。
