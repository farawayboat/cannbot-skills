# Ops Registry Invoke 测试分支实施计划

> **给智能体执行者：** 必须使用 `superpowers:subagent-driven-development`（推荐）或 `superpowers:executing-plans` 按任务逐项实施。本计划使用复选框（`- [ ]`）跟踪步骤。

**目标：** 按 `docs/superpowers/specs/2026-05-08-ops-registry-invoke-test-branches-design.md` 落地 `ops-registry-invoke` 的黑盒、白盒测试分支和 CP3 前汇合执行流程，并补齐证据驱动门禁，防止报告数字替代真实执行结果。

**架构：** 保持现有主 Agent 编排模型，不新增独立白盒 Agent。CP1 后由 `ascendc-ops-tester` 执行黑盒用例设计；CP2 后由主 Agent 直接编排 `ascendc-whitebox-design` 完成白盒设计与用例生成；基础用例验收完成后，再由 tester 汇合黑盒、白盒分支并执行。CP2/CP3 只接受 manifest、result JSON、pytest collect/run evidence 和 `evidence_index.json` 的动态对账结果，Markdown 报告只作为展示材料。

**技术栈：** Markdown 工作流文档、Mermaid 流程图、CANNBot Agent/任务提示词约定、仓库现有 shell 测试套件。

---

## 文件结构

- 修改 `plugins-official/ops-registry-invoke/workflow/SKILL.md`
  - 负责主工作流、阶段门禁、测试分支顺序和确认点文案。
- 修改 `plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md`
  - 负责子 Agent 调用参数、主 Agent 直接编排白盒技能的参数、恢复映射和新增场景提示词。
- 修改 `plugins-official/ops-registry-invoke/agents/ascendc-ops-tester.md`
  - 负责 tester 场景路由和输出要求；不声明 `ascendc-whitebox-design`。
- 修改 `plugins-official/ops-registry-invoke/workflow/resources/data-flow.md`
  - 负责输入输出路径、报告文件和 tag 映射。
- 修改 `plugins-official/ops-registry-invoke/workflow/resources/development-log-template.md`
  - 负责 LOG.md 进度项、交付件和恢复记录。
- 修改 `plugins-official/ops-registry-invoke/workflow/resources/error-handling.md`
  - 负责黑盒、白盒、汇合执行失败时的重试和 CP3 阻塞规则。
- 修改 `plugins-official/ops-registry-invoke/workflow/resources/validate-workflow-state.py`
  - 负责 CP2/CP3 的黑盒 manifest/result、白盒 cases/pytest evidence、证据索引动态对账。
- 修改 `tests/unit/teams/test-ops-registry-workflow-validator.sh`
  - 使用匿名 fixture 验证门禁失败和通过路径；fixture 不写入具体算子名。
- 验证使用仓库已有检查，不新增执行框架。

## 2026-05-11 证据驱动修订

本轮修订替换“报告存在即可”的旧判定，规则如下：

- 黑盒 CSV 通过 `tests/st/case_manifest.json` 规范化；CP2 需要 `tests/st/results/st_dev_result.json` 覆盖全部 required case_id。
- CP3 需要 `tests/st/results/st_real_result.json` 覆盖全部 required case_id；Mock 若没有调用待测 registry 工程实现，必须标记 `smoke_only: true`，不得计入有效通过数。
- 白盒 `cases.json` 只是用例定义；`tests/whitebox/results/pytest_collect.json` 必须证明 pytest 收集到了全部启用 case_id，`tests/whitebox/results/pytest_result.json` 必须证明这些 case_id 全部执行通过。
- `tests/reports/evidence_index.json` 汇总参与 CP3 判定的证据路径和动态统计；Markdown 报告数字必须与 JSON evidence 一致。
- validator 和测试 fixture 只使用 `{operator_name}`、`generic_case`、`WB_GENERIC_*` 这类通用占位，不引入具体算子工程。

---

## 测试计划

本变更主要修改 workflow、agent 和资源文档，测试目标是证明流程门禁、Agent 调度边界、产物路径和 Mermaid 图语法都和设计一致。

### 1. 门禁位置一致性

验证 CP1/CP2/CP3 的语义没有回到旧流程。

```bash
rg -n 'CP1：需求与设计完成|CP2：代码开发完成|CP3：基础用例验收完成' \
  plugins-official/ops-registry-invoke/workflow/SKILL.md

python3 - <<'PY'
from pathlib import Path

files = [
    Path('plugins-official/ops-registry-invoke/workflow/SKILL.md'),
    Path('plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md'),
]
bad_phrases = [
    '需求分析后确认进入' + '设计',
    '设计完成后确认进入' + '开发',
    '保留 CP2 与 ' + '`1.3R`',
]
failed = False
for path in files:
    text = path.read_text(encoding='utf-8')
    for phrase in bad_phrases:
        if phrase in text:
            print(f'{path}: old gate wording found: {phrase}')
            failed = True
raise SystemExit(1 if failed else 0)
PY
```

预期：

- 第一条命令能找到新的 CP1/CP2/CP3 说明。
- 第二段脚本无输出，退出码为 0。

### 2. 白盒调度边界

验证白盒由主 Agent 直接编排，tester 不声明也不转派 `ascendc-whitebox-design`。

```bash
rg -n '主 Agent 直接编排 `ascendc-whitebox-design`|不得通过 `ascendc-ops-tester`' \
  plugins-official/ops-registry-invoke/workflow/SKILL.md \
  plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md

! rg -n 'ascendc-whitebox-design|ascendc-npu-arch' \
  plugins-official/ops-registry-invoke/agents/ascendc-ops-tester.md
```

预期：

- 第一条命令能找到主 Agent 直接编排和禁止 tester 转派的说明。
- 第二条命令无输出，确认 tester metadata 和正文都没有声明白盒 skill。

### 3. 测试分支产物和报告字段

验证黑盒、白盒、汇合执行的关键产物和可解析状态字段都写入 workflow 资源文档。

```bash
rg -n 'TEST\.md|tests/st/testcases|case_manifest\.json|st_dev_result\.json|st_real_result\.json|tests/whitebox|cases\.json|pytest_collect\.json|pytest_result\.json|evidence_index\.json|test_\{op_name\}\.py|test-branches-merge-exec-report\.md|\*\*状态\*\*:' \
  plugins-official/ops-registry-invoke/workflow/SKILL.md \
  plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md \
  plugins-official/ops-registry-invoke/workflow/resources/data-flow.md \
  plugins-official/ops-registry-invoke/workflow/resources/development-log-template.md \
  plugins-official/ops-registry-invoke/workflow/resources/error-handling.md
```

预期：能找到黑盒 `TEST.md`、ST 用例目录、黑盒 manifest/result、白盒 `cases.json`、白盒 pytest evidence、汇合执行报告、证据索引和 `**状态**:` 字段。

### 4. Mermaid 语法

必须执行 Mermaid 语法解析；浏览器渲染只作为可选辅助检查。当前环境可能缺少可执行 chromium，因此 `mmdc` 渲染失败时只记录环境原因，不作为阻塞门禁。

语法门禁使用 Mermaid flowchart parser，不依赖浏览器：

````bash
MERMAID_CHECK_DIR=/tmp/mermaid-check
rm -rf "$MERMAID_CHECK_DIR"
mkdir -p "$MERMAID_CHECK_DIR"
npm --prefix "$MERMAID_CHECK_DIR" install mermaid@10.9.4
node --input-type=module - <<'JS'
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const base = '/tmp/mermaid-check/node_modules/mermaid/dist';
const flowDbFile = fs.readdirSync(base).find((name) => /^flowDb-.*\.js$/.test(name));
if (!flowDbFile) throw new Error('flowDb parser not found');
const { p: parser } = await import(pathToFileURL(path.join(base, flowDbFile)).href);

const files = [
  'plugins-official/ops-registry-invoke/workflow/SKILL.md',
  'docs/superpowers/specs/2026-05-08-ops-registry-invoke-test-branches-design.md',
  'docs/superpowers/plans/2026-05-08-ops-registry-invoke-test-branches.md',
];

const noop = () => undefined;
function parseFlowchart(block) {
  let first = true;
  parser.yy = {
    lex: { firstGraph: () => { const value = first; first = false; return value; } },
    setDirection: noop,
    addSubGraph: () => '',
    setAccTitle: noop,
    setAccDescription: noop,
    addLink: noop,
    addVertex: noop,
    addClass: noop,
    setClass: noop,
    setClickEvent: noop,
    setTooltip: noop,
    setLink: noop,
    updateLink: noop,
    updateLinkInterpolate: noop,
    destructLink: () => ({ type: 'arrow_point', stroke: 'normal', length: 1 }),
    parseError: (str) => { throw new Error(str); },
  };
  parser.parse(block);
}

let total = 0;
for (const file of files) {
  const text = fs.readFileSync(file, 'utf8');
  const blocks = [...text.matchAll(/```mermaid\n([\s\S]*?)```/g)].map((m) => m[1]);
  console.log(`${file}: ${blocks.length} mermaid block(s)`);
  blocks.forEach((block, index) => {
    parseFlowchart(block);
    console.log(`  block ${index + 1}: ok`);
    total++;
  });
}
console.log(`mermaid flowchart parse ok: ${total} block(s)`);
JS
````

预期：所有 Mermaid block 输出 `ok`。

### 5. 仓库回归

```bash
git diff --check
./tests/run-tests.sh --fast
```

预期：

- `git diff --check` 无输出，退出码为 0。
- fast 测试摘要为 `Tests run: 9`、`Passed: 9`、`Failed: 0`、`STATUS: PASSED`。

---

### 任务 1：更新主流程顺序

**文件：**
- 修改：`plugins-official/ops-registry-invoke/workflow/SKILL.md:48`

- [ ] **步骤 1：替换总体 Mermaid 流程图**

用以下内容替换当前 `### 总体流程` Mermaid 块：

````markdown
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
````

- [ ] **步骤 2：更新确认点说明**

替换 CP 说明为：

```markdown
**确认点说明**：
- CP1：需求与设计完成后确认进入开发；CP1 通过后同步启动黑盒用例分支
- CP2：代码开发完成后确认进入基础用例验收；CP2 通过后启动白盒设计与用例生成分支
- CP3：基础用例验收完成，且黑盒/白盒测试分支汇合并执行后，确认是否继续性能验收
- CP4：性能验收后确认进入上库（仅当执行性能验收时）
- CP5：上库前最终确认
```

- [ ] **步骤 3：运行聚焦检查**

```bash
git diff --check -- plugins-official/ops-registry-invoke/workflow/SKILL.md
```

预期：无输出，退出码为 0。

- [ ] **步骤 4：提交**

```bash
git add plugins-official/ops-registry-invoke/workflow/SKILL.md
git commit -m "docs: update ops registry test branch workflow"
```

---

### 任务 2：补充阶段细节

**文件：**
- 修改：`plugins-official/ops-registry-invoke/workflow/SKILL.md:73`
- 修改：`plugins-official/ops-registry-invoke/workflow/SKILL.md:203`
- 修改：`plugins-official/ops-registry-invoke/workflow/SKILL.md:380`
- 修改：`plugins-official/ops-registry-invoke/workflow/SKILL.md:453`

- [ ] **步骤 1：改写阶段三详情**

用以下内容替换阶段三 `<details>` 块：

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

- [ ] **步骤 2：将测试设计改为黑盒用例设计**

将现有 `## 1.4 测试设计` 小节改为：

```markdown
## 黑盒用例设计

**进入条件**：CP1 用户确认通过（与阶段二开发并行，不阻塞阶段二启动）

**子 Agent**：`ascendc-ops-tester` (scene: blackbox-design) - [详细调用参数](resources/task-prompts.md#黑盒用例设计)

**Checklist**：
- [ ] 黑盒测试设计文档已生成
- [ ] L0/L1/L2 黑盒用例已生成
- [ ] 覆盖报告已生成
```

同时调整阶段一和阶段二确认点：

- 原 `1.2` 中的 `⛔ CP1 用户确认` 不再作为全局 CP1；如仍需用户确认需求分析结果，改为阶段内普通确认，不影响 CP 编号。
- `1.3R` 方案评审状态为 `✅通过` 后触发全局 `⛔ CP1 用户确认`，确认内容为需求、接口、设计和评审结果是否可以进入开发。
- 黑盒用例设计进入条件为全局 CP1 用户确认通过；黑盒分支与阶段二开发并行，不阻塞阶段二启动。
- 阶段二进入条件从 `CP2 用户确认通过` 改为 `CP1 用户确认通过`。
- 删除原 `1.4` 中的 `⛔ CP2 用户确认`；CP2 后移到阶段二代码开发完成后。
- 不把 CP1 或 CP2 绑定到黑盒分支完成；黑盒失败只在测试分支汇合或 CP3 前阻塞。

- [ ] **步骤 3：在阶段二轨道表增加白盒分支**

在阶段二轨道表中增加：

```markdown
| **白盒设计与用例生成** | 白盒设计与用例生成 | 主 Agent 直接编排 `ascendc-whitebox-design` | CP2 确认 |
```

将执行模式改为：

```markdown
**执行模式**：阶段二保持 A1-Main/A2/B 迭代开发；CP2 后主 Agent 直接编排白盒设计与用例生成，不经由 tester 转派。迭代三基础用例验收完成后，再汇合黑盒与白盒测试分支并执行，执行结果进入 CP3。
```

- [ ] **步骤 4：新增白盒设计与用例生成小节**

在阶段二轨道表后增加：

```markdown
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
```

- [ ] **步骤 5：将 CP2 后移到开发完成后**

在阶段二代码开发完成后、基础用例验收前增加：

```markdown
**⛔ CP2 用户确认**：**前置条件**：阶段二代码开发完成，A1-Main/A2/B 开发期产物齐备，开发期汇合验证无阻塞失败。向用户展示代码变更摘要、构建结果、开发期验证结果和剩余风险，询问 `代码开发已完成，是否批准进入基础用例验收并启动白盒设计？`

**CP2 反馈**：用户提出修改意见时，调用对应 Subagent 修订代码、测试工程或文档，修订后重新确认。

**CP2 通过后动作**：
- 进入基础用例验收。
- 主 Agent 直接编排白盒设计与用例生成。
```

- [ ] **步骤 6：在 CP3 前增加测试分支汇合并执行**

在 `# 阶段三：验收阶段` 下、`## 3.1 性能达标验收（可选）` 前增加：

```markdown
## 3.0 测试分支汇合并执行

**进入条件**：基础用例验收完成 + 黑盒用例设计完成 + 白盒设计与用例生成完成

**子 Agent**：`ascendc-ops-tester` (scene: test-branch-merge-exec) - [详细调用参数](resources/task-prompts.md#30-测试分支汇合并执行)

**⚠️ 汇合执行通过判定**：检查报告 `**状态**:` 字段 = `✅通过`。黑盒和白盒测试项必须有执行结果，无法执行的项必须记录环境原因。**失败处理**：如状态 = `❌失败`，禁止触发 CP3。

**⚪ CP3 用户确认**：向用户展示基础用例验收、黑盒测试、白盒测试汇总结果，询问是否继续性能验收。

**Git 操作**：`git add operators/{operator_name}/ && git commit -m "feat({operator_name}): 测试分支汇合执行完成" && git tag operators/{operator_name}/test-branches-passed`
```

- [ ] **步骤 7：更新 3.1 进入条件**

```markdown
**进入条件**：CP3 用户确认继续性能验收，且需求文档包含性能指标
```

- [ ] **步骤 8：运行聚焦检查**

```bash
git diff --check -- plugins-official/ops-registry-invoke/workflow/SKILL.md
```

预期：无输出，退出码为 0。

- [ ] **步骤 9：提交**

```bash
git add plugins-official/ops-registry-invoke/workflow/SKILL.md
git commit -m "docs: add ops registry test branch gates"
```

---

### 任务 3：补充任务调用参数

**文件：**
- 修改：`plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md:5`
- 修改：`plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md:219`
- 修改：`plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md:386`

- [ ] **步骤 1：扩展恢复映射表**

在映射表中增加：

```markdown
| 黑盒用例设计 | `ascendc-ops-tester` | 读取日志继续，确认 CP1 已通过 |
| 白盒设计与用例生成 | 主 Agent 直接编排 `ascendc-whitebox-design` | 读取日志继续，确认 CP2 已通过 |
| 3.0 测试分支汇合并执行 | `ascendc-ops-tester` | 读取日志继续，确认基础用例验收已完成 |
```

- [ ] **步骤 2：替换黑盒用例设计提示词**

用以下内容替换现有 `## 1.4 测试设计` 提示词块：

````markdown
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

- [ ] **步骤 3：新增白盒设计与用例生成提示词**

在 B-ST 提示词后增加：

````markdown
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
- operators/{operator_name}/tests/whitebox/results/pytest_collect.json
- operators/{operator_name}/tests/whitebox/results/pytest_result.json
- 主 Agent 汇总白盒执行摘要到 LOG.md

【验收标准】
- verification_report.json 不存在阻塞 fail
- cases.json、coverage_report.json、review_report.json 已生成
- python -m py_compile test_{op_name}.py 通过
- pytest --collect-only test_{op_name}.py 通过并生成 pytest_collect.json；收集 case_id 与 cases.json 启用 case_id 动态一致
- pytest test_{op_name}.py 通过并生成 pytest_result.json；通过 case_id 覆盖 cases.json 全部启用 case_id
```
````

- [ ] **步骤 4：新增测试分支汇合并执行提示词**

在 `## 3.1 性能达标验收` 前增加：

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
- 黑盒 manifest：operators/{operator_name}/tests/st/case_manifest.json
- 黑盒真实执行证据：operators/{operator_name}/tests/st/results/st_real_result.json
- 白盒目录：operators/{operator_name}/tests/whitebox/

【输出】
- 测试分支汇合执行报告：operators/{operator_name}/tests/reports/test-branches-merge-exec-report.md
- 证据索引：operators/{operator_name}/tests/reports/evidence_index.json
- 日志摘要：输出到响应末尾（格式见\"Subagent 日志摘要输出要求\"）

【报告格式】（必须包含以下字段）
**状态**: ✅通过 / ❌失败

**汇总摘要**:
| 验收项 | 结果 | 详情 |
|-------|------|------|
| 基础用例验收 | 通过/失败 | iter3-acceptance-report.md |
| 黑盒测试分支 | 通过/失败/未执行 | case_manifest.json 与 st_real_result.json 动态对账 |
| 白盒测试分支 | 通过/失败/未执行 | cases.json 与 pytest collect/run evidence 动态对账 |

**关键指标**:
- 基础用例通过率: X%
- 黑盒 required case_id 总数: N, 执行通过: M, 失败: F, 未覆盖: K
- 白盒启用 case_id 总数: N, pytest 收集: M, pytest 通过: P, 失败: F, 未执行: K

【验收标准】
- 基础用例验收报告状态为 ✅通过
- 黑盒 case_manifest.json 与 CSV case_id 集合一致，st_real_result.json 覆盖全部 required case_id
- 白盒 pytest_collect.json 与 cases.json 启用 case_id 一致，pytest_result.json 覆盖全部启用 case_id
- evidence_index.json 列出并汇总参与 CP3 判定的机器证据
- 如存在失败项，状态必须为 ❌失败
- 日志摘要已输出
  "
}
```
````

- [ ] **步骤 5：运行聚焦检查**

```bash
git diff --check -- plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md
```

预期：无输出，退出码为 0。

- [ ] **步骤 6：提交**

```bash
git add plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md
git commit -m "docs: add ops registry test branch prompts"
```

---

### 任务 4：调整 Tester Agent 场景

**文件：**
- 修改：`plugins-official/ops-registry-invoke/agents/ascendc-ops-tester.md:1`

- [ ] **步骤 1：更新 metadata**

将 description 改为：

```yaml
description: Ascend C 算子测试工程师，支持黑盒设计、ST测试工程开发、测试执行和测试分支汇合执行场景。
```

检查 metadata 的 skills 列表，确认不新增 `ascendc-whitebox-design` 或 `ascendc-npu-arch`。白盒流程由主 Agent 直接编排，不属于 tester agent 的技能声明。

- [ ] **步骤 2：更新场景路由表**

替换为：

```markdown
| 优先级 | 判断条件 | 执行动作 |
|--------|---------|---------|
| 1 | 主 Agent 明确指定场景（`scene: blackbox-design` / `scene: test-development` / `scene: test-execution` / `scene: test-branch-merge-exec`） | 按指定场景执行 |
| 2 | 用户提供算子接口文档/需求分析文档/算子设计文档，需要生成黑盒测试用例 | 黑盒设计场景 → 调用 `ascendc-st-design` 技能 |
| 3 | 已有测试设计文档和测试用例表，需要开发 ST 测试工程 | 测试工程开发场景 → 执行测试工程开发流程 |
| 4 | 已有 ST 测试工程，需要执行测试和验收 | 测试执行场景 → 执行测试和验收流程 |
| 5 | 基础用例验收后需要汇合黑盒、白盒并执行 | 测试分支汇合执行场景 → 汇总并验收 |
```

- [ ] **步骤 3：增加汇合执行场景**

追加：

```markdown
## 场景四：测试分支汇合并执行

**触发条件**：主 Agent 指定 `scene: test-branch-merge-exec`，且基础用例验收已完成。

**执行方式**：
- 检查 `iter3-acceptance-report.md` 状态为 `✅通过`。
- 检查 `TEST.md`、`tests/st/testcases/`、`tests/st/case_manifest.json`、`tests/st/results/st_real_result.json`、`tests/whitebox/`、`tests/whitebox/results/pytest_collect.json`、`tests/whitebox/results/pytest_result.json` 是否存在。
- 执行可运行的黑盒、白盒测试项，并将执行结果写入机器可读 result JSON。
- 无法执行的测试项必须记录环境原因和恢复建议；CP3 需要真实执行证据时，环境缺失默认阻塞。
- 输出 `tests/reports/test-branches-merge-exec-report.md` 和 `tests/reports/evidence_index.json`，并包含可解析 `**状态**:` 字段。

**失败判定**：
- 基础用例验收未通过。
- 黑盒或白盒产物缺失。
- 黑盒 manifest/result 或白盒 cases/pytest evidence 动态对账不一致。
- 任一可执行测试项失败。
- 存在未执行项但未记录原因。
```

- [ ] **步骤 4：运行聚焦检查**

```bash
git diff --check -- plugins-official/ops-registry-invoke/agents/ascendc-ops-tester.md
```

预期：无输出，退出码为 0。

- [ ] **步骤 5：提交**

```bash
git add plugins-official/ops-registry-invoke/agents/ascendc-ops-tester.md
git commit -m "docs: adjust ops tester test branch scenes"
```

---

### 任务 5：更新数据流和日志模板

**文件：**
- 修改：`plugins-official/ops-registry-invoke/workflow/resources/data-flow.md:7`
- 修改：`plugins-official/ops-registry-invoke/workflow/resources/development-log-template.md:40`

- [ ] **步骤 1：更新数据流轨道说明**

将轨道说明改为：

```markdown
**轨道说明**：A1-Main (主线代码) | A2 (UT开发) | B (C++ ST测试) | 黑盒用例设计 | 白盒设计与用例生成（主 Agent 直接编排）
```

- [ ] **步骤 2：增加数据流行**

增加：

```markdown
| **第一阶段：设计** | CP1 后并行 | **黑盒用例设计** | 黑盒用例设计 | REQUIREMENTS.md + aclnn{OperatorName}.md + DESIGN.md | TEST.md + 黑盒用例 + 覆盖报告 | `operators/{operator_name}/docs/` + `operators/{operator_name}/tests/st/` |
| **第二阶段：开发** | CP2 前门禁 | - | 工作流状态验证 | iter3-integration-report.md + case_manifest.json + st_dev_result.json + 黑盒 CSV | `validate-workflow-state.py --stage cp2` 输出 `STATUS: PASSED` | 控制台 + LOG.md |
| **第二阶段：开发** | CP2 后 | **白盒设计与用例生成** | 主 Agent 直接编排 `ascendc-whitebox-design` | 算子源码 + REQUIREMENTS.md + DESIGN.md | cases.json + test_{op_name}.py + pytest_collect.json + pytest_result.json + 白盒报告 | `operators/{operator_name}/tests/whitebox/` |
| **第三阶段：验收** | 3.0 测试分支汇合并执行 | - | 基础用例验收后汇合黑盒和白盒 | iter3-acceptance-report.md + st_real_result.json + 白盒 evidence | test-branches-merge-exec-report.md + evidence_index.json | `operators/{operator_name}/tests/reports/` |
```

- [ ] **步骤 3：更新文件路径速查表**

增加：

```markdown
| **第二阶段** | 白盒测试目录 | `operators/{operator_name}/tests/whitebox/` |
| | 白盒用例定义 | `operators/{operator_name}/tests/whitebox/cases.json` |
| | 白盒 pytest | `operators/{operator_name}/tests/whitebox/test_{op_name}.py` |
| | 白盒 pytest 收集证据 | `operators/{operator_name}/tests/whitebox/results/pytest_collect.json` |
| | 白盒 pytest 执行证据 | `operators/{operator_name}/tests/whitebox/results/pytest_result.json` |
| **第三阶段** | 测试分支汇合执行报告 | `operators/{operator_name}/tests/reports/test-branches-merge-exec-report.md` |
| | 黑盒真实执行证据 | `operators/{operator_name}/tests/st/results/st_real_result.json` |
| | 测试分支证据索引 | `operators/{operator_name}/tests/reports/evidence_index.json` |
```

- [ ] **步骤 4：更新 tag 表**

增加：

```markdown
| `operators/{operator_name}/test-branches-passed` | 测试分支汇合执行通过 | CP3 前置锚点 |
```

- [ ] **步骤 5：更新 LOG 模板进度行**

在 `development-log-template.md` 中增加：

```markdown
| ├─ 黑盒用例设计 | ⬜ 未开始 | - | - | CP1 后并行 |
| ├─ 白盒设计与用例生成 | ⬜ 未开始 | - | - | CP2 后启动 |
| ├─ 3.0 测试分支汇合并执行 | ⬜ 未开始 | - | - | 基础用例验收后、CP3 前 |
```

- [ ] **步骤 6：更新交付件记录**

增加：

```markdown
- 黑盒用例：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/st/testcases/`
- 黑盒 manifest：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/st/case_manifest.json`
- 黑盒开发期执行证据：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/st/results/st_dev_result.json`
- 黑盒真实执行证据：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/st/results/st_real_result.json`
- 白盒测试目录：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/whitebox/`
- 白盒 pytest 收集证据：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/whitebox/results/pytest_collect.json`
- 白盒 pytest 执行证据：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/whitebox/results/pytest_result.json`
- 测试分支汇合执行报告：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/reports/test-branches-merge-exec-report.md`
- 测试分支证据索引：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/reports/evidence_index.json`
```

- [ ] **步骤 7：运行聚焦检查**

```bash
git diff --check -- plugins-official/ops-registry-invoke/workflow/resources/data-flow.md plugins-official/ops-registry-invoke/workflow/resources/development-log-template.md
```

预期：无输出，退出码为 0。

- [ ] **步骤 8：提交**

```bash
git add plugins-official/ops-registry-invoke/workflow/resources/data-flow.md plugins-official/ops-registry-invoke/workflow/resources/development-log-template.md
git commit -m "docs: update ops registry test branch data flow"
```

---

### 任务 6：更新错误处理

**文件：**
- 修改：`plugins-official/ops-registry-invoke/workflow/resources/error-handling.md:135`

- [ ] **步骤 1：重命名测试设计错误小节**

将 `### 1.4 测试设计` 改为：

```markdown
### 黑盒用例设计
```

- [ ] **步骤 2：增加白盒设计错误处理**

增加：

```markdown
### 白盒设计与用例生成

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

- [ ] **步骤 3：增加汇合执行错误处理**

增加：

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
2. 黑盒产物缺失时，重跑黑盒用例设计。
3. 白盒产物缺失时，重跑白盒设计与用例生成。
4. 执行失败时，记录失败摘要和 issue 链接，阻塞 CP3。
5. 环境缺失时，记录未执行原因和恢复建议；禁止把未执行项计为通过。
```

- [ ] **步骤 4：更新重试阈值表**

增加：

```markdown
| 黑盒用例设计失败 | 2轮 | 设计或约束问题需及时回到文档修订 |
| 白盒设计失败 | 3轮 | 路径和参数空间可能需要多轮收敛 |
| 测试分支汇合执行失败 | 2轮 | CP3 前置门禁，失败需阻塞 |
```

- [ ] **步骤 5：运行聚焦检查**

```bash
git diff --check -- plugins-official/ops-registry-invoke/workflow/resources/error-handling.md
```

预期：无输出，退出码为 0。

- [ ] **步骤 6：提交**

```bash
git add plugins-official/ops-registry-invoke/workflow/resources/error-handling.md
git commit -m "docs: add ops registry test branch error handling"
```

---

### 任务 7：最终验证

**文件：**
- 验证所有修改后的文档和仓库检查。

- [ ] **步骤 1：验证 Mermaid 块数量**

```bash
python3 - <<'PY'
from pathlib import Path
for path in [
    Path('plugins-official/ops-registry-invoke/workflow/SKILL.md'),
    Path('docs/superpowers/specs/2026-05-08-ops-registry-invoke-test-branches-design.md'),
    Path('docs/superpowers/plans/2026-05-08-ops-registry-invoke-test-branches.md'),
]:
    text = path.read_text(encoding='utf-8')
    count = text.count('```mermaid')
    print(f'{path}: {count} mermaid block(s)')
PY
```

预期：三个文件都至少输出 1 个 Mermaid 块。

- [ ] **步骤 2：解析 Mermaid 语法**

````bash
MERMAID_CHECK_DIR=/tmp/mermaid-check
rm -rf "$MERMAID_CHECK_DIR"
mkdir -p "$MERMAID_CHECK_DIR"
npm --prefix "$MERMAID_CHECK_DIR" install mermaid@10.9.4
node --input-type=module - <<'JS'
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const base = '/tmp/mermaid-check/node_modules/mermaid/dist';
const flowDbFile = fs.readdirSync(base).find((name) => /^flowDb-.*\.js$/.test(name));
if (!flowDbFile) throw new Error('flowDb parser not found');
const { p: parser } = await import(pathToFileURL(path.join(base, flowDbFile)).href);

const files = [
  'plugins-official/ops-registry-invoke/workflow/SKILL.md',
  'docs/superpowers/specs/2026-05-08-ops-registry-invoke-test-branches-design.md',
  'docs/superpowers/plans/2026-05-08-ops-registry-invoke-test-branches.md',
];

const noop = () => undefined;
function parseFlowchart(block) {
  let first = true;
  parser.yy = {
    lex: { firstGraph: () => { const value = first; first = false; return value; } },
    setDirection: noop,
    addSubGraph: () => '',
    setAccTitle: noop,
    setAccDescription: noop,
    addLink: noop,
    addVertex: noop,
    addClass: noop,
    setClass: noop,
    setClickEvent: noop,
    setTooltip: noop,
    setLink: noop,
    updateLink: noop,
    updateLinkInterpolate: noop,
    destructLink: () => ({ type: 'arrow_point', stroke: 'normal', length: 1 }),
    parseError: (str) => { throw new Error(str); },
  };
  parser.parse(block);
}

let total = 0;
for (const file of files) {
  const text = fs.readFileSync(file, 'utf8');
  const blocks = [...text.matchAll(/```mermaid\n([\s\S]*?)```/g)].map((m) => m[1]);
  console.log(`${file}: ${blocks.length} mermaid block(s)`);
  blocks.forEach((block, index) => {
    parseFlowchart(block);
    console.log(`  block ${index + 1}: ok`);
    total++;
  });
}
console.log(`mermaid flowchart parse ok: ${total} block(s)`);
JS
````

预期：所有 Mermaid 块输出 `ok`。

说明：`mmdc` 浏览器渲染可作为人工辅助检查；如果因 chromium 二进制或沙箱环境失败，只记录环境原因，不作为本计划的阻塞门禁。

- [ ] **步骤 3：运行空白检查**

```bash
git diff --check
```

预期：无输出，退出码为 0。

- [ ] **步骤 4：运行 fast 测试**

```bash
./tests/run-tests.sh --fast
```

预期摘要：

```text
Tests run: 9
Passed:    9
Failed:    0
STATUS: PASSED
```

- [ ] **步骤 5：提交验证后的文档修正**

仅当验证过程中产生额外文档修正时执行：

```bash
git add plugins-official/ops-registry-invoke docs/superpowers/specs docs/superpowers/plans
git commit -m "docs: finalize ops registry test branch plan"
```

- [ ] **步骤 6：推送 PR 分支**

```bash
git push
```

预期远端输出包含：

```text
View merge request for docs/ops-registry-test-branches:
  https://gitcode.com/cann/cannbot-skills/merge_requests/177
```

---

## 自检

- 规格覆盖：计划覆盖 CP1 后黑盒用例设计、CP2 后主 Agent 直接编排白盒设计与用例生成、基础用例验收后汇合执行、CP3 前置门禁、tester 场景调整、任务提示词、数据流、日志模板、错误处理和验证。
- 命名一致性：分支名称统一为 `黑盒用例设计`、`白盒设计与用例生成`、`测试分支汇合并执行`；不再使用旧的阶段编号或白盒轨道前缀作为标题或流程节点。
- 流程图一致性：黑盒和白盒失败都不在总览流程图上画回退线；失败处理只保留在错误处理章节。
- 调度一致性：白盒设计由主 Agent 直接编排 `ascendc-whitebox-design`，不通过 `ascendc-ops-tester` 间接派发，避免嵌套子 Agent。
- 路径一致性：汇合执行报告为 `operators/{operator_name}/tests/reports/test-branches-merge-exec-report.md`；通过 tag 为 `operators/{operator_name}/test-branches-passed`。
