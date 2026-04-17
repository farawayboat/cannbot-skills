---
name: export-session
description: "导出会话记录并生成算子分析报告。触发：当用户需要保存调试会话记录、分析算子性能瓶颈、生成调试报告、或提到 export-session、会话导出时使用。用法: /export-session -p <oc|cc> [算子名|session-id] [选项]"
allowed-tools: Bash, Read
---

导出会话记录并按算子粒度生成独立分析报告。

## 平台简写

| 简写 | 平台 | 数据源 |
|------|------|--------|
| **oc** | OpenCode | `~/.local/share/opencode/opencode.db` (SQLite) |
| **cc** | Claude Code | `~/.claude/projects/*.jsonl` (JSONL) |

## 内容过滤机制

报告生成时会自动过滤非算子开发相关的内容：

1. **Agent/Skill 相关性检测**: 
   - 只统计调用 `ascendc-ops-*` 等算子开发相关 Agent/Skill 的消息
   - 排除本工具自身的 skill 讨论（export-session, session-export 等）

2. **Tool 操作路径检测**: 
   - Read/Write/Edit/Glob/Grep 操作目标包含算子代码路径（ops/{算子名}/）
   - Bash 命令包含算子相关操作（compile, build, test, npu-smi 等）

3. **内容关键词检测**: 
   - 消息需包含算子名路径（ops/{算子名}/）或 Ascend C 特有术语
   - 排除 skill/工具开发讨论（包含 skill、脚本、分析报告、统计逻辑等关键词）

4. **传播相关性**: 
   - 相关 user 消息后的 assistant 消息也标记为相关
   - 触发算子开发 Agent/Skill 的 user 消息标记为相关

5. **排除无关内容**: 
   - 排除 skill 开发、脚本调试、export-session 工具相关的讨论
   - 排除通用关键词（如 kernel、NPU、性能、测试）的误匹配

## 功能对比

| 功能 | oc | cc | 说明 |
|------|----|----|------|
| 生成报告 | ✅ | ✅ | 默认行为 |
| --list | ✅ | ✅ | 列出可用 session |
| --dir | ✅ | ✅ | 自定义输出目录 |
| --no-report | ❌ | ✅ | 仅导出会话记录 |
| --compact | ❌ | ✅ | 精简导出 |
| --no-thinking | ❌ | ✅ | 排除 thinking |
| --no-agents | ❌ | ✅ | 排除 subagent |

> **oc 平台导出会话记录**: 使用 OpenCode 的 `/export` 功能（内置命令）

## 输出文件 (默认目录: `./session-exports/`)

| 文件 | 说明 |
|------|------|
| `<算子名>-report.md` | oc/cc 通用分析报告 |
| `<session-id>.md` | cc 会话记录 (JSONL 导出) |

## 报告结构

1. **各阶段 Token 消耗**: 交互次数、Input/Output/CacheRead/Total Token、耗时、耗时分析
2. **各阶段工作总结**: 四大阶段的主要工作内容和关键操作概览
3. **阶段 Token 占比**: 四大阶段（设计/开发/验收/上库）占比
4. **各阶段交互内容明细**: 每次用户输入的 prompt
5. **人工介入分析**: 时间、阶段、介入内容、根因分类、修复耗时、优化建议
6. **根因分布**: 模型能力、流程设计、环境、技能、参考资料等分类统计
7. **技能评估**: 调用次数、人工介入次数、一次通过率、平均耗时、消耗 Token、优化建议
8. **总结**: 开发效率、关键发现、改进建议

## 用法

| 命令 | 说明 |
|------|------|
| `/export-session -p oc` | oc: 生成当前会话报告 |
| `/export-session -p cc` | cc: 导出当前会话 + 生成报告 |
| `/export-session -p oc <算子名>` | 按算子名搜索关联 session, 生成报告 |
| `/export-session -p cc <算子名>` | 同上 + 导出会话记录 |
| `/export-session -p oc <算子名1>,<算子名2>` | 多算子批量生成报告 |
| `/export-session -p oc <session-id>` | 指定 session 生成报告 |
| `/export-session -p oc --list` | 列出所有可用 session |
| `/export-session -p cc --list` | 同上 |
| `/export-session -p cc --no-report` | 仅导出会话记录, 不生成报告 |
| `/export-session -p cc --compact` | 精简导出 (省略 tool 参数) |
| `/export-session -p cc --no-thinking` | 排除 thinking blocks |
| `/export-session -p cc --no-agents` | 排除 subagent 内容 |
| `/export-session -p oc --dir /path` | 自定义输出目录 |
| `/export-session -p cc --dir /path` | 同上 |

## Session ID 格式

| 平台 | 格式 | 示例 |
|------|------|------|
| oc | `ses_xxxx` | `ses_28e066f58ffeLJPxT5blvy7AqQ` |
| cc | UUID | `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx` |

## 参数识别规则

- `ses_xxxx` 或 UUID 格式 → 识别为 session-id
- `snake_case` 格式 → 识别为算子名, 自动搜索相关 session
- 多个算子名用逗号分隔 → 分别生成各自报告

## 实现脚本

```bash
# ── 定位脚本目录 ──
SKILL_DIR=""
for candidate in \
    "$(pwd)/.opencode/skills/export-session/scripts" \
    "$(pwd)/.claude/skills/export-session/scripts" \
    "$(find "$(pwd)" -path "*/export-session/scripts" -type d 2>/dev/null | head -1)"; do
    if [ -n "$candidate" ] && [ -f "$candidate/session-report-unified.py" ]; then
        SKILL_DIR="$candidate"; break
    fi
done
if [ -z "$SKILL_DIR" ]; then
    echo "[error] 找不到 export-session 脚本目录" >&2; exit 1
fi

# ── 解析参数 ──
ARGS="$ARGUMENTS"

# 展开逗号分隔的算子名
EXPANDED_ARGS=""
for arg in $ARGS; do
    if echo "$arg" | grep -qE '^[a-z][a-z0-9_]{2,}(,[a-z][a-z0-9_]{2,})+$'; then
        EXPANDED_ARGS="$EXPANDED_ARGS $(echo "$arg" | tr ',' ' ')"
    else
        EXPANDED_ARGS="$EXPANDED_ARGS $arg"
    fi
done
ARGS=$(echo "$EXPANDED_ARGS" | xargs)

# 生成报告
python3 "$SKILL_DIR/session-report-unified.py" $ARGS --cwd "$(pwd)"
```

## 安装

将 `export-session/` 目录复制到目标项目的 `.opencode/skills/` 或 `.claude/skills/` 下即可使用。