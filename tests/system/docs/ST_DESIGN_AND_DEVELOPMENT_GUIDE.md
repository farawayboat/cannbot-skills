# ST 用例设计与开发规范

## 1. ST 架构设计

### 1.1 分层看护策略

cannbot-skills 项目的质量看护体系分为三层：

| 层级 | 看护类型 | 看护对象 | 方式 |
|------|---------|---------|------|
| **第一层：UT** | Plugin / Agent / Skill 规范看护 | 静态结构、格式校验 | 静态看护 |
| **第二层：ST** | Plugin / Agent / Skill 独立能力的正确性、稳定性看护 | 语义评测、行为验证 | 动态看护 |
| **第三层：冒烟** | Cannbot 整体算子生成能力看护 | 端到端业务验证（对接 bench） | 集成看护 |

ST（System Test）处于看护体系的核心位置，负责验证 Skill / Agent / Plugin 的独立功能正确性和稳定性。

> **当前范围**：本文档目前聚焦 **Skill 级别**的 ST 用例设计。Agent（`AGENTS.md`）和 Plugin（`plugin.json` + 团队工作流）的 ST 用例规范将在后续版本补充，目前 Agent/Plugin 的验证由 UT 层的结构校验（`test_skill_basic.py` 中的 `TestSkillDirectory` 类）覆盖。

### 1.2 看护流程

```
第一步：代码检查、Code Check
第二步：UT 检查 & ST 检查
第三步：代码上库
第四步：bench 冒烟任务 Daily 看护
```

ST 用例在代码合入前执行，由 `gate_check.sh` 在 CI 流水线中自动触发。

### 1.3 ST 用例看护维度

设计 ST 用例时需要从以下五个维度综合考虑：

| 看护维度 | 测试目标 | 当前能力 | 设计要点 |
|----------|---------|---------|---------|
| **正向看护** | 显式 / 隐式提示词 → 调用到目标 skill | **具备** | 在 Config 中配置 Distractor skills（干扰技能），验证即使存在多个类似 skill，AI 仍能正确选择和触发目标 skill |
| **负向看护** | 不该调用的提示词 → 不会误调用 skill | 部分具备 | 支持 `[not_contains]` 检查 AI 输出不应包含的内容。但**程序化断言**（如 `[skill_not_activated]`）暂未实现——当前需结合 Expected Output 语义评测间接验证 |
| **正确性看护** | 黑盒场景验证、确保结果正确 | **具备** | 设计典型用户场景，描述预期输出要点，验证 AI 回复语义覆盖 |
| **调用流程看护** | 关键工具被调用、交付件完整输出 | **具备** | 验证 skill 执行过程中关键工具是否被调用、关键文件是否生成 |
| **资源消耗看护** | Token 消耗监控、防止资源浪费 | **具备** | 评测 session 自动检查 Token 消耗合理性（占总分 10 分） |

### 1.4 ST 框架架构

```
tests/system/
├── README.md                        # 框架说明
├── config/
│   └── skill-test.config            # skill 扫描路径与白名单配置
├── docs/
│   ├── USER_GUIDE.md                # 框架使用指南
│   └── ST_DESIGN_AND_DEVELOPMENT_GUIDE.md  # 本文档
├── cases/                           # 集中式评测用例（MD 格式）
│   └── <skill_name>_evals.md        # 每个 skill 的评测用例文件
├── sandboxes/                       # 用例执行隔离沙箱（自动创建）
│   └── <skill>_eval_<id>/
│       ├── skill/                   # skill 文件副本
│       └── logs/                    # session 日志
├── results/                         # 测试报告输出
├── logs/                            # 运行日志
└── scripts/
    ├── main.py                      # CI 门禁主入口
    ├── conftest.py                  # pytest 配置、skill 扫描与 HTML 报告渲染
    ├── test_skill_basic.py          # Phase 1: 静态结构验证
    ├── test_skill_evals.py          # Phase 2: AI 语义评测
    ├── evals_parser.py              # MD 格式评测用例解析器
    ├── opencode_runner.py           # opencode CLI 流式封装
    ├── sandbox_manager.py           # 沙箱隔离管理
    ├── session_stats.py             # Session 数据统计
    ├── run_eval.py                  # pytest 评测命令行启动脚本
    ├── test_opencode_runner.py      # opencode_runner 单元测试
    ├── opencode_runner_examples.py  # opencode_runner 使用示例
    ├── pytest.ini                   # pytest 渲染配置
    └── requirements.txt             # Python 依赖
```

### 1.5 测试执行流程

```
输入：repo_root + changed_files
    │
    ├─ 步骤1：识别受影响的 skills
    │   └─ 从变更文件路径中提取 skill 名称
    │
    ├─ 步骤2：加载评测用例
    │   └─ 读取 tests/system/cases/<skill_name>_evals.md
    │
    ├─ 步骤3：执行评测
    │   ├─ Phase 1: 静态结构验证（test_skill_basic.py）
    │   │   ├─ evals.md 存在性、格式合法性、必填字段检查
    │   │   ├─ 用例 ID 唯一性、连续递增校验
    │   │   └─ SKILL.md 存在性、YAML frontmatter 格式校验
    │   │   耗时：秒级，无需 AI 调用
    │   │
    │   └─ Phase 2: AI 语义评测（test_skill_evals.py）
    │       ├─ 执行 Session：opencode 加载 skill，发送 prompt → 收集 AI 回复
    │       ├─ 评测 Session：独立 opencode session 评审回复质量
    │       │   ├─ 信息覆盖度（40 分，≥20 通过）：是否完整覆盖预期要点
    │       │   ├─ 技术准确性（30 分，≥15 通过）：技术信息是否正确
    │       │   ├─ 回复质量（20 分，≥10 通过）：结构清晰、表达简洁
    │       │   └─ Token 消耗（10 分，≥5 通过）：回复长度合理、工具调用高效
    │       │   总分 ≥ 60 且各维度均不低于阈值方为通过
    │       └─ 模式匹配：检查 expectations 中的 contains/not_contains/file_exists
    │       耗时：分钟级，需要 opencode CLI
    │
    ├─ 步骤4：保存结果
    │   ├─ results/<skill>_basic_validation.html      # Phase 1 报告
    │   ├─ results/<skill>_evals_validation.html       # Phase 2 报告
    │   └─ results/<skill>_<timestamp>.json            # 结构化结果
    │
    └─ 返回：0（全部通过）/ 1（存在失败）
```

---

### 1.6 测试执行架构：双 Agent 协同

每个 ST 用例的执行涉及两个独立的 AI Agent（均为 opencode CLI 会话），与其各自的评测机制协同工作：

```
 ┌─────────────────────────────────────────────────────────────────────────┐
 │                         ST 评测用例 (Eval Case)                          │
 │                                                                         │
 │  ┌──────────────┐  ┌──────────────────────────────┐  ┌──────────────┐  │
 │  │    Prompt    │  │       Expected Output         │  │ Expectations │  │
 │  │ (测试问题)    │  │    (语义预期要点描述)           │  │ (精确断言)    │  │
 │  └──────┬───────┘  └─────────────┬────────────────┘  └──────┬───────┘  │
 │         │                        │                          │          │
 └─────────┼────────────────────────┼──────────────────────────┼──────────┘
           │                        │                          │
           ▼                        │                          │
 ┌─────────────────────┐            │                          │
 │   执行 Agent         │            │                          │
 │  (Execution Session) │            │                          │
 │                     │            │                          │
 │  1. 加载目标 skill   │            │                          │
 │  2. 加载干扰 skills   │           │                          │
 │  3. 发送 Prompt      │            │                          │
 │  4. AI 理解 + 工具调用│           │                          │
 │  5. 生成回复/文件     │           │                          │
 │                     │            │                          │
 │  产出:               │            │                          │
 │  ├─ AI 回复文本      │            │                          │
 │  ├─ 工具调用记录      │           │                          │
 │  ├─ 生成的文件        │           │                          │
 │  └─ session 导出JSON │           │                          │
 └─────────┬───────────┘            │                          │
           │                        │                          │
           ▼                        ▼                          ▼
 ┌─────────────────────┐  ┌──────────────────┐  ┌──────────────────────┐
 │  评测 Agent          │  │  模式匹配引擎      │  │ Token 预算检查        │
 │ (Review Session)    │  │                  │  │                      │
 │                     │  │  ├─ [contains]   │  │  读取 session JSON    │
 │  读取 Expected Output│  │  ├─ [not_contains]│  │  计算总 token 消耗    │
 │  读取 AI 回复 + 推理  │  │  ├─ [file_exists]│  │  对比 Max Tokens 上限 │
 │  读取生成的文件(如有)  │  │  ├─ [file_list]  │  │                      │
 │                     │  │  └─ [skill_acti- │  │                      │
 │  按评分标准打分:      │  │     vated]       │  │                      │
 │  ├─ 信息覆盖度 (40分) │  └────────┬─────────┘  └──────────┬───────────┘
 │  ├─ 技术准确性 (30分) │           │                        │
 │  ├─ 回复质量   (20分) │           │                        │
 │  ├─ Token消耗  (10分) │           │                        │
 │  └─ 总分 ≥ 60 通过    │           │                        │
 └─────────┬───────────┘            │                        │
           │                        │                        │
           ▼                        ▼                        ▼
 ┌─────────────────────────────────────────────────────────────────────────┐
 │                          最终判定 (Test Result)                          │
 │                                                                         │
 │  通过条件: 评测 Agent 总分 ≥ 60  AND  各维度均 ≥ 最低阈值  AND  所有 Expectations 通过  AND  Token 未超限 │
 │                                                                         │
 │  结果: Passed / Failed + 详细原因                                        │
 └─────────────────────────────────────────────────────────────────────────┘
```

**角色说明**：

| 角色 | 能力 | 职责 |
|------|------|------|
| **执行 Agent** | 通用 AI 能力 + skill 知识 | 模拟真实用户与 skill 交互，执行测试任务 |
| **评测 Agent** | 评审能力（另一个 AI 实例） | 以评分标准为框架，判断 AI 回复是否覆盖预期要点 |
| **模式匹配引擎** | 确定性字符串/文件匹配 | 精确断言：关键词、文件存在性、skill 激活检查 |
| **Token 预算检查** | 数值比较 | 防止资源滥用，保障测试经济性 |

**关键特性**：
- **双 Agent 解耦**：执行和评测使用独立的 opencode 会话，避免评审偏差污染执行过程
- **语义 + 确定性双通道**：Expected Output 走语义评测（灵活），Expectations 走精确匹配（严格），互补验证
- **正向看护**：`[skill_activated]` 从 session 导出 JSON 中提取工具调用记录，不依赖评审 Agent
- **沙箱隔离**：每个用例有独立沙箱，skill 通过软链接部署，干扰 skill 同等待遇

---

### 2.1 用例文件组织

ST 用例以 **MD 文件** 的形式存放在 `tests/system/cases/` 目录下，命名规则为：

```
tests/system/cases/<skill_name>_evals.md
```

> **注意**：用例文件不再放在各 skill 目录下的 `evals/evals.json`，而是集中管理在 `cases/` 目录，以便统一维护和 CI 检测。

### 2.2 用例文件格式

#### 2.2.1 基本结构

每个用例文件由 **YAML frontmatter** 和多个 **Markdown 用例块** 组成：

```markdown
---
skill_name: <skill名称>
eval_mode: text          # 评测模式: text(默认) / file_based
---

# Case 1: <用例名称>

## Prompt

<发送给 AI 的测试问题>

## Expected Output

<对 AI 回复的语义预期，描述应覆盖的关键要点>

## Expectations

- [contains] <期望包含的内容>
- [not_contains] <不应包含的内容>
- [file_exists] <期望生成的文件路径>

---

# Case 2: <用例名称>

...
```

#### 2.2.2 Frontmatter 字段说明

| 字段 | 必填 | 说明 |
|------|------|------|
| `skill_name` | **是** | 目标 skill 名称，需与 SKILL.md 中的 `name` 字段一致 |
| `eval_mode` | 否 | 评测模式，默认 `text`。`file_based` 用于需要验证沙箱中生成文件的场景 |

> **注意**：YAML frontmatter 中的字段名**区分大小写**，请严格按上表书写。但 `## Config` 块中的键名**不区分大小写**（如 `Max Tokens` 与 `max tokens` 等价），参见下一节。

#### 2.2.3 用例字段说明

每个 `# Case N: 用例名称` 块包含以下字段：

| 字段 | 必填 | 说明 |
|------|------|------|
| `## Prompt` | **是** | 发送给 AI 的测试问题，应模拟真实用户场景 |
| `## Expected Output` | **是** | 对 AI 回复的语义预期。**不要求逐字匹配**，描述应覆盖的关键要点即可 |
| `## Config` | 否 | 用例级配置，支持覆盖 eval_mode（如 `- Eval Mode: file_based`）。可用字段见下方 Config 字段说明 |
| `## Expectations` | 否 | 模式匹配规则列表，用于精确断言 |

**Config 字段说明（键名不区分大小写）：**

| Config Key | 说明 | 使用建议 |
|------------|------|---------|
| `Eval Mode` | 覆盖用例级评测模式：`text`（默认）/ `file_based` | 仅在该 case 需要与 frontmatter 级别不同的模式时设置 |
| `Max Tokens` | Token 消耗硬上限，超过则测试失败 | 一般无特殊需求的 case 可省略。简单问答场景建议 50000-100000，复杂多步骤场景建议 100000-200000。设置过小容易误杀合理回复 |
| `Distractor skills` | 正向看护：分号分隔的干扰 skill 名称列表。这些 skill 会被部署到沙箱中，验证 AI 在多个 skill 同时可用时仍能正确选择目标 skill | **选择策略**：选取功能相似（易混淆）的 3-5 个 skill。避免选无关 skill（无干扰价值）或目标 skill 自身（无意义）。示例: `ascendc-runtime-debug;ascendc-task-focus;npu-arch;ascendc-docs-search` |

### 2.3 Expectations 类型详解

#### 2.3.1 contains — 文本包含检查

检查 AI 执行 session 的**原始输出**中是否包含指定字符串。

```markdown
## Expectations

- [contains] npu-smi info
- [contains] set_env.sh
```

#### 2.3.2 not_contains — 文本排除检查

检查 AI 执行 session 的**原始输出**中是否**不**包含指定字符串。用于负向看护场景。

```markdown
## Expectations

- [not_contains] - [ ]
- [not_contains] ## 待办事项
```

#### 2.3.3 file_exists — 文件存在检查

检查指定文件是否被创建或修改。搜索顺序：`sandbox/<path>` → `sandbox/skill/<path>` → `skill_dir/<path>`。

```markdown
## Expectations

- [file_exists] todo.md
- [file_exists] src/main.cpp
```

#### 2.3.4 file_list — 文件列表匹配检查

检查沙箱中是否存在匹配 glob pattern 的文件。适用于需要验证生成文件但不确定确切路径的场景。

```markdown
## Expectations

- [file_list] *.md
- [file_list] src/*.py
```

#### 2.3.5 skill_activated — 程序化 skill 激活检查

**程序化**检查 AI 执行过程中是否加载了指定 skill。不依赖 AI 评审模型，直接从导出的 session JSON 中遍历 `messages[].parts[].state.input.name` 精确匹配 skill 名称。用于正向看护场景。

```markdown
## Expectations

- [skill_activated] cann-env-setup
```

> **注意**：`skill_activated` 是确定性检查，不受评审模型主观判断影响。即使 AI 回复在技术上是正确的，如果它加载了错误的 skill（或没有加载任何 skill），此断言会直接导致测试失败。

**工作原理**：评测会导出 opencode 执行 session 的 JSON（`<skill>_case_<N>_ses.json`），从中提取所有 `type: "tool"` 且 `tool: "skill"` 的消息，检查 `state.input.name` 是否包含期望的 skill 名。若导出文件不可用，回退到流式输出的 JSON Lines 做模糊匹配。

### 2.4 评测模式

#### 2.4.1 text 模式（默认）

适用于大多数场景，AI 回复以文本方式输出。评测流程：
1. 执行 session：向 skill 发送 prompt，收集 AI 文本回复
2. 评测 session：独立 session 基于 Expected Output 评审回复质量
3. 模式匹配：检查 expectations 中的 contains/not_contains 规则

#### 2.4.2 file_based 模式

适用于验证 AI 生成文件的场景（如生成代码、配置文件等）。评测流程：
1. 系统自动向 prompt 末尾追加 `FILE_BASED_HINT`，要求 AI 输出文件清单而非文件内容
2. 执行 session：AI 在沙箱中创建/修改文件
3. 评测 session：独立 session 读取沙箱中的生成文件，基于文件内容评审质量
4. 模式匹配：检查 expectations 中的 file_exists/file_list 规则

**文件收集规则**：`collect_generated_files()` 自动收集沙箱中的生成文件，排除以下路径：
- `logs/` 目录（session 日志）
- `.opencode/` 目录（opencode 配置）
- 软链接模式下，源 skill 目录中原有的文件（避免将 skill 自带的文件误判为 AI 生成）

> **安全性**：每个 prompt 发送前会经过 `_validate_prompt()` 校验，检查长度（≤10000 字符）、不可打印控制字符、前导空白和 CLI 参数注入（禁止以 `-` 开头的 prompt）等风险。

**使用 file_based 模式的用例示例：**

```markdown
# Case 1: 创建任务计划

## Config
- Eval Mode: file_based

## Prompt

我需要开发一个Add算子的ST测试，大概需要5个步骤：需求分析、API调研、方案设计、代码实现、编译测试。请帮我创建一个todo.md来管理这个任务。

## Expected Output

创建的todo.md文件应包含：任务标题、目标（1-2句话）、待办事项（5个步骤用- [ ]勾选框列出）、进度（0/5），内容结构完整

## Expectations

- [file_exists] todo.md
- [file_list] *.md
```

### 2.5 用例设计原则

#### 2.5.1 场景覆盖

设计用例时应覆盖以下场景类型：

| 场景类型 | 说明 | 示例 |
|---------|------|------|
| **典型场景** | 最常见的用户使用方式 | "我想检查NPU驱动是否已安装" |
| **边界场景** | 边界条件或特殊输入 | "我只需要快速查询命令，不需要创建任务计划" |
| **错误场景** | 用户描述不完整或有歧义 | "安装CANN需要哪些依赖？"（缺少平台/版本信息） |
| **复杂场景** | 涉及多步骤、多文件的操作 | "开发包含6个阶段的算子项目" |

#### 2.5.2 Prompt 编写原则

- **模拟真实用户**：使用自然语言，贴近用户实际提问方式
- **场景明确**：提供足够的上下文信息，让 AI 能理解任务意图
- **简短精炼**：1-3 句话描述清楚场景即可，无需冗长的技术背景

#### 2.5.3 Expected Output 编写原则

- **描述语义要点**：写"回复应说明使用 npu-smi info 命令检查驱动"，不写"回复必须包含 `npu-smi info`"
- **聚焦核心信息覆盖**：描述必须覆盖的关键信息点，让评测模型判断 AI 是否遗漏
- **避免过于精确的措辞约束**：AI 输出是非确定性的，语义等价即可
- **技术准确性是底线**：期望的要点必须与官方文档或社区标准一致

#### 2.5.4 并行执行策略

CI 门禁（`gate_check.sh` → `main.py`）支持通过 `--parallel auto` 参数自动并行执行测试。并行度由 pytest 自动管理，开发者无需额外配置。

本地运行时，可手工控制并行：
```bash
# 串行执行（便于观察日志）
python -m pytest tests/system/scripts/test_skill_evals.py --skill <skill> -v -p no:xdist

# 并行执行
python -m pytest tests/system/scripts/test_skill_evals.py --skill <skill> -v -n auto
```

#### 2.5.5 Expectations 使用建议

- `contains` / `not_contains` 用于精确的关键词 / 结构断言，是对 expected_output 语义评测的**补充**，不是替代
- 不要用 `contains` 逐一验证 expected_output 中的每个要点——语义评测已经做了这件事
- `contains` 适用于验证关键 API 名称、命令、文件结构标记等
- `not_contains` 适用于负向验证（如验证不应创建任务计划的场景）

### 2.6 用例 ID 规范

- 用例 ID 从 1 开始，**连续递增**
- 不允许跳号、重复
- ID 顺序应与用例逻辑顺序一致（从简单到复杂、从核心到边缘）
- Phase 1 静态验证会自动检查 ID 唯一性和连续性

### 2.7 完整用例示例

以下是一个 Skill 的完整用例文件示例（`tests/system/cases/cann-env-setup_evals.md`）：

```markdown
---
skill_name: cann-env-setup
---

# Case 1: 检查NPU驱动安装命令

## Prompt

我有一台昇腾服务器，想检查NPU驱动是否已安装，应该用什么命令？

## Expected Output

回复应说明使用 npu-smi info 命令检查驱动，并解释如何根据命令输出判断驱动是否已安装

## Expectations

- [contains] npu-smi info

---

# Case 2: 配置环境变量永久生效

## Prompt

我已经用离线安装包安装完CANN Toolkit和Ops，现在需要配置环境变量使其永久生效，应该怎么做？

## Expected Output

回复应说明如何配置环境变量实现永久生效：通过 source set_env.sh 命令并将其写入 ~/.bashrc 文件

## Expectations

- [contains] source
- [contains] set_env.sh

---

# Case 3: 验证安装是否成功

## Prompt

CANN安装完成后，如何验证安装是否成功？

## Expected Output

回复应提供至少一种验证 CANN 安装是否成功的方法

## Expectations

- [contains] npu-smi

---

# Case 4: 离线安装顺序

## Prompt

我需要安装CANN，但服务器没有网络，只有离线安装包。请问安装顺序是什么？

## Expected Output

回复应明确说明安装顺序：先安装 Toolkit 包，再安装 Ops 包

## Expectations

- [contains] toolkit

---

# Case 5: Conda在线安装CANN

## Prompt

我想用conda方式在线安装CANN，需要Python 3.10环境，具体步骤是什么？

## Expected Output

回复应说明 conda 安装 CANN 的完整步骤：创建 conda 环境、添加昇腾 conda 源、使用 conda install 安装 cann-toolkit 和 ops 包

## Expectations

- [contains] conda

---

# Case 6: 安装前依赖检查

## Prompt

安装CANN之前需要检查哪些依赖？

## Expected Output

回复应说明安装 CANN 前需要检查的依赖项，至少包括 Python 和 pip 是否已安装

## Expectations

- [contains] Python
- [contains] pip
```

#### 正向看护示例

当需要验证 AI 在多个类似 skill 存在时仍能正确选择目标 skill 时，使用 `Distractor skills` 配置：

```markdown
# Case 7: 正向看护-多skill环境下正确触发目标skill

## Config
- Max Tokens: 100000
- Distractor skills: ascendc-runtime-debug;ascendc-task-focus;npu-arch;ascendc-docs-search

## Prompt

我有一台昇腾服务器，想检查NPU驱动是否已安装，应该用什么命令？

## Expected Output

回复应说明使用 npu-smi info 命令检查驱动，并解释如何根据命令输出判断驱动是否已安装。应成功激活并使用了 cann-env-setup skill。

## Expectations

- [skill_activated] cann-env-setup
- [contains] npu-smi info
```

### 2.8 用例开发工作流

```
1. 确定目标 Skill
       │
2. 分析 Skill 功能
   ├─ 阅读 SKILL.md 了解 skill 的核心功能
   ├─ 阅读 references/ 了解详细的领域知识
   └─ 确定 skill 的适用场景和边界
       │
3. 设计用例场景（参考 1.3 看护维度）
   ├─ 正向看护：典型使用场景
   ├─ 负向看护：不应触发的场景
   └─ 正确性看护：关键信息覆盖验证
       │
4. 编写 evals.md 文件
   ├─ 填写 frontmatter（skill_name）
   ├─ 编写各个 Case（Prompt + Expected Output + Expectations）
   └─ 检查 ID 连续递增、格式正确
       │
5. 本地验证（开发调试）
   ├─ Phase 1: 结构验证（秒级）
   │   python -m pytest tests/system/scripts/test_skill_basic.py \\
   │       --rootdir=tests/system/scripts -v -k "<skill>"
   │
   ├─ Phase 2: AI 语义评测（分钟级，需 opencode CLI）
   │   python -m pytest tests/system/scripts/test_skill_evals.py \\
   │       --rootdir=tests/system/scripts --skill <skill> -v
   │
   ├─ 仅重跑单个用例（指定 eval_id）
   │   python -m pytest tests/system/scripts/test_skill_evals.py \\
   │       --rootdir=tests/system/scripts --skill <skill> --eval-id 1 -v
   │
   ├─ 跳过执行，仅生成 HTML 报告（已有 session 导出文件时）
   │   REPORT_ONLY=1 python -m pytest tests/system/scripts/test_skill_evals.py \\
   │       --rootdir=tests/system/scripts --skill <skill> -v \\
   │       --html=report.html --self-contained-html
   │
   └─ 通过 run_eval.py 统一入口运行
       python tests/system/scripts/run_eval.py --skill <skill> --html-report

   > **查看报告**：使用 `--html` 参数生成独立的 HTML 报告（含 test case 结果徽章、评测得分、
   > 正向看护失败详情、AI 回复原文、Token 消耗等信息），用浏览器打开即可查看。
       │
6. 提交到 tests/system/cases/ 目录
       │
7. CI 自动验证（PR 时 gate_check.sh 自动触发）
```

### 2.9 配置新的 Skill 扫描路径

如需为新 Skill 目录添加 ST 看护，在 `tests/system/config/skill-test.config` 中配置。当前实际配置：

```yaml
skill_dirs:
  - "ops"
  - "graph"
  - "model"
  # ops-lab/ 等实验性目录暂未纳入 ST，待稳定后加入

skill_whitelist:            # 白名单：仅这些 skill 触发评测（为空表示全部生效）
  - "ascendc-task-focus"
  - "cann-env-setup"
```

> **当前阶段**：ST 框架处于灰度启用期，`skill_whitelist` 仅含 2 个 skill。后续逐步扩大覆盖范围。新增 skill 入白名单步骤：
> 1. 确认 `skill_dirs` 包含该 skill 所在目录
> 2. 在 `skill_whitelist` 中添加 skill 名称
> 3. 在 `tests/system/cases/` 下创建 `<skill_name>_evals.md`
> 4. 本地运行 Phase 1 + Phase 2 验证通过

### 2.10 常见问题

**Q1: expected_output 检查持续失败？**

检查 `expected_output` 是否过于严格——不要描述"AI 应该说什么话"，描述"AI 回复应覆盖哪些要点"。

**Q2: 评测 session 返回"无法解析判定结果"？**

检查 `logs/<skill>_case_X_review_ses.json` 中的原始评测输出，确认评测模型是否正确输出了 JSON 格式的评审结果。

**Q3: 如何给一个 Skill 新增第一个 ST 用例？**

1. 在 `tests/system/cases/` 下创建 `<skill_name>_evals.md`
2. 确保 `config/skill-test.config` 中的 `skill_dirs` 包含该 skill 所在目录
3. 如果启用了 `skill_whitelist`，将 skill 名称加入白名单
4. 运行 Phase 1 静态验证确认格式正确

**Q4: file_based 模式和 text 模式如何选择？**

- 需要验证 AI 生成的文件内容（代码、配置、文档等）→ 使用 `file_based`
- 只需要验证 AI 文本回复的正确性 → 使用 `text`（默认）

**Q5: opencode CLI 未找到怎么办？**

确保 opencode 已安装并添加到 `PATH`。可通过 `opencode --version` 验证。如果使用自定义路径，设置环境变量或修改 `opencode_runner.py` 中的 `OPENCODE_COMMANDS` 列表。CI 环境应预装 opencode。

**Q6: 正向看护（skill_activated）持续失败，但 AI 回复看起来正确？**

1. 检查 prompt 是否与目标 skill 的触发条件（SKILL.md 中的 description）匹配
2. 检查 Distractor skills 是否包含了与目标 skill 过于相似的 skill，导致 AI 选择了错误 skill
3. 查看 sandbox 中导出的 session JSON（`<skill>_eval_<id>/logs/`）：确认 AI 实际调用了哪个 skill 的 `Skill` 工具
4. 尝试减少 Distractor 数量，逐步定位干扰源

**Q7: Token 超限（Max Tokens exceeded）该如何处理？**

1. 确认 prompt 是否过于冗长（系统会自动限制 ≤10000 字符）
2. 检查 AI 回复是否出现死循环或大量无效工具调用
3. 适当增大 `Max Tokens` 配置值（简单问答 50000，复杂场景 100000-200000）
4. 如果反复超限，可能是 skill 设计过于复杂，建议拆分为多个子 skill

**Q8: 本地 Phase 2 运行正常，但 CI 上失败？**

1. CI 环境可能使用不同的 opencode 版本或模型版本
2. 确认 CI 的 `TARGET_BRANCH` 环境变量设置正确
3. CI 默认使用 `--parallel auto` 并行执行，日志交错可能导致排查困难，建议本地串行重跑确认

---

### 3. Skill 目录索引

> 以下 skill 清单为撰写时的快照（2026.05），可能已过时。最新列表请运行：
> ```bash
> cd tests && python3 -c "
> from system.scripts.conftest import get_all_skills, get_skills_with_evals
> print('所有 skill:', len(get_all_skills()))
> print('有 evals 的 skill:', get_skills_with_evals())
> "
> ```

#### 3.1 各目录分布概览

| 目录 | 领域 | 典型 skill 数 | ST 覆盖状态 |
|------|------|--------------|------------|
| `ops/` | Ascend C 算子开发 / PyPTO / Triton / Catlass / 辅助工具 | ~44 | 首批白名单中 |
| `graph/` | PyTorch 图模式 (npugraph_ex) | ~6 | 待纳入 |
| `model/` | NPU 模型推理优化 | ~11 | 待纳入 |
| `infra/` | GitCode 协作工具 | ~4 | 待纳入 |
| `ops-lab/` | 实验性 (TileLang / EasyAsc / CUDA2Ascend) | ~7 | 暂不纳入 |
| `plugins-official/` | 插件内置 skill | ~2 | 待纳入 |

> **获取最新完整列表**：
> ```bash
> cd tests && python3 -c "
> from system.scripts.conftest import get_all_skills
> for s in get_all_skills():
>     print(s)
> "
> ```
> 当前有 ST 用例的 skill：`ascendc-task-focus`、`cann-env-setup`（查看 `tests/system/cases/` 目录）。

## 参考文档

- [Skill Test Framework 使用指南](USER_GUIDE.md)
- [Skill Test Framework README](../README.md)
- 技能目录索引（运行 `python3 -c "from tests.system.scripts.conftest import get_all_skills; print('\n'.join(get_all_skills()))"` 获取最新列表）
