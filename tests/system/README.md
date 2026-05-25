# Skill 测试框架

基于变更文件识别受影响的 skills，执行对应的评测用例，输出测试结果报告。用于 CI/CD 门禁检查，确保 skills 代码变更质量。

## 核心工作流程

```
输入：repo_root + changed_files
    │
    ├─ 步骤1：识别受影响的skills
    │   └─ 从变更文件路径中提取 skill 目录
    │
    ├─ 步骤2：加载评测用例
    │   └─ 读取 cases/&lt;skill&gt;_evals.md（MD 格式，由 evals_parser 解析）
    │
    ├─ 步骤3：执行评测
    │   ├─ Phase 1: 静态结构验证（test_skill_basic.py）
    │   ├─ Phase 2: AI 语义评测（test_skill_evals.py）
    │   └─ Phase 3: 触发评测（test_skill_trigger.py，可选）
    │
    ├─ 步骤4：保存结果
    │   └─ 输出到 tests/system/results/
    │
    └─ 返回：通过/失败状态
```

## 输入参数

| 参数 | 必填 | 说明 | 默认值 |
|------|------|------|--------|
| `repo_root` | **必填** | 仓库根目录的绝对路径 | - |
| `changed_files` | **必填** | 变更文件列表（空格分隔，支持相对或绝对路径） | - |
| `--parallel` / `-p` | 否 | 并行 worker 数，`auto`=CPU 核数 - 1，或指定数字如 `4` | `1` (顺序执行) |

## 输出结果

| 文件 | 说明 |
|------|------|
| `results/<skill_name>_<timestamp>.json` | 每个受影响skill的测试结果报告 |
| `results/basic_validation.html` | Phase 1 静态结构验证报告 |
| `results/skill_evals.html` | Phase 2 语义评测报告 |

### 结果文件结构

```json
{
  "skill_name": "ascendc-aclnn-execute",
  "timestamp": "20260509_143000",
  "repo_root": "/path/to/repo",
  "changed_files": ["ops/ascendc-aclnn-execute/SKILL.md"],
  "total_evals": 10,
  "passed_evals": 8,
  "failed_evals": 2,
  "results": [
    {
      "eval_id": 1,
      "passed": true,
      "prompt": "...",
      "expected_output": "...",
      "actual_output": "...",
      "error": "",
      "expectations": ["..."],
      "expectations_met": ["..."],
      "expectations_failed": []
    }
  ]
}
```

## 测试阶段

### Phase 1：静态结构验证（test_skill_basic.py）

无需 AI 调用，快速验证 skill 的结构完整性：

- `cases/<skill>_evals.md` 存在性、frontmatter (skill_name) 校验
- 每个 case 的 `# Case <id>: <name>` 标题、`## Prompt` / `## Expected Output` / `## Expectations` 段完整性
- SKILL.md 存在性、YAML frontmatter 格式校验

### Phase 2：AI 语义评测（test_skill_evals.py）

使用 opencode CLI 执行评测用例，验证 skill 的实际表现：

- **执行 Session**：向 skill 发送 prompt，收集 AI 回复
- **评测 Session**：独立评测模型评审回复质量（信息覆盖度 40 分、技术准确性 30 分、回复质量 20 分、Token 消耗 10 分，总分 >= 60 通过）
- **断言验证**：检查 expectations 中的 `contains` / `not_contains` / `file_exists` 模式

### Phase 3：触发评测（test_skill_trigger.py，可选）

验证 skill 的 description 是否能让 OpenCode 在用户提问时正确触发，以及在无关提问时不会被误触发。**为反映真实使用场景，每条 query 在独立沙箱中运行**，沙箱内显式注入目标 skill + 若干"干扰 skill"，验证目标命中率的同时检测是否误触发其他干扰 skill。

- 当 `cases/<skill>_triggers.md` 存在时自动启用
- 每条 query 重复运行 N 次（默认 3 次），统计目标触发率 `rate` 与干扰泄漏率 `leak_rate`
- 干扰 skill 选择策略：优先取与目标同 `skill_dirs` 子目录下的其他 skill；可在 trigger json 中显式指定 `distractor_skills` 列表覆盖默认
- 通过条件：
  - `should_trigger=true`：`rate ≥ trigger_threshold` **AND** `leak_rate ≤ leak_tolerance`
  - `should_trigger=false`：`rate ≤ (1 - trigger_threshold)` **AND** `leak_rate ≤ leak_tolerance`
- **触发结果不阻断 CI 通过状态**，仅打印并写入 `results/<skill>_trigger_validation.html`

## 触发用例文件 `<skill>_triggers.md`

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

## 评测用例格式 `<skill>_evals.md`

评测用例采用 YAML frontmatter + Markdown 结构（解析器 `evals_parser.py`）：

````markdown
---
skill_name: ascendc-env-check
---

# Case 1: 用例简短名称

## Prompt

用户提示词（支持多行、代码块）

## Expected Output

预期输出描述

## Expectations

- [contains] 必须包含的文本
- [not_contains] 不能包含的文本

---

# Case 2: 另一个用例

## Prompt

...
````

### expectations 类型

| 类型 | 说明 | 示例 |
|------|------|------|
| `contains` | AI 回复必须包含指定文本 | `- [contains] npu-smi` |
| `not_contains` | AI 回复不能包含指定文本 | `- [not_contains] 编译错误` |
| `file_exists` | 指定文件必须被创建或修改（file_based 模式） | `- [file_exists] path/to/file` |

frontmatter 可选字段：
- `eval_mode`：`text`（默认）/ `file_based`，整文件统一；每个 case 内 `## Config` 段可单独覆盖

## 使用方式

### 命令行调用

```bash
python tests/system/scripts/main.py \
    --repo-root /path/to/repo \
    --changed-files ops/ascendc-st-design/SKILL.md tests/system/cases/ascendc-st-design_evals.md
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

### 配置

编辑 `tests/system/config/skill-test.config` 调整扫描路径与白名单：

```yaml
skill_dirs:
  - "ops"
  - "graph"
  - "model/skills"
skill_whitelist:
  - "ascendc-task-focus"
  - "cann-env-setup"
```

`skill_whitelist` 为空时扫描全部 skill；非空则只对白名单内的 skill 执行评测。

## 依赖安装

```bash
pip install -r tests/system/scripts/requirements.txt
```

## 目录结构

```
tests/system/
├── README.md                    # 本文档
├── cases/                       # 集中式评测/触发用例目录
│   ├── <skill>_evals.md         # MD 格式评测用例
│   └── <skill>_triggers.md      # MD 格式触发评测用例
├── config/
│   └── skill-test.config        # 扫描路径 + 白名单配置
├── docs/
│   └── USER_GUIDE.md            # 详细使用指南
├── sandboxes/                   # Phase 2/3 隔离沙箱（每次运行清理）
├── results/                     # 测试结果输出目录
├── logs/                        # 运行日志
└── scripts/
    ├── main.py                  # CI 门禁主入口（GateChecker）
    ├── conftest.py              # pytest 共享配置与工具函数
    ├── opencode_runner.py       # opencode CLI 封装
    ├── sandbox_manager.py       # 沙箱隔离管理（create_skill_link / create_skills_tree）
    ├── evals_parser.py          # MD 评测用例解析器
    ├── triggers_parser.py       # MD 触发用例解析器
    ├── _skill_eval_shared.py    # 共享工具（parse_skill_md 等）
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

1. **变更识别**：只有配置的 `skill_dirs` 目录下的变更才会触发评测；`skill_whitelist` 非空时进一步过滤
2. **评测用例必需**：skill 必须有 `cases/<skill>_evals.md` 才会执行 Phase 2 评测
3. **触发评测沙箱**：Phase 3 每条 query 在 `sandboxes/<skill>_trigger_<hash>/` 中运行，沙箱内显式注入目标 + 干扰 skill；干扰池受 `skill_whitelist` 影响，必要时在 trigger MD 的 frontmatter 中通过 `distractor_skills` 显式指定
4. **超时设置**：批量评测超时 1200 秒，单个评测用例超时 300 秒
5. **退出码**：所有评测通过返回 0，任一失败返回 1
