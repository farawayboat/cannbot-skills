---
description: "导出会话记录并生成算子分析报告。用法: /export-session [session-id] [算子名...] [选项]"
allowed-tools: Bash, Read
---

导出当前会话记录（markdown）并按算子粒度生成独立分析报告。

**输出文件**:
- `<session-id>.md` — 会话记录（对话内容, subagent/thinking 折叠）
- `<算子名>-report.md` — 分析报告（Token消耗/人工介入/Skill评估）

```bash
SKILL_DIR="/mnt/workspace/skills/teams/ascendc-ops-dev-team/.claude/skills/export-session/scripts"
EXPORT_SH="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/scripts/session-export.sh"
REPORT_PY="${SKILL_DIR}/session-report.py"

# 分离标志
EXPORT_ARGS="$ARGUMENTS"
RUN_REPORT=true
if echo " $ARGUMENTS " | grep -q ' --no-report '; then
  RUN_REPORT=false
  EXPORT_ARGS=$(echo "$ARGUMENTS" | sed 's/--no-report//')
fi

# 1) 导出会话记录
if [ -f "$EXPORT_SH" ]; then
  bash "$EXPORT_SH" ${EXPORT_ARGS:-"--current"}
fi

# 2) 生成分析报告
if $RUN_REPORT && [ -f "$REPORT_PY" ]; then
  REPORT_ARGS=$(echo "$EXPORT_ARGS" | sed 's/--compact//;s/--no-thinking//;s/--summary-only//;s/--json//;s/--no-agents//')
  python3 "$REPORT_PY" ${REPORT_ARGS:-"--current"} --cwd "$(pwd)"
fi
```

**用法:**
- `/export-session` — 导出当前会话 + 自动检测算子生成报告
- `/export-session <session-id>` — 导出指定会话
- `/export-session selu_grad` — 搜索所有包含该算子的 session 生成报告
- `/export-session --no-report` — 仅导出会话, 不生成报告
- `/export-session --list` — 列出所有可用会话
- `/export-session --compact` — 精简导出
- `/export-session --no-thinking` — 排除 thinking blocks
- `/export-session --no-agents` — 排除 subagent 内容
- `/export-session --dir /path` — 自定义输出目录
