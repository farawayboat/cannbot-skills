---
description: "导出会话记录并生成算子分析报告。用法: /export-session [session-id | 算子名[,算子名2,...]] [选项]"
allowed-tools: Bash, Read
---

导出当前会话记录并按算子粒度生成独立分析报告。

**输出文件** (默认目录: `./session-exports/`):
- `<session-id>.md` — 会话记录 (对话内容, thinking/subagent/tool 默认折叠)
- `<算子名>-report.md` — 分析报告 (Token消耗/人工介入/Skill评估), 每个算子一份

**参数识别规则**:
- `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx` 格式 → 识别为 session-id
- `snake_case` 格式 (如 `selu_grad`) → 识别为算子名, 自动搜索所有相关 session
- 多个算子名用逗号分隔 (如 `selu_grad,hard_swish`) → 分别生成各自的报告

```bash
# ── 定位脚本目录 ──
SKILL_DIR=""
for candidate in \
    "$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}" 2>/dev/null || echo "$0")")" 2>/dev/null && pwd)" \
    "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/export-session/scripts" \
    "$(find "$(pwd)" -path "*/.claude/skills/export-session/scripts" -type d 2>/dev/null | head -1)" \
    "$(find "${CLAUDE_CONFIG_DIR:-$HOME/.claude}" -path "*/export-session/scripts" -type d 2>/dev/null | head -1)"; do
    if [ -n "$candidate" ] && [ -f "$candidate/session-export.sh" ]; then
        SKILL_DIR="$candidate"; break
    fi
done
if [ -z "$SKILL_DIR" ]; then
    echo "[error] 找不到 export-session 脚本目录" >&2; exit 1
fi

# ── 解析参数 ──
EXPORT_ARGS="$ARGUMENTS"
RUN_REPORT=true
if echo " $ARGUMENTS " | grep -q ' --no-report '; then
    RUN_REPORT=false
    EXPORT_ARGS=$(echo "$ARGUMENTS" | sed 's/--no-report//')
fi

# ── 展开逗号分隔的算子名 ──
EXPANDED_ARGS=""
for arg in $EXPORT_ARGS; do
    if echo "$arg" | grep -qE '^[a-z][a-z0-9_]{2,}(,[a-z][a-z0-9_]{2,})+$'; then
        EXPANDED_ARGS="$EXPANDED_ARGS $(echo "$arg" | tr ',' ' ')"
    else
        EXPANDED_ARGS="$EXPANDED_ARGS $arg"
    fi
done
EXPORT_ARGS=$(echo "$EXPANDED_ARGS" | xargs)

# ── 1) 导出会话记录 ──
bash "$SKILL_DIR/session-export.sh" ${EXPORT_ARGS:-"--current"}

# ── 2) 生成算子分析报告 ──
if $RUN_REPORT && [ -f "$SKILL_DIR/session-report.py" ]; then
    REPORT_ARGS=$(echo "$EXPORT_ARGS" | sed 's/--compact//;s/--no-thinking//;s/--summary-only//;s/--json//;s/--no-agents//')
    python3 "$SKILL_DIR/session-report.py" ${REPORT_ARGS:-"--current"} --cwd "$(pwd)"
fi
```

**用法**:
| 命令 | 说明 |
|------|------|
| `/export-session` | 导出当前会话 + 自动检测算子生成报告 |
| `/export-session <算子名>` | 按算子名搜索所有关联 session, 导出每个session的会话记录 + 生成 `<算子名>-report.md` |
| `/export-session <算子名1>,<算子名2>` | 多算子批量导出, 每个算子独立搜索session并生成各自报告 |
| `/export-session <session-id>` | 导出指定 session, 自动检测其中的算子生成报告 |
| `/export-session --no-report` | 仅导出会话记录, 不生成分析报告 |
| `/export-session --list` | 列出所有可用 session |
| `/export-session --compact` | 精简导出 (省略 tool 参数) |
| `/export-session --no-thinking` | 排除 thinking blocks |
| `/export-session --no-agents` | 排除 subagent 内容 |
| `/export-session --dir /path` | 自定义输出目录 |

**安装**: 将 `.claude/skills/export-session/` 目录复制到目标项目的 `.claude/skills/` 下即可使用。
