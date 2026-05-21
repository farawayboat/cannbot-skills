# CANN Skills 测试框架

自动化测试框架，验证 skills 和 agents 的正确加载和行为。支持 Claude Code / OpenCode 双平台，自动检测变更仅测试受影响的 skill。

## 要求

- Claude Code CLI 或 OpenCode CLI（行为测试和功能评测需要）
- Bash 4.0+
- Python 3.6+
- `jq` (可选，用于高级会话分析功能)

## 快速开始

```bash
# 运行默认测试（unit fast + 变更 skill 的 eval）
./run-tests.sh

# 仅运行单元测试
./run-tests.sh --fast

# 运行指定 skill 的评测
./run-tests.sh --skill ../ops/ascendc-npu-arch

# 运行全量评测（所有 skill）
./run-tests.sh --skill ../ops/ascendc-npu-arch  # 单个
./run-tests.sh --category eval                   # 仅变更的 skill

# 运行全量测试（包含集成测试）
./run-tests.sh --integration

# 查看可用测试
./run-tests.sh --list

# 运行指定测试
./run-tests.sh --test unit/skills/test-structure.sh
```

## 目录结构

```
tests/
├── unit/                      # L1 单元测试（无需 CLI，< 30s）
│   ├── skills/
│   │   ├── test-structure.sh  # Skill 结构验证
│   │   └── test-content.sh    # Skill 内容验证
│   ├── agents/
│   │   ├── test-structure.sh  # Agent 结构验证
│   │   └── test-content.sh    # Agent 内容验证
│   ├── teams/
│   │   ├── test-structure.sh  # Team 结构验证
│   │   ├── test-content.sh    # Team 内容验证
│   │   └── test-version.sh    # Team 版本看护
│   └── install/
│       └── test-init-install.sh
│
├── behavior/                  # L2 行为测试 + 评测
│   ├── skills/
│   │   ├── test-skill-eval.py         # 主评测脚本（触发 + 功能）
│   │   ├── test-skill-trigger-eval.py # 独立触发评测脚本
│   │   ├── _skill_eval_shared.py      # 共享工具（parse_skill_md 等）
│   │   ├── eval_one_opencode.sh       # 单 skill 评测入口（OpenCode）
│   │   ├── test-skill-eval-runner.sh  # Shell 入口（由 run-tests.sh 调用）
│   │   └── test-cases/               # 持久化测试用例（可提交）
│   │       ├── ascendc-npu-arch/
│   │       │   ├── trigger-test/eval-set.json
│   │       │   └── functional/evals.json
│   │       └── ...
│   ├── agents/
│   │   ├── test-trigger-correctness.sh
│   │   └── test-premature-action.sh
│   └── install/
│       └── test-init-behavior.sh
│
├── integration/               # L3 集成测试
│
├── lib/
│   ├── test-helpers.sh
│   ├── skill_validator.py
│   └── rules.yaml
│
├── tools/
│   └── analyze-session.sh
│
└── run-tests.sh               # 统一测试入口
```

### 中间文件

评测运行时产生的中间结果（workspace）保存在 `/tmp/skill-eval-workspace/` 下，不会污染源码目录：

```
/tmp/skill-eval-workspace/
└── <skill-name>/
    ├── trigger-results.json       # 触发测试结果
    └── iteration-1/               # 功能测试 workspace
        ├── benchmark.json         # 聚合统计
        ├── benchmark.md           # Markdown 报告
        └── eval-{1..N}/
            ├── with_skill/run-1/  # 有 skill 时的输出
            │   ├── grading.json
            │   ├── transcript.md
            │   └── ...
            └── without_skill/run-1/  # 无 skill 时的输出
                ├── grading.json
                ├── transcript.md
                └── ...
```

## 测试分层

| 层级 | 目录 | 说明 | 运行方式 |
|------|------|------|----------|
| L1 | unit/ | 单元测试，验证结构和内容 | `--fast` |
| L2 | behavior/ | Skill 评测（触发 + 功能），双平台 | 默认包含 |
| L3 | integration/ | 集成测试，验证完整工作流 | `--integration` |

### 默认运行模式

`./run-tests.sh` 默认执行 **Standard 模式**：

1. **Unit Fast** — 所有 skill/agent/team 的结构和内容检查
2. **Eval（增量）** — 仅对 git 变更的 skill 运行触发测试和功能评测

| 模式 | 命令 | 范围 |
|------|------|------|
| Standard (默认) | `./run-tests.sh` | Unit Fast + 变更 skill 的 Eval |
| Fast | `./run-tests.sh --fast` | Unit Fast 仅 |
| Integration | `./run-tests.sh --integration` | 全部 |
| 单 Skill | `./run-tests.sh --skill PATH` | 指定 skill 的 Eval |

## Skill 评测

### 评测流程

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│ 1.生成触发用例 │ →  │ 2.触发测试   │ →  │ 3.生成功能用例 │ →  │ 4.并行执行   │ →  │ 5.LLM 评分  │ →  │ 6.聚合分析   │
│              │    │              │    │              │    │              │    │              │    │              │
│ LLM 生成     │    │ 正/负向触发   │    │ LLM 生成     │    │ with_skill   │    │ 断言验证     │    │ benchmark    │
│ should_trigger│    │ 检测         │    │ 评测任务     │    │ vs           │    │ 事实性核查   │    │ + 分析师洞察 │
│ 正/反例查询   │    │              │    │ + 预期输出   │    │ without_skill │    │              │    │              │
└─────────────┘    └─────────────┘    └─────────────┘    └─────────────┘    └─────────────┘    └─────────────┘
```

### 触发测试 (Trigger Test)

验证 skill 的 description 是否能让 AI CLI 在用户提问时正确触发。

**测试内容：**
- **正向查询**（should_trigger: true）：相关提问应触发 skill
- **负向查询**（should_trigger: false）：无关提问不应触发 skill
- 每个查询运行多次，计算触发率，与阈值比较

**双平台触发检测：**

| 特性 | Claude Code | OpenCode |
|------|-------------|----------|
| Skill 注册 | 创建 `.claude/commands/` 文件 | 插件自动发现 `config.skills.paths` |
| 触发检测 | `Skill` / `Read` 工具调用 | `read` 读取 SKILL.md / `skill` 工具 |
| CLI 命令 | `claude -p --output-format stream-json` | `opencode run --format json` |
| 事件格式 | `stream_event` → content_block_start/delta | `tool_use` → part.tool + part.state.input |

### 功能测试 (Functional Test)

对照实验设计：每个评测任务同时运行两个配置，对比 skill 对输出质量的提升。

| 配置 | 说明 | 隔离措施 |
|------|------|---------|
| **with_skill** | 安装 skill 后执行任务 | — |
| **without_skill** | 不安装 skill 执行同样任务 | `--pure` 禁用插件 + prompt 禁止读取 |

**隔离性检测：** without_skill 测试中会检测 LLM 是否通过 `Read`/`Glob` 工具读取了 skill 文件（skill_leaked），确保对照实验有效性。

**评分维度：**
- 断言通过率（expectations passed/total）
- 事实性验证（claims verified）
- Delta 指标（with_skill vs without_skill 的提升幅度）

### 测试用例管理

**共享模块：** `parse_skill_md` 等工具函数提取在 `_skill_eval_shared.py` 中，评测脚本通过 `from _skill_eval_shared import parse_skill_md` 引用，避免重复代码。

**路径：** `tests/behavior/skills/test-cases/<skill-name>/`

```
test-cases/
├── ascendc-npu-arch/
│   ├── trigger-test/eval-set.json    # 触发测试用例
│   └── functional/evals.json          # 功能测试用例
├── ascendc-crash-debug/
│   └── ...
└── ...
```

**用例生成策略：**
- 优先使用已有用例（test-cases/ 下存在则复用）
- 无用例时由 LLM 自动生成
- LLM 失败时使用默认用例

**用例可提交：** test-cases/ 下的测试用例是可复用的测试资产，应随代码提交共享。

### 为单个 Skill 设置测试用例

在 `test-cases/<skill-name>/` 下放置 JSON 文件即可，评测脚本会自动发现并复用。

**触发测试用例格式** (`trigger-test/eval-set.json`)：

```json
[
  {"query": "AscendC 中 blockLen 的单位是什么？", "should_trigger": true},
  {"query": "帮我写一个 Python 排序算法", "should_trigger": false}
]
```

**功能测试用例格式** (`functional/evals.json`)：

```json
{
  "evals": [
    {
      "id": 1,
      "name": "blockLen单位与计算",
      "prompt": "AscendC 中 DataCopy 的 blockLen 参数单位是什么？13 个 float 应填多少？",
      "expected_output": "blockLen 单位是字节，13×4=52 字节",
      "assertions": [
        {"text": "明确回答 blockLen 单位是字节"},
        {"text": "给出 52 字节的正确计算值"}
      ]
    }
  ]
}
```

## 增量测试

默认情况下，eval 测试仅运行 git 变更涉及的 skill，无需手动指定。

### 优先级

`--skill` > 自动增量检测 > 全量

| 场景 | 行为 |
|------|------|
| `./run-tests.sh` | Unit Fast + 仅变更 skill 的 Eval |
| `./run-tests.sh --skill PATH` | Unit Fast + 指定 skill 的 Eval |
| `./run-tests.sh --incremental` | 仅变更组件的 Unit + Eval |
| `./run-tests.sh --integration` | 全量测试 |

### 变更检测

通过 `git diff` 对比 `master` 分支，识别受影响的 skill：

```
=== Incremental Test Analysis ===

Base branch: master

  [SKILL] ascendc-runtime-debug <- ops/ascendc-runtime-debug/SKILL.md
  [SKILL] ascendc-api-best-practices <- ops/ascendc-api-best-practices/references/api.md

Eval: Incremental (2 changed skill(s))
```

**自动回退全量的场景：** 测试框架变更、全局配置变更、git 不可用。

## 运行参数

| 参数 | 说明 |
|------|------|
| `--fast`, `-f` | 仅运行单元测试 |
| `--integration`, `-i` | 包含集成测试 |
| `--all` | 运行所有测试 |
| `--category`, `-c CAT` | 运行指定类别（unit/eval/behavior/integration/all） |
| `--platform PLATFORM` | 指定平台（claude/opencode，默认: opencode） |
| `--skill PATH` | 指定 skill 路径运行评测 |
| `--test`, `-t NAME` | 运行指定测试 |
| `--timeout SECONDS` | 设置超时时间（默认: 600） |
| `--verbose`, `-v` | 显示详细输出 |
| `--output FORMAT` | 输出格式（text/json） |
| `--list`, `-l` | 列出所有可用测试 |

### 增量测试参数

| 参数 | 说明 |
|------|------|
| `--incremental` | 启用增量模式（unit 也只测变更组件） |
| `--incremental-ci` | 同 `--incremental` |
| `--base-branch BRANCH` | 指定对比分支（默认: master） |
| `--force-full` | 强制全量测试 |

### 评测参数（test-skill-eval-runner.sh）

| 参数 | 说明 |
|------|------|
| `--platform NAME` | 平台：claude 或 opencode（默认: PLATFORM 环境变量或 opencode） |
| `--ci-output PATH` | 保存 CI 兼容的 JSON 输出 |
| `--no-llm` | 不使用 LLM 生成测试用例 |
| `--skip-trigger` | 跳过触发测试 |
| `--skip-functional` | 跳过功能测试 |

## 环境变量

| 变量 | 说明 |
|------|------|
| `PLATFORM` | 评测平台（claude/opencode） |
| `SKILL_PATH` | 评测的 skill 路径 |
| `BASE_BRANCH` | 增量测试对比分支（默认: master） |
| `NO_COLOR` | 禁用彩色输出 |
| `FORCE_COLOR` | 强制彩色输出 |

## L1 单元测试

### Skills 测试规则

| 规则ID | 测试项 | 级别 | 文件 |
|--------|-------|------|------|
| S-STR-01 | YAML frontmatter 格式正确 | error | test-structure.sh |
| S-STR-02 | name 字段存在 / 长度 / 格式 | error | test-structure.sh |
| S-STR-03 | description 字段存在 / 长度 | error | test-structure.sh |
| S-STR-04 | references/ 目录非空（如存在） | error | test-structure.sh |
| S-STR-08 | 文档内链有效性 | error | test-structure.sh |
| S-STR-09 | 文件名必须为 SKILL.md | error | test-structure.sh |
| S-STR-10 | 目录名 kebab-case | error | test-structure.sh |
| S-STR-11 | 不允许 README.md 在 skill 目录 | error | test-structure.sh |
| S-STR-12 | frontmatter 不含 XML 标签 | error | test-structure.sh |
| S-STR-14 | name 不使用保留前缀 | error | test-structure.sh |
| S-STR-16 | metadata 必须是 string→string 映射 | error | test-structure.sh |
| S-CON-01 | name 与目录名一致 | error | test-content.sh |
| S-CON-02 | description 包含触发关键词 | error | test-content.sh |
| S-CON-03 | description 包含触发条件 | error | test-content.sh |
| S-CON-04 | 含可执行指令 | warn | test-content.sh |
| S-CON-05 | 含错误处理章节 | warn | test-content.sh |
| S-CON-06 | 含示例章节 | warn | test-content.sh |
| S-CON-07 | 长文件链接到 references/ | warn | test-content.sh |
| S-CON-08 | description 遵循三段式结构 | warn | test-content.sh |
| S-CON-09 | description 不含反模式词汇 | warn | test-content.sh |
| S-STR-13 | 正文字数不超过上限 | warn | test-content.sh |

### Agents 测试规则

| 规则ID | 测试项 | 级别 | 文件 |
|--------|-------|------|------|
| A-STR-01~09 | 结构验证 | error | test-structure.sh |
| A-CON-01~09 | 内容验证 | error/warn | test-content.sh |

### Teams 测试规则

| 规则ID | 测试项 | 级别 | 文件 |
|--------|-------|------|------|
| T-STR-01~08 | 结构验证 | error | test-structure.sh |
| T-CON-01~03 | 内容验证 | warn | test-content.sh |
| 版本看护 | SemVer 格式 + 依赖链 + git diff | error | test-version.sh |

## CI/CD 集成

> **注意：** 评测（eval/score）测试结果不影响 CI 通过标准，仅在 summary 中单独展示。CI 通过与否仅取决于单元测试和行为触发测试。

```bash
# 默认模式：unit + 变更 skill 的 eval
./run-tests.sh --output json

# 指定平台和 skill
./run-tests.sh --skill ../ops/ascendc-npu-arch --platform opencode --output json

# 完整增量模式
./run-tests.sh --incremental --platform opencode --output json
```

### GitHub Actions 示例

```yaml
name: Test Skills

on:
  pull_request:
    branches: [master]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - name: Run Tests
        run: |
          cd cannbot-skills/tests
          ./run-tests.sh --output json > results.json

      - name: Upload Results
        uses: actions/upload-artifact@v4
        with:
          name: test-results
          path: skills/tests/results.json
```

## 故障排查

### CLI 未找到

```bash
# Claude Code
npm install -g @anthropic/claude-code

# OpenCode
# 按照项目文档安装
```

### 测试超时

```bash
./run-tests.sh --timeout 900
```

子代理（subagent）默认超时为 600 秒，可在 `test-skill-eval.py` 的 `--timeout` 参数中调整。

### 无 CLI 环境

```bash
./run-tests.sh --fast
```

### 跳过触发或功能测试

```bash
SKILL_PATH=../ops/ascendc-npu-arch ./behavior/skills/test-skill-eval-runner.sh --skip-trigger
SKILL_PATH=../ops/ascendc-npu-arch ./behavior/skills/test-skill-eval-runner.sh --skip-functional
```
