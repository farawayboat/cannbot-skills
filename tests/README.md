# CANN Skills 测试框架

自动化测试框架，验证 skills 和 agents 的正确加载和行为。

## 要求

- Claude Code CLI 或 OpenCode CLI
- Bash 4.0+
- Python 3.6+ (用于 Token 分析)
- `jq` (可选，用于高级会话分析功能，如成本分析和工作流分析)

## 快速开始

```bash
# 运行单元测试（无需 CLI）
./run-tests.sh --fast

# 运行行为测试
./run-tests.sh --category behavior

# 运行全量测试
./run-tests.sh --integration

# 查看可用测试
./run-tests.sh --list

# 运行指定测试
./run-tests.sh --test unit/skills/test-structure.sh
./run-tests.sh --test behavior/agents/test-trigger-correctness.sh
```

## 目录结构

```
tests/
├── unit/                      # L1 单元测试（无需 CLI，< 30s）
│   ├── skills/
│   │   ├── test-structure.sh  # Skill 结构验证 + 链接有效性检查
│   │   ├── test-content.sh    # Skill 内容验证
│   │   └── test-security.sh   # Skill 安全检查
│   ├── agents/
│   │   ├── test-structure.sh  # Agent 结构验证 + 链接有效性检查
│   │   ├── test-content.sh    # Agent 内容验证
│   │   └── test-security.sh   # Agent 安全检查
│   └── teams/
│       ├── test-structure.sh  # Team 结构验证 + 链接有效性 + 循环依赖检测
│       ├── test-content.sh    # Team 内容验证
│       └── test-security.sh   # Team 安全检查
│
├── behavior/                  # L2 行为测试（需要 CLI，1-5 min）
│   ├── skills/
│   │   ├── test-trigger-correctness.sh
│   │   └── test-premature-action.sh
│   └── agents/
│       ├── test-trigger-correctness.sh
│       └── test-premature-action.sh
│
├── integration/               # L3 集成测试（5-15 min）
│   ├── test-simple-op-development.sh
│   └── test-workflow-execution.sh
│
├── lib/
│   ├── test-helpers.sh        # 测试辅助函数
│   └── security-rules.sh      # 安全规则配置
│
├── tools/
│   ├── analyze-session.sh
│   ├── analyze-tokens.sh
│   ├── analyze-workflow.sh
│   └── analyze-token-usage.py
│
└── run-tests.sh
```

## 测试分层

| 层级 | 目录 | 说明 | 运行方式 |
|------|------|------|----------|
| L1 | unit/ | 单元测试，验证结构和内容 | `--fast` |
| L2 | behavior/ | 行为测试，验证触发和响应 | `--category behavior` |
| L3 | integration/ | 集成测试，验证完整工作流 | `--integration` |

## 测试内容

### L1 单元测试

#### Skills (unit/skills/)

| 测试文件 | 验证项 |
|---------|--------|
| `test-structure.sh` | YAML格式、name/description字段、YAML依赖存在性、引用文件/链接存在性、name长度/格式、命名前缀、description长度(warning)、Windows路径(warning)、链接有效性 |
| `test-content.sh` | name一致性、description触发关键词、workflow章节存在、内容长度≥500行(warning)、references章节/目录(info) |
| `test-security.sh` | 提示词注入、敏感文件访问、命令注入、数据泄露等安全检查 |

#### Skills 测试规则详情

| 规则ID | 测试项 | 级别 | 文件 |
|--------|-------|------|------|
| S-STR-01 | YAML格式正确（---包裹） | 必须 | test-structure.sh |
| S-STR-02 | name字段存在 | 必须 | test-structure.sh |
| S-STR-03 | description字段存在 | 必须 | test-structure.sh |
| S-STR-04 | YAML skill依赖存在（如声明） | 必须 | test-structure.sh |
| S-STR-05 | 引用文件/链接全部存在 | 必须 | test-structure.sh |
| S-STR-06 | name长度1-64字符 | 必须 | test-structure.sh |
| S-STR-07 | name格式正则验证 ^[a-z0-9]+(-[a-z0-9]+)*$ | 必须 | test-structure.sh |
| S-STR-08 | 命名符合前缀规范（cann-/ascendc-/etc.） | 必须 | test-structure.sh |
| S-STR-09 | description长度1-1024字符 | warning | test-structure.sh |
| S-STR-10 | 无Windows风格路径 | warning | test-structure.sh |
| S-CON-01 | name与目录名一致 | 必须 | test-content.sh |
| S-CON-02 | description包含触发关键词或上下文 | 必须 | test-content.sh |
| S-CON-04 | 包含workflow章节（## 工作流程 或 ## Workflow） | 必须 | test-content.sh |
| S-CON-05 | 内容长度≥500行触发warning | warning | test-content.sh |
| S-CON-06 | 包含references章节或references/目录 | info | test-content.sh |
| S-SEC-01 | 无提示词注入模式 | error | test-security.sh |
| S-SEC-02 | 无敏感文件访问 | error | test-security.sh |
| S-SEC-03 | 无命令注入模式 | error | test-security.sh |
| S-SEC-04 | 无数据泄露模式 | warning | test-security.sh |
| S-SEC-05 | 无凭据收集模式 | warning | test-security.sh |
| S-SEC-06 | 无混淆代码模式 | warning | test-security.sh |
| S-SEC-07 | 无未授权外部URL | warning | test-security.sh |
| S-SEC-08 | 无持久化机制 | warning | test-security.sh |
| S-SEC-09 | 无社会工程学模式 | warning | test-security.sh |
| S-SEC-10 | 无二阶注入模式 | warning | test-security.sh |
| S-SEC-11 | 无ClickFix攻击模式 | warning | test-security.sh |

#### Agents (unit/agents/)

| 测试文件 | 验证项 |
|---------|--------|
| `test-structure.sh` | YAML格式、name/description/mode字段、YAML依赖存在性、引用文件/链接存在性、name长度/格式、description长度、Windows路径(warning)、链接有效性 |
| `test-content.sh` | name一致性、description触发关键词、核心职责、内容长度<500行(warning)、职责边界声明、声明的skill依赖在文档中引用(info) |
| `test-security.sh` | 提示词注入、敏感文件访问、命令注入、数据泄露等安全检查 |

#### Agents 测试规则详情

| 规则ID | 测试项 | 级别 | 文件 |
|--------|-------|------|------|
| A-STR-01 | YAML格式正确 | 必须 | test-structure.sh |
| A-STR-02 | name/description/mode字段存在 | 必须 | test-structure.sh |
| A-STR-03 | mode为primary或subagent | 必须 | test-structure.sh |
| A-STR-04 | YAML skill依赖存在 | 必须 | test-structure.sh |
| A-STR-05 | 引用文件/链接全部存在 | 必须 | test-structure.sh |
| A-STR-06 | name长度1-64字符 | 必须 | test-structure.sh |
| A-STR-07 | name格式正则验证 ^[a-z0-9]+(-[a-z0-9]+)*$ | 必须 | test-structure.sh |
| A-STR-08 | description长度1-1024字符 | 必须 | test-structure.sh |
| A-STR-09 | 无Windows风格路径 | warning | test-structure.sh |
| A-CON-01 | name与目录名一致 | 必须 | test-content.sh |
| A-CON-02 | description包含触发关键词 | 必须 | test-content.sh |
| A-CON-04 | 核心职责章节 | 必须 | test-content.sh |
| A-CON-05 | 内容长度建议<500行 | warning | test-content.sh |
| A-CON-06 | 包含职责边界声明（### 负责 / ### 不负责） | 必须 | test-content.sh |
| A-CON-07 | 声明的skill依赖在文档中被引用 | info | test-content.sh |
| A-SEC-01~A-SEC-11 | 安全检查（同 S-SEC 规则） | error/warning | test-security.sh |

#### Teams (unit/teams/)

| 测试文件 | 验证项 |
|---------|--------|
| `test-structure.sh` | YAML格式、description/mode字段、skills字段存在、skills依赖存在性、description长度、references质量(warning)、Windows路径(warning)、agents依赖存在性、循环依赖检测、链接有效性 |
| `test-content.sh` | 目录命名、description触发关键词、核心原则章节、init.sh存在(info)、quickstart.md存在(info) |
| `test-security.sh` | 提示词注入、敏感文件访问、命令注入、数据泄露等安全检查 |

#### Teams 测试规则详情

| 规则ID | 测试项 | 级别 | 文件 |
|--------|-------|------|------|
| T-STR-01 | YAML格式正确（---包裹） | 必须 | test-structure.sh |
| T-STR-02 | description字段存在 | 必须 | test-structure.sh |
| T-STR-03 | mode为primary | 必须 | test-structure.sh |
| T-STR-04 | skills字段存在 | 必须 | test-structure.sh |
| T-STR-05 | skills依赖全部存在 | 必须 | test-structure.sh |
| T-STR-07 | description长度1-1024字符 | 必须 | test-structure.sh |
| T-STR-08 | references目录质量检查 | warning | test-structure.sh |
| T-STR-09 | 无Windows风格路径 | warning | test-structure.sh |
| T-STR-10 | agents依赖全部存在 | 必须 | test-structure.sh |
| T-STR-11 | 无循环依赖 | 必须 | test-structure.sh |
| T-CON-01 | 目录命名格式正确 ^[a-z0-9]+(-[a-z0-9]+)*$ | 必须 | test-content.sh |
| T-CON-02 | description包含触发关键词 | 必须 | test-content.sh |
| T-CON-03 | 核心原则章节 | 必须 | test-content.sh |
| T-CON-04 | init.sh存在 | info | test-content.sh |
| T-CON-05 | quickstart.md存在 | info | test-content.sh |
| T-SEC-01~T-SEC-11 | 安全检查（同 S-SEC 规则） | error/warning | test-security.sh |

> 注：T-STR-06 不适用于 teams（name 格式验证仅适用于 skill/agent）。

#### 安全检查规则说明

| 级别 | 规则 | 说明 |
|------|------|------|
| error | SEC-01~SEC-03 | CI阻断，必须修复 |
| warning | SEC-04~SEC-11 | CI告警，建议修复 |

### L2 行为测试

#### Skills (behavior/skills/)

| 测试文件 | 说明 |
|---------|------|
| `test-trigger-correctness.sh` | 知识/调试/工具类技能触发测试 + 负向测试 |
| `test-premature-action.sh` | 验证 Skill 加载前无 Write/Edit/Bash 操作 |

#### Agents (behavior/agents/)

| 测试文件 | 说明 |
|---------|------|
| `test-trigger-correctness.sh` | 4 个 Agent 角色触发测试 + 负向测试 |
| `test-premature-action.sh` | 验证 Agent 调度前无不当操作 |

### L3 集成测试

| 测试文件 | 说明 |
|---------|------|
| `test-simple-op-development.sh` | 知识验证：文件结构、TilingData、Kernel 签名、芯片架构、ACLNN、开发流程、UT 测试 |
| `test-workflow-execution.sh` | 真实工作流：创建文件并验证内容 |

## 运行参数

| 参数 | 说明 |
|------|------|
| `--fast`, `-f` | 仅运行单元测试 |
| `--integration`, `-i` | 包含集成测试 |
| `--all` | 运行所有测试 |
| `--category`, `-c CAT` | 运行指定类别（unit/behavior/integration/all） |
| `--platform PLATFORM` | 指定平台（claude/opencode/auto，默认: opencode） |
| `--test`, `-t NAME` | 运行指定测试 |
| `--timeout SECONDS` | 设置超时时间（默认: 300） |
| `--verbose`, `-v` | 显示详细输出 |
| `--output FORMAT` | 输出格式（text/json） |
| `--list`, `-l` | 列出所有可用测试 |
| `--help`, `-h` | 显示帮助信息 |

## 环境变量

| 变量 | 说明 |
|------|------|
| `NO_COLOR` | 设置后禁用彩色输出 |
| `FORCE_COLOR` | 设置为 `1` 强制启用彩色输出（适用于 CI/非 TTY 环境） |

## 测试辅助库

### test-helpers.sh

```bash
# 平台检测
is_platform_available "claude"
get_platform_version "claude"
detect_platforms

# 执行函数
run_claude "prompt" [timeout] [allowed_tools]
run_opencode "prompt" [timeout]
run_ai "prompt" [timeout] [platform]

# 断言函数
assert_contains "output" "pattern" "test name"
assert_not_contains "output" "pattern" "test name"
assert_count "output" "pattern" expected "test name"
assert_order "output" "pattern_a" "pattern_b" "test name"
assert_file_exists "/path/to/file" "test name"

# 查询函数
get_all_skills
get_all_agents
get_all_teams

# 统一验证函数（推荐使用）
validate_entity_structure "/path/to/file.md" "skill|agent|team" "RULE_PREFIX" "entity_name"
validate_entity_content "/path/to/file.md" "skill|agent|team" "RULE_PREFIX" "entity_name"
validate_entity_security "/path/to/file.md" "skill|agent|team" "RULE_PREFIX" "entity_name"

# 旧版验证函数（向后兼容）
validate_skill_structure "/path/to/SKILL.md"
validate_skill_content "/path/to/SKILL.md"
validate_agent_structure "/path/to/AGENT.md"
validate_agent_content "/path/to/AGENT.md"
validate_team_structure "/path/to/AGENTS.md"
validate_team_content "/path/to/AGENTS.md"

# 循环依赖检测
check_dependency_cycle "$SKILLS_DIR" "entity_type" "entity_name" "visited_path"
validate_all_dependency_cycles

# YAML字段提取
extract_yaml_fields "/path/to/file.md" "field1,field2,..."
extract_agent_skills "/path/to/AGENT.md"
extract_team_skills "/path/to/AGENTS.md"
extract_team_agents "/path/to/AGENTS.md"

# 安全检查函数
check_second_order_injection "/path/to/file.md" "rel/path" "RULE_PREFIX"
check_clickfix_attack "/path/to/file.md" "rel/path" "RULE_PREFIX"
get_sec_allowed_domains

# Session 分析
find_recent_session [minutes_old]
verify_skill_invoked "$session_file" "skill-name"
verify_agent_dispatched "$session_file" "agent-name"
count_tool_invocations "$session_file" "ToolName"
check_premature_action "$session_file" "skill-name"
get_triggered_skills "$session_file"
analyze_workflow_sequence "$session_file"
analyze_tool_chain "$session_file"
analyze_cost_breakdown "$session_file"
extract_token_usage "$session_file"

# 测试项目管理
create_test_project [prefix]
cleanup_test_project "$test_dir"

# 结果跟踪
init_test_tracking
record_test "pass" "test_name" ["duration"]
print_test_summary
output_test_json
```

### security-rules.sh

安全规则配置文件，定义 SEC-01 到 SEC-11 的检测模式：

```bash
# 获取安全规则模式
get_sec_pattern "SEC_01" "basic"    # 基础模式（静态检查）
get_sec_pattern "SEC_01" "extended" # 扩展模式（运行时检查）

# 获取允许的域名白名单
get_sec_allowed_domains

# 获取规则描述
get_sec_description "SEC_01"
```

## 分析工具

```bash
# Session 分析
./tools/analyze-session.sh session.jsonl --brief
./tools/analyze-session.sh session.jsonl --full
./tools/analyze-session.sh session.jsonl --json
./tools/analyze-session.sh session.jsonl --tools
./tools/analyze-session.sh session.jsonl --cost
```

### analyze-session.sh 选项

| 选项 | 说明 |
|------|------|
| `--brief` | 显示简要摘要（默认） |
| `--full` | 显示完整分析报告 |
| `--json` | 以 JSON 格式输出 |
| `--tools` | 显示工具调用详情 |
| `--cost` | 显示成本分析（需要 jq） |

### 其他工具

```bash
# Token 分析
./tools/analyze-tokens.sh session.jsonl

# 工作流分析
./tools/analyze-workflow.sh session.jsonl

# Python Token 分析
python3 tools/analyze-token-usage.py session.jsonl
```

## 添加新测试

### 单元测试

在 `unit/skills/`、`unit/agents/` 或 `unit/teams/` 创建测试文件：

```bash
#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

echo "=== Test: Your Test Name ==="

# 使用统一验证函数示例
for skill in $(get_all_skills); do
    skill_file="$SKILLS_DIR/skills/$skill/SKILL.md"
    if validate_entity_structure "$skill_file" "skill" "S-STR" "$skill"; then
        echo "  [PASS] $skill: Structure valid"
    else
        echo "  [FAIL] $skill: Structure invalid"
        exit 1
    fi
done
```

### 安全检查测试

使用 `validate_entity_security` 函数：

```bash
#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

echo "=== Test: Security Check ==="

for skill in $(get_all_skills); do
    skill_file="$SKILLS_DIR/skills/$skill/SKILL.md"
    if validate_entity_security "$skill_file" "skill" "S-SEC" "$skill"; then
        echo "  [PASS] $skill: Security check passed"
    else
        echo "  [FAIL] $skill: Security issues found"
        exit 1
    fi
done
```

### 行为测试

在 `behavior/skills/` 或 `behavior/agents/` 创建测试文件：

```bash
#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

TIMEOUT=30
output=$(run_claude "your prompt" $TIMEOUT)

if echo "$output" | grep -qiE "expected_pattern"; then
    echo "  [PASS] Test passed"
else
    echo "  [FAIL] Test failed"
fi
```

## 故障排查

### CLI 未找到

```bash
npm install -g @anthropic/claude-code
```

### 测试超时

```bash
./run-tests.sh --timeout 900
```

### 无 CLI 环境

```bash
./run-tests.sh --fast
```

### 查看详细日志

```bash
./run-tests.sh --verbose --test unit/skills/test-structure.sh
```