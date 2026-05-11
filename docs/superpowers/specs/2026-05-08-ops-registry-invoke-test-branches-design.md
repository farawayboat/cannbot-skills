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
4. CP2/CP3 门禁采用证据驱动校验：Markdown 报告只作为展示材料，黑盒和白盒是否有效必须由 manifest、result JSON、pytest collect/run evidence 和 `validate-workflow-state.py` 动态对账证明。

新增流程必须保持现有架构原则：

- 主 Agent 负责流程控制、用户确认、日志汇总和阶段门禁。
- Subagent 负责具体执行和结果交付。
- 测试设计审批后锁定；如设计变更，必须重新生成或修订测试设计。
- 每个阶段报告保留 `**状态**:` 字段，但 CP2/CP3 不能只看报告状态；必须同时通过机器证据验证器。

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
- tester 输出的报告数字必须从证据文件动态计算，不能手写替代 `case_manifest.json`、`st_real_result.json`、`pytest_collect.json`、`pytest_result.json` 或 `evidence_index.json`。

## 工作流阶段说明

### 总体调度规则

- CP1 是需求与设计完成后的必需确认点。CP1 通过后，主流程进入阶段二开发，同时并行启动黑盒用例分支。
- CP2 是代码开发完成后的必需确认点。CP2 通过后，主流程进入基础用例验收，同时由主 Agent 直接启动白盒设计与用例生成分支。
- 黑盒和白盒分支不改变阶段一、阶段二的主线流转；它们作为 CP3 前的新增前置条件被收口。
- 测试分支汇合并执行必须放在基础用例验收之后、CP3 之前。基础用例未完成时，不执行黑盒和白盒分支的统一汇合。
- 黑盒或白盒分支失败时，不在总览流程图上画“未通过回到”线；由主 Agent 在汇合或 CP3 前阻塞，并提示重跑或修订对应测试分支。

### 阶段一：需求与设计

阶段一负责把用户需求整理成可开发、可测试的算子规格。

输入：

- 用户提出的算子功能、输入输出、精度、性能、平台和约束要求。
- 现有算子代码、样例或参考实现；如没有，则由主 Agent 按新算子开发流程补齐。

执行内容：

- 主 Agent 组织需求澄清，形成 `operators/{operator_name}/docs/REQUIREMENTS.md`。
- 生成或补齐 `operators/{operator_name}/docs/aclnn{OperatorName}.md`，明确 ACLNN 接口、参数含义、shape/dtype/format 支持范围和异常约束。
- 生成 `operators/{operator_name}/docs/DESIGN.md`，描述核心算法、tiling 策略、核函数拆分、内存规划、边界处理和平台适配。
- 如当前流程仍保留阶段一测试设计入口，该入口只作为文档结构占位；真正的黑盒用例生成延后到 CP1 通过后并行执行。

输出：

- `REQUIREMENTS.md`
- `aclnn{OperatorName}.md`
- `DESIGN.md`
- 阶段一报告，报告中必须包含可解析的 `**状态**:` 字段。

通过条件：

- 需求、接口和设计三类文档都存在，且内容能支撑开发和测试设计。
- 精度标准、异常输入、shape/dtype/format 约束已明确。
- 主 Agent 已向用户展示阶段一产物摘要，进入 CP1 确认。

### CP1 确认

CP1 是“需求与设计是否可以锁定并进入开发”的用户确认点。

输入：

- 阶段一输出的 `REQUIREMENTS.md`、`aclnn{OperatorName}.md`、`DESIGN.md`。
- 主 Agent 提供的需求、接口、设计差异摘要。

执行内容：

- 用户确认需求和设计是否符合预期。
- 主 Agent 记录确认结论，必要时把用户补充意见回写到需求或设计文档。

通过后的去向：

- 主线进入阶段二开发。
- 并行启动黑盒用例分支，输入为 CP1 锁定后的需求、接口和设计文档。

未通过处理：

- 不进入阶段二，也不启动黑盒分支。
- 回到阶段一修订需求、接口或设计，再重新发起 CP1。

### 黑盒用例

黑盒用例分支在 CP1 通过后启动，目标是基于已确认的需求和设计生成从外部行为视角验证算子的 ST 用例。

执行者：

- `ascendc-ops-tester`，调用 `ascendc-st-design` 完成黑盒设计。

输入：

- `operators/{operator_name}/docs/REQUIREMENTS.md`
- `operators/{operator_name}/docs/aclnn{OperatorName}.md`
- `operators/{operator_name}/docs/DESIGN.md`

执行内容：

- 提取功能场景、参数空间、shape/dtype/format 组合、边界值、异常输入和精度标准。
- 生成 L0/L1/L2 分层测试设计。
- 生成可落地的 ST 用例目录和覆盖报告。
- 输出黑盒分支日志摘要，供后续测试分支汇合时引用。

输出：

- `operators/{operator_name}/docs/TEST.md`
- `operators/{operator_name}/tests/st/design/`
- `operators/{operator_name}/tests/st/testcases/`
- 黑盒覆盖或用例摘要。

通过条件：

- 正常、边界、异常场景均已覆盖。
- 精度标准与 `REQUIREMENTS.md`、`DESIGN.md` 一致。
- 生成产物可被 `test-branch-merge-exec` 场景识别。

失败处理：

- 黑盒失败不阻塞阶段二开发的启动。
- 主 Agent 在测试分支汇合或 CP3 前阻塞，要求重跑或修订黑盒产物。
- 如失败来自需求或设计变更，必须先更新阶段一文档，再重新生成黑盒用例。

### 阶段二：开发

阶段二负责把 CP1 锁定的设计实现为可构建、可运行、可进入验收的算子代码。

输入：

- CP1 确认后的需求、接口和设计文档。
- 已有算子工程目录，或由主 workflow 创建的算子目录骨架。
- 黑盒分支可以并行运行，但阶段二开发不依赖黑盒分支完成。

执行内容：

- A1 轨道完成算子实现、host 侧接口适配、kernel 侧核心逻辑和必要的 tiling 逻辑。
- A2 轨道完成基础 UT 或局部验证用例。
- B 轨道完成 C++ ST 测试工程、构建脚本和基础执行链路。
- 主 Agent 汇总开发日志、构建结果和基础自检结果。

输出：

- 算子源码、host/kernel 代码和构建配置。
- 基础 UT、基础 ST 或等价的开发期验证产物。
- 阶段二开发报告，报告中必须包含可解析的 `**状态**:` 字段。

通过条件：

- 算子代码已完成主要功能开发。
- 本地或远端构建链路可执行，失败项已有明确原因。
- 基础开发期验证产物已具备进入 CP2 的条件。

### CP2 确认

CP2 是“代码开发是否完成，可以进入验收和白盒设计”的用户确认点。

输入：

- 阶段二代码变更摘要。
- 构建结果、基础 UT/ST 结果或无法执行原因。
- 主 Agent 对未完成项、风险项和下一步验收动作的说明。

执行内容：

- 用户确认开发结果是否可以进入下一步。
- 主 Agent 锁定当前源码版本，作为白盒设计与基础用例验收的输入基线。

通过后的去向：

- 进入基础用例验收。
- 由主 Agent 直接启动白盒设计与用例生成分支。

未通过处理：

- 回到阶段二修订代码或基础测试工程。
- 不启动白盒设计，避免基于未确认代码生成失效用例。

### 白盒设计

白盒设计分支在 CP2 通过后启动，目标是基于已完成的源码结构，从内部路径、参数分支和边界条件角度补齐测试设计与 pytest 用例。

执行者：

- 主 Agent 直接编排 `ascendc-whitebox-design`。
- 不通过 `ascendc-ops-tester` 转派，避免 tester 子 Agent 再派生白盒 skill 内部子 Agent。

输入：

- `operators/{operator_name}/` 下的完整算子源码。
- 目标平台，优先从 `REQUIREMENTS.md` 或 `DESIGN.md` 读取；缺失时默认 `ascend950`。
- 覆盖档位，默认 `medium`。
- 输出目录 `operators/{operator_name}/tests/whitebox/`。

执行内容：

- 分析源码入口、关键路径、分支条件、参数约束和潜在异常路径。
- 执行 `ascendc-whitebox-design` 的完整流程，包含源码路径分析、参数定义、测试设计、交叉验证、用例生成和 pytest 生成。
- 主 workflow 调用时明确声明允许继续生成 `cases.json`、`coverage_report.json`、`review_report.json` 和 `test_{op}.py`，避免子流程停在 Step 4 闸门。

输出：

- `operators/{operator_name}/tests/whitebox/test_design.md`
- `operators/{operator_name}/tests/whitebox/cases.json`
- `operators/{operator_name}/tests/whitebox/coverage_report.json`
- `operators/{operator_name}/tests/whitebox/review_report.json`
- `operators/{operator_name}/tests/whitebox/test_{op_name}.py`

通过条件：

- 白盒 verification 不存在阻塞 fail。
- `cases.json` 和 `test_{op_name}.py` 已生成。
- `python -m py_compile test_{op_name}.py` 通过。
- `pytest --collect-only test_{op_name}.py` 通过并生成 `tests/whitebox/results/pytest_collect.json`。
- `pytest test_{op_name}.py` 通过并生成 `tests/whitebox/results/pytest_result.json`。
- `cases.json` 中启用 case_id、pytest 收集 case_id、pytest 通过 case_id 必须动态一致；不能把 `cases.json` 条目数直接当作白盒通过数。

失败处理：

- 白盒失败不画回退线。
- 主 Agent 在测试分支汇合或 CP3 前阻塞，要求重跑白盒设计或修订源码。
- 如失败来自源码变更，必须基于最新 CP2 后源码重新执行白盒分支。

### 基础用例验收

基础用例验收在 CP2 通过后进入，位置在测试分支汇合之前。

输入：

- 阶段二生成的算子代码、构建脚本、基础 UT/ST 或等价验证用例。
- CP2 确认后的源码基线。

执行内容：

- 构建算子工程。
- 执行基础 UT、基础 ST 或当前 workflow 已定义的开发期验收用例。
- 记录失败项、环境缺失项和已通过项。

输出：

- 基础用例验收报告或日志摘要。
- 报告中必须包含可解析的 `**状态**:` 字段。

通过条件：

- 基础用例验收状态为通过，或存在明确的环境原因且由主 Agent 标记为可接受风险。
- 验收结果已可作为后续黑盒、白盒测试分支汇合的输入。

失败处理：

- 不进入测试分支汇合。
- 回到阶段二修订代码、测试工程或运行环境问题。

### 测试分支汇合并执行

测试分支汇合并执行放在基础用例验收之后、CP3 之前，负责把基础用例、黑盒用例和白盒用例统一收口。

执行者：

- `ascendc-ops-tester`，执行 `test-branch-merge-exec` 场景。

输入：

- 基础用例验收结果或日志摘要。
- 黑盒分支输出的 `TEST.md`、`tests/st/design/`、`tests/st/testcases/`。
- 白盒分支输出的 `tests/whitebox/` 全量产物。

执行内容：

- 校验黑盒和白盒产物完整性。
- 在可用环境中执行可运行的黑盒、白盒测试项。
- 生成并校验黑盒 `tests/st/case_manifest.json`、`tests/st/results/st_real_result.json`。
- 生成并校验白盒 `tests/whitebox/results/pytest_collect.json`、`tests/whitebox/results/pytest_result.json`。
- 生成 `tests/reports/evidence_index.json`，引用参与 CP3 判定的机器证据。
- 对缺少运行环境或依赖的测试项记录未执行原因，不伪造通过；CP3 需要真实执行证据时，环境缺失默认阻塞。
- 合并基础用例、黑盒、白盒结果，输出 CP3 前摘要。

输出：

- 测试分支汇合执行摘要。
- `tests/reports/evidence_index.json`。
- 可解析 `**状态**:` 字段。

通过条件：

- 基础用例结果已纳入汇总。
- 黑盒 required case_id 均在 result JSON 中有通过或明确路由证据。
- 白盒启用 case_id 在 pytest collect/run evidence 中全部闭环。
- Markdown 汇总数字与 evidence JSON 动态一致。
- 汇总状态可被主 Agent 用于 CP3 前置判定。

失败处理：

- 不进入 CP3。
- 主 Agent 根据失败来源要求修订代码、黑盒用例或白盒用例后重新汇合执行。

### CP3 确认

CP3 是“基础用例、黑盒分支、白盒分支是否满足继续性能验收或上库”的用户确认点。

进入条件：

- 基础用例验收完成。
- 黑盒用例完成。
- 白盒设计与用例生成完成。
- 测试分支汇合并执行完成，且汇总状态可解析。

执行内容：

- 主 Agent 展示测试分支汇合摘要、失败项、未执行项和风险说明。
- 用户确认是否进入性能验收，或在允许跳过性能验收的情况下直接进入阶段四上库。

通过后的去向：

- 进入 `3.1 性能验收`。
- 或按当前 workflow 规则跳过性能验收，直接进入阶段四上库。

### 3.1 性能验收

性能验收保持原主流程语义不变，只是入口从原来的 CP2 后推进，调整为测试分支汇合并执行通过并完成 CP3 确认后进入。

输入：

- CP3 确认结果。
- 算子构建产物、性能基线、性能指标和测试数据。

执行内容：

- 执行性能测试、Profiling 或当前 workflow 已定义的性能验收动作。
- 对比性能目标、基线或用户指定阈值。
- 汇总性能瓶颈、优化建议和是否满足上库条件。

输出：

- 性能验收报告。
- 可解析 `**状态**:` 字段。

通过条件：

- 性能指标满足要求，或用户确认当前性能风险可接受。
- 进入 CP4 确认。

### 阶段四：上库

阶段四负责把已通过测试分支和必要验收的算子产物整理为可提交状态。

进入条件：

- CP3 确认后跳过性能验收；或
- 性能验收完成并通过 CP4 确认。

执行内容：

- 整理代码、文档、测试产物和验收摘要。
- 检查上库前必要文件是否齐全。
- 汇总黑盒、白盒、基础用例和性能验收结果，作为上库说明的一部分。

输出：

- 上库准备报告。
- 最终代码、文档和测试目录。
- 可解析 `**状态**:` 字段。

通过条件：

- 必要产物齐全。
- 未关闭风险已在报告中说明。
- 进入 CP5 确认。

### CP4、CP5 与完成

CP4 是性能验收后的确认点；如果 CP3 阶段选择跳过性能验收，则不需要经过 CP4。

CP5 是上库前最终确认点。

执行内容：

- CP4：确认性能验收结论，决定是否进入阶段四上库。
- CP5：确认上库材料、测试摘要和风险说明，决定是否结束 workflow。

完成条件：

- 阶段四状态通过。
- CP5 确认通过。
- 主 Agent 输出最终摘要，包含需求设计、代码开发、基础用例、黑盒用例、白盒用例、性能验收和上库状态。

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
| CP2 前门禁 | 黑盒证据对账 | L0/L1/L2 CSV、`case_manifest.json`、`st_dev_result.json` | `validate-workflow-state.py --stage cp2` 输出 |
| CP2 后 | 白盒设计与用例生成 | 完整算子源码、平台信息、覆盖档位 | `tests/whitebox/` 全量白盒产物 + pytest evidence |
| CP2 后 | 基础用例验收 | UT、ST 基础用例、算子构建产物 | 基础用例验收结果 |
| 基础用例验收后 | 测试分支汇合并执行 | 基础用例验收结果、黑盒产物、白盒产物 | 测试分支执行结果、pytest evidence、`evidence_index.json` 与汇总摘要 |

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
| `plugins-official/ops-registry-invoke/workflow/resources/validate-workflow-state.py` | 增加黑盒 manifest/result、白盒 pytest evidence 和 evidence_index 动态对账 |
| `tests/unit/teams/test-ops-registry-workflow-validator.sh` | 增加匿名 fixture，验证证据缺失、数量不一致和通过路径 |

## 验收清单

- 工作流文档能表达两个并行测试分支。
- 黑盒用例设计在 CP1 后与阶段二开发并行启动，并在测试分支汇合并执行前完成。
- 主 Agent 在 CP2 后直接编排白盒分支，并在测试分支汇合并执行前完成。
- 测试分支汇合并执行位于基础用例验收之后、CP3 确认之前。
- `ascendc-ops-tester` 能根据 `scene` 区分黑盒、ST 工程开发、测试执行、基础用例验收后的汇合执行。
- 白盒设计不会通过 tester 子 Agent 间接派发，避免嵌套子 Agent。
- `task-prompts.md` 中每个新增任务都有明确输入、输出和验收标准。
- `data-flow.md`、`development-log-template.md`、`error-handling.md` 与主 workflow 一致。
- validator 不依赖具体算子名；测试 fixture 使用通用目录和 case_id，不在工程中引入真实算子样例。
