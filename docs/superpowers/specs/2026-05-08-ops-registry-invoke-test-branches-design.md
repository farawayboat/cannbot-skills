# ops-registry-invoke 测试分支工作流设计

## 背景

`plugins-official/ops-registry-invoke/workflow/SKILL.md` 当前已经覆盖算子开发的需求分析、方案设计、迭代开发、验收和上库流程。测试相关能力主要集中在两个位置：

- 阶段一的 `1.4 测试设计`：由 `ascendc-ops-tester` 调用 `ascendc-st-design` 生成 ST 测试设计和用例。
- 阶段二的 `A2` 与 `B` 轨道：分别完成 UT 开发和 C++ ST 测试工程开发。

当前缺口是：黑盒用例没有明确绑定到“需求与设计完成后”的门禁；白盒测试设计能力已经有 `ascendc-whitebox-design`，但没有接入 `ops-registry-invoke` 的主工作流和 tester agent。

## 目标

在现有工作流基础上增加两个由 Subagent 执行的并行测试分支：

1. 需求和设计完成后生成黑盒用例。
2. 代码开发完成后生成白盒设计，并继续生成 `cases.json` 和 `test_{op}.py`。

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
| 白盒设计生成 | `ascendc-whitebox-design` | 分析源码路径、参数空间和约束，生成白盒设计、用例组合和 pytest |
| 平台架构映射 | `ascendc-npu-arch` | 白盒流程需要在 Step 2 前确认平台 npuarch |

## 推荐方案

扩展 `ascendc-ops-tester`，不新增独立白盒 agent。

理由：

- 测试设计、测试用例生成和测试执行都属于 tester 职责边界。
- 现有工作流已经通过 `ascendc-ops-tester` 承接 ST 测试设计和执行，继续扩展场景比新增 agent 更符合当前组织方式。
- 白盒流程需要和黑盒/ST/UT 结果一起进入汇合验证门禁，统一由 tester 输出日志摘要更便于主 Agent 汇总。

## 新工作流

### Markdown 流程图

```mermaid
graph LR
    A["1.1 开发准备<br/>LOG / issues"] --> B["1.2 需求分析<br/>REQUIREMENTS + ACLNN文档"]
    B --> CP1{"⛔ CP1<br/>需求确认"}

    CP1 --> C["1.3 方案设计<br/>DESIGN + PLAN"]
    C --> D["1.3R 方案评审<br/>DESIGN_REVIEW"]
    C --> E["1.4B 黑盒用例设计<br/>TEST.md + ST L0/L1/L2"]
    D -->|失败后重跑| C
    D --> CP2{"⛔ CP2<br/>设计+黑盒确认"}
    E --> CP2

    CP2 --> F["迭代一/二<br/>骨架到策略整合"]
    F --> G["迭代三 A1-Main<br/>全功能实现"]
    G --> H["迭代三 A2<br/>全覆盖 UT"]
    G --> I["迭代三 B<br/>CXX 全量 ST"]
    G --> J["迭代三 C-Whitebox<br/>cases.json + test_op.py"]

    H --> K["迭代三汇合验证<br/>UT + ST + 白盒"]
    I --> K
    J --> K
    K --> L["测试工程师验收<br/>通过率全通过"]

    L --> CP3{"⚪ CP3<br/>是否性能验收"}
    CP3 -->|继续| M["3.1 性能达标验收"]
    CP3 -->|跳过| N["阶段四 上库"]
    M --> CP4{"⚪ CP4<br/>进入上库确认"}
    CP4 --> N
    N --> O["4.1 文档与示例"]
    O --> P["4.2 代码检视"]
    P --> CP5{"⚪ CP5<br/>检视确认"}
    CP5 --> Q["4.3 开发总结"]
    Q --> R["✅ 完成"]

    style CP1 fill:#ffd93d
    style CP2 fill:#ffd93d
    style CP3 fill:#ffd93d
    style CP4 fill:#ffd93d
    style CP5 fill:#ffd93d
    style E fill:#dcfce7
    style J fill:#ede9fe
    style R fill:#4caf50
```

**图例**：⛔ 必需确认  ⚪ 可选确认

> Mermaid 图中将 `test_{op}.py` 简写为 `test_op.py`，避免花括号被 Mermaid 解析为节点语法；正式交付文件名仍以本文后续 `test_{op_name}.py` / `test_{op}.py` 约定为准。

流程图文件：

- SVG: `2026-05-08-ops-registry-invoke-test-branches-flow.svg`
- PNG: `2026-05-08-ops-registry-invoke-test-branches-flow.png`

![ops-registry-invoke 测试分支工作流](2026-05-08-ops-registry-invoke-test-branches-flow.png)

### 阶段一：需求与设计

`1.4 测试设计` 调整为 `1.4B 黑盒用例设计`，进入条件从“CP1 用户确认通过”调整为“`1.3 方案设计` 完成，且可读取 `REQUIREMENTS.md`、`aclnn{OperatorName}.md`、`DESIGN.md`”。

并行关系：

```text
1.3 方案设计完成
  ├─ 1.3R 方案评审
  └─ 1.4B 黑盒用例设计
```

CP2 前置条件：

- `1.3R` 方案评审报告状态为 `✅通过`。
- `1.4B` 黑盒用例设计完成，生成 `docs/TEST.md` 和 `tests/st/testcases/`。
- 如 `1.3R` 失败导致 `DESIGN.md` 修订，必须重跑或修订 `1.4B`，确保 TEST 与最终 DESIGN 一致。

### 阶段二：开发

在迭代三 `A1-Main 全功能实现` 编译通过后新增 `C-Whitebox` 分支：

```text
迭代三 A1-Main 编译通过
  ├─ A2 全覆盖 UT
  ├─ B C++ 全量 ST 用例开发
  └─ C-Whitebox 白盒设计与用例生成
```

`C-Whitebox` 调用 `ascendc-whitebox-design`，并在主 workflow 的任务参数中明确声明“执行完整白盒流程”，允许继续生成 `cases.json`、`coverage_report.json`、`review_report.json` 和 `test_{op}.py`。该声明等价于 `ascendc-whitebox-design` Step 4 闸门的显式跳过条件，避免子流程在 Step 4 停住。

汇合验证前置条件从：

```text
A1-Main 编译通过 + A2 UT 通过 + B 用例开发完成
```

扩展为：

```text
A1-Main 编译通过 + A2 UT 通过 + B 用例开发完成 + C-Whitebox 完成
```

## Agent 场景设计

`ascendc-ops-tester` 增加两个场景。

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

### scene: whitebox-design

输入：

- 算子源码路径：`operators/{operator_name}/`
- 目标平台：优先读取 `REQUIREMENTS.md` 或 `DESIGN.md` 中的目标平台；缺失时默认 `ascend950`
- 覆盖档位：默认 `medium`
- 输出目录：`operators/{operator_name}/tests/whitebox/`

执行：

- 调用 `ascendc-whitebox-design`。
- 明确采用完整流程，生成最终 cases 和 pytest。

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

## 数据流变更

| 阶段 | 分支 | 输入 | 输出 |
|---|---|---|---|
| 阶段一 | 1.4B 黑盒用例设计 | `REQUIREMENTS.md`、`aclnn{OperatorName}.md`、`DESIGN.md` | `TEST.md`、`tests/st/design/`、`tests/st/testcases/` |
| 阶段二 | C-Whitebox 白盒设计与用例生成 | 完整算子源码、平台信息、覆盖档位 | `tests/whitebox/` 全量白盒产物 |
| 阶段二汇合验证 | 汇合门禁 | UT、ST、Whitebox 产物 | `iter3-integration-report.md` |

## 错误处理

### 黑盒分支失败

失败类型：

- DESIGN 与 TEST 不一致。
- 参数约束提取不完整。
- L0/L1/L2 用例生成失败。
- 覆盖报告缺失。

处理策略：

1. 回退到 `1.4B 黑盒用例设计`。
2. 如失败原因来自 DESIGN 修订，先完成 `1.3R` 修复，再重跑黑盒设计。
3. 连续两轮失败后，按通用问题分离规则创建 issue 文件，并阻塞 CP2。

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
4. 白盒分支未完成时，禁止进入迭代三汇合验证。

## 需要修改的文件

| 文件 | 修改内容 |
|---|---|
| `plugins-official/ops-registry-invoke/workflow/SKILL.md` | 更新总览流程图、阶段一黑盒分支、阶段二 C-Whitebox 轨道和汇合验证门禁 |
| `plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md` | 新增 `1.4B 黑盒用例设计` 和 `C-Whitebox 白盒设计与用例生成` 的 Task 调用参数 |
| `plugins-official/ops-registry-invoke/workflow/resources/data-flow.md` | 增加黑盒/白盒输入输出、测试用例分发和路径速查 |
| `plugins-official/ops-registry-invoke/workflow/resources/development-log-template.md` | 增加黑盒/白盒进度项和交付件记录 |
| `plugins-official/ops-registry-invoke/workflow/resources/error-handling.md` | 增加黑盒/白盒失败处理和回退策略 |
| `plugins-official/ops-registry-invoke/agents/ascendc-ops-tester.md` | 增加 `ascendc-whitebox-design`、`ascendc-npu-arch` skill 声明和两个新场景 |

## 验收清单

- 工作流文档能表达两个并行测试分支。
- 黑盒用例设计在 CP2 前完成，并受设计修订影响重新生成。
- 白盒分支在迭代三全功能代码编译通过后启动，并在汇合验证前完成。
- `ascendc-ops-tester` 能根据 `scene` 区分黑盒、白盒、ST 工程开发和测试执行。
- `task-prompts.md` 中每个新增任务都有明确输入、输出和验收标准。
- `data-flow.md`、`development-log-template.md`、`error-handling.md` 与主 workflow 一致。
