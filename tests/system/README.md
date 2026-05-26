# Skill 测试框架

基于变更文件识别受影响的 skills，执行对应的评测用例，输出 HTML 测试报告。用于 CI/CD 门禁检查，确保 skills 代码变更质量。

## 核心工作流程

```
输入：repo_root + changed_files
    │
    ├─ 步骤1：识别受影响的 skills
    │   └─ 从变更文件路径中提取 skill 目录名
    │
    ├─ 步骤2：加载评测用例
    │   └─ 读取 tests/system/cases/<skill>_evals.md
    │
    ├─ 步骤3：执行评测
    │   ├─ Phase 1: 静态结构验证（test_skill_basic.py）
    │   ├─ Phase 2: AI 语义评测（test_skill_evals.py）
    │   │   ├─ 创建独立沙箱
    │   │   ├─ 通过 opencode CLI 执行 skill，收集回复
    │   │   ├─ 使用独立 AI 模型评审回复质量
    │   │   └─ 生成 HTML 报告（含评分和交互详情）
    │   └─ Phase 3: 触发评测（test_skill_trigger.py，可选）
    │
    ├─ 步骤4：保存结果（HTML 报告 + JSON 日志归档）
    │
    └─ 返回：通过/失败状态
```

## 输入参数

| 参数 | 必填 | 说明 | 默认值 |
|------|------|------|--------|
| `repo_root` | **必填** | 仓库根目录的绝对路径 | - |
| `changed_files` | **必填** | 变更文件列表（空格分隔，支持相对或绝对路径） | - |
| `--parallel` / `-p` | 否 | 并行 worker 数，`auto`=CPU 核数 - 1，或指定数字如 `4` | `1` (顺序执行) |
| `--report-only` | 否 | 仅从已有沙箱 JSON 文件重新生成 HTML 报告，不执行测试 | `false` |
| `--eval-id` | 否 | 仅运行指定 ID 的评测用例（传入 pytest） | 全部 |

## 输出结果

| 文件 | 说明 |
|------|------|
| `results/<skill>_evals_validation.html` | 每个受影响 skill 的 Phase 2 语义评测 HTML 报告（含评分和交互详情） |
| `logs/test_results_<timestamp>.zip` | logs/ 与 results/ 目录的归档压缩包，供流水线下载 |

### HTML 报告结构

报告包含每个评测用例的一行记录，展示：

- **Result** — 通过/失败徽章
- **Skill** — skill 名称
- **描述** — 用例中文描述（如"AI 语义评测"）
- **评测得分** — 百分制分数，颜色标识：>=80 绿色，>=60 黄色，<60 红色，未解析显示 `—`
- **TestId** — 参数化测试节点 ID，格式 `<skill>::eval_<N>`
- **Duration** — 执行耗时

点击行可展开查看交互详情，包含：

- 输入 Prompt
- 预期要点
- AI 思考过程的工具调用
- AI 最终回复
- 评审结果（含各维度得分说明）

## 测试阶段

### Phase 1：静态结构验证（test_skill_basic.py）

无需 AI 调用，快速验证 skill 的结构完整性：

- `_evals.md` 文件存在性、格式合法性、必填字段检查
- 每个 eval case 的 id、prompt、expected_output 格式校验
- SKILL.md 存在性、YAML frontmatter 格式校验

### Phase 2：AI 语义评测（test_skill_evals.py）

使用 opencode CLI 执行评测用例，验证 skill 的实际表现：

- **执行 Session**：向 skill 发送 prompt，收集 AI 回复
- **评测 Session**：独立评测模型评审回复质量
- **断言验证**：检查 expectations 中的 `contains` / `not_contains` 模式

### 评分标准

评审模型按四个维度评分（总分 100，>= 60 通过）：

| 维度 | 分值 | 说明 |
|------|------|------|
| 信息覆盖度 | 0-40 | 是否完整覆盖预期回复中的关键要点 |
| 技术准确性 | 0-30 | 技术信息是否正确，无错误或误导 |
| 回复质量 | 0-20 | 结构清晰、逻辑连贯、简洁直接 |
| Token 消耗 | 0-10 | 回复长度合理，思考过程工具调用高效 |

### Phase 3：触发评测（test_skill_trigger.py，可选）

验证 skill 的 description 是否能让 OpenCode 在用户提问时正确触发，以及在无关提问时不会被误触发。**为反映真实使用场景，每条 query 在独立沙箱中运行**，沙箱内显式注入目标 skill + 若干"干扰 skill"，验证目标命中率的同时检测是否误触发其他干扰 skill。

- 当 `cases/<skill>_triggers.md` 存在时自动启用
- 每条 query 重复运行 N 次（默认 3 次），统计目标触发率 `rate` 与干扰泄漏率 `leak_rate`
- 干扰 skill 选择策略：优先取与目标同 `skill_dirs` 子目录下的其他 skill；可在 triggers MD 的 frontmatter 中通过 `distractor_skills` 列表显式指定，覆盖默认
- 通过条件：
  - `should_trigger=true`：`rate ≥ trigger_threshold` **AND** `leak_rate ≤ leak_tolerance`
  - `should_trigger=false`：`rate ≤ (1 - trigger_threshold)` **AND** `leak_rate ≤ leak_tolerance`
- **触发结果不阻断 CI 通过状态**，仅打印并写入 `results/<skill>_trigger_validation.html`

## 触发用例格式（triggers.md）

触发用例文件存放在 `tests/system/cases/<skill>_triggers.md`，使用 YAML frontmatter + Markdown 结构（解析器 `triggers_parser.py`）：

```markdown
---
skill_name: cann-env-setup
trigger_threshold: 0.5
runs_per_query: 3
distractor_count: 5
leak_tolerance: 0.0
distractor_skills:
  - ascendc-task-focus
  - cann-env-setup
---

# Query 1: NPU 驱动检查

## Query

我想检查 NPU 驱动是否安装

## Should Trigger

true

---

# Query 2: 无关编程任务

## Query

帮我写一段 Python 排序算法

## Should Trigger

false
```

| 字段 | 必填 | 说明 | 默认值 |
|------|------|------|--------|
| `skill_name` | 是 | 目标 skill 名（frontmatter） | - |
| `trigger_threshold` | 是 | 通过阈值（0~1） | - |
| `runs_per_query` | 是 | 单条 query 重复次数 | - |
| `distractor_count` | 否 | 自动选取的干扰 skill 数量 | 5 |
| `distractor_skills` | 否 | 显式指定干扰 skill 名列表（覆盖 distractor_count 策略） | 自动 |
| `leak_tolerance` | 否 | 允许的干扰 skill 误触发率 | 0.0 |
| `# Query N: <name>` | 是 | 每条触发用例的标题，`## Query` + `## Should Trigger` 段 | - |

## 自动生成测试用例（generate_cases.py）

通过 LLM 根据 skill 的 description 自动生成 `*_evals.md` 与 `*_triggers.md`，无需手工编写。

```bash
# 同时生成 evals 和 triggers 两份用例
python tests/system/scripts/generate_cases.py --skill cann-env-setup

# 仅生成触发用例 / 仅生成评测用例
python tests/system/scripts/generate_cases.py --skill cann-env-setup --trigger-only
python tests/system/scripts/generate_cases.py --skill cann-env-setup --evals-only

# 已有用例时强制覆盖
python tests/system/scripts/generate_cases.py --skill cann-env-setup --overwrite
```

默认行为：若目标用例文件已存在则**跳过**，避免覆盖人工调优后的用例。
触发用例自动生成数量：20 条（正向 14 + 负向 6），由 `TRIGGER_PROMPT_TEMPLATE` 约束。

## 评测用例格式（evals.md）

评测用例文件存放在 `tests/system/cases/<skill>_evals.md`，使用 Markdown + YAML frontmatter 格式：

```yaml
---
skill_name: skill-name
eval_mode: text        # text（默认）或 file_based
---
```

每个用例以 `# Case <N>: <标题>` 开头，包含三个章节：

### Prompt

发送给 skill 的用户问题。

### Expected Output

预期回答的要点描述，供评审模型评分时参考。

### Expectations

可选的断言列表，格式 `- [contains] 期望内容`，用于模式匹配验证。

```markdown
# Case 1: 检查NPU驱动安装命令

## Prompt

我有一台昇腾服务器，想检查NPU驱动是否已安装，应该用什么命令？

## Expected Output

回复应说明使用 npu-smi info 命令检查驱动

## Expectations

- [contains] npu-smi info
```

## 沙箱隔离机制

每个评测用例在独立的沙箱目录中执行，确保互不干扰：

```
tests/system/sandboxes/
├── <skill>_eval_1/
│   ├── skill/          # skill 目录的独立副本
│   └── logs/           # session 导出 JSON
│       ├── <skill>_case_1_ses.json          # 执行 session 数据
│       └── <skill>_case_1_review_ses.json   # 评审 session 数据
├── <skill>_eval_2/
│   └── ...
└── ...
```

`logs/` 目录下的 JSON 文件可在测试后用于分析或重新生成报告。

## 使用方式

### 完整执行评测

```bash
python tests/system/scripts/main.py \
    --repo-root /path/to/repo \
    --changed-files ops/ascendc-st-design/SKILL.md
```

### 仅重新生成报告（不执行测试）

当已有沙箱 JSON 文件时，跳过测试执行，仅重新生成 HTML 报告（用于验证报告展示效果或修复报告生成逻辑后）：

```bash
python tests/system/scripts/main.py \
    --report-only \
    --repo-root . \
    --changed-files ops/cann-env-setup/SKILL.md
```

### 通过 gate_check.sh 调用（CI 门禁）

```bash
# 方式1：手动指定变更文件
export CHANGED_FILES="ops/ascendc-st-design/SKILL.md"
export REPO_ROOT="/path/to/repo"
./tests/gate_check.sh

# 方式2：Git 自动检测（对比 origin/master HEAD 变更）
./tests/gate_check.sh

# 方式3：指定目标分支对比
export CI_MERGE_REQUEST_TARGET_BRANCH_NAME="main"
./tests/gate_check.sh
```

### 并行执行

Phase 2 的 eval 用例相互独立，可通过 `--parallel` 并行执行：

```bash
python tests/system/scripts/main.py \
    --repo-root /path/to/repo \
    --changed-files ops/foo/SKILL.md \
    --parallel auto
```

## 配置

编辑 `tests/system/config/skill-test.config` 调整扫描路径：

```yaml
skill_dirs:
  - "ops"
  - "graph"
  - "model/skills"
exclude_skills:
  - "skill-test-framework"
```

## 依赖安装

```bash
pip install -r tests/system/scripts/requirements.txt
```

## 目录结构

```
tests/system/
├── README.md                    # 本文档
├── config/
│   └── skill-test.config        # 扫描路径与白名单配置
├── docs/
│   └── USER_GUIDE.md            # 详细使用指南
├── cases/                       # 集中式评测用例定义
│   ├── <skill>_evals.md
│   └── <skill>_triggers.md      # 触发评测用例（MD 格式）
├── results/                     # HTML 报告输出目录
├── logs/                        # 运行日志与归档压缩包
├── sandboxes/                   # 沙箱隔离目录（用例级别）
└── scripts/
    ├── main.py                  # CI 门禁主入口
    ├── conftest.py              # pytest 共享配置、钩子、工具函数
    ├── evals_parser.py          # evals.md Markdown 解析器
    ├── triggers_parser.py       # triggers.md Markdown 解析器
    ├── opencode_runner.py       # opencode CLI 封装（流式输出、Session 导出）
    ├── sandbox_manager.py       # 沙箱创建与管理（注入目标 + 干扰 skill）
    ├── test_skill_basic.py      # Phase 1: 静态结构验证
    ├── test_skill_evals.py      # Phase 2: AI 语义评测
    ├── test_skill_trigger.py    # Phase 3: 触发评测（含干扰 skill 注入）
    ├── generate_cases.py        # LLM 自动生成评测/触发用例
    ├── run_eval.py              # 命令行评测启动脚本
    ├── session_stats.py         # Session 数据统计工具
    ├── pytest.ini               # pytest 渲染配置
    └── requirements.txt         # Python 依赖
```

## 注意事项

1. **变更识别**：只有配置的 `skill_dirs` 目录下的变更才会触发评测。支持白名单过滤（`skill_whitelist`）。
2. **评测用例必需**：skill 必须在 `tests/system/cases/` 下有 `<skill>_evals.md` 文件才会执行 Phase 2 评测。
3. **`--report-only` 前提**：沙箱目录中须有可用的 JSON 文件（来自之前的完整测试运行）。若数据不完整（如 `ses.json` 截断），会话详情区块可能缺失，但评分不受影响。
4. **超时设置**：批量评测超时 1200 秒，单个评测用例超时 300 秒。
5. **退出码**：所有评测通过返回 0，任一失败返回 1。
