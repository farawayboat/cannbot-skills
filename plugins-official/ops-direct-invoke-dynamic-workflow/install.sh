#!/bin/bash
# ----------------------------------------------------------------------------------------------------------
# CANNBot Dynamic Workflow — 纯净版安装脚本（仅 Claude Code）
#
# Usage:
#   bash install.sh                          # 项目级，安装到当前目录
#   bash install.sh /path/to/your_project    # 项目级，安装到指定目录
#   bash install.sh --global                 # 全局，安装到 ~/.claude/
#   bash install.sh --help
#
# 安装内容（软链方式，源在本仓库内、改动自动同步）：
#   .claude/agents/                <- 本仓库 agents/{architect,developer,reviewer}.md
#   .claude/workflows/             <- 本仓库 workflows/cannbot-ops-direct-invoke.js
#   .claude/skills/                <- 共享 ops/<skill> 白名单 (依赖父目录 ops/)
#   <project_root>/CLAUDE.md       <- 本仓库 CLAUDE.md（如不存在自动生成）
#
# 与原版 init.sh 差异：去掉多工具适配（opencode/trae/cursor）、去掉 plugin/hooks 装载、
# 简化为 Claude Code 单一目标的 ~150 行脚本。
# ----------------------------------------------------------------------------------------------------------

set -e

# ---- 颜色 ----
if [ -t 1 ]; then
  G='\033[0;32m'; Y='\033[0;33m'; R='\033[0;31m'; C='\033[0;36m'; B='\033[1m'; D='\033[2m'; N='\033[0m'
else
  G=''; Y=''; R=''; C=''; B=''; D=''; N=''
fi
ok()   { echo -e "  ${D}${G}✓${N}${D} $*${N}"; }
warn() { echo -e "  ${Y}⚠${N}${D} $*${N}"; }
err()  { echo -e "  ${R}✗${N}${D} $*${N}"; }
info() { echo -e "  ${D}${C}→${N}${D} $*${N}"; }
step() { echo -e "${D}$*${N}"; }

show_help() {
  cat << 'EOF'
CANNBot Dynamic Workflow — 纯净版安装脚本（仅 Claude Code）

Usage: install.sh [TARGET]

TARGET:
  (默认)        项目级，安装到当前目录的 .claude/
  PATH          项目级，安装到 PATH 的 .claude/
  --global      全局，安装到 ~/.claude/

Options:
  --help        显示此帮助

Examples:
  bash install.sh                              # 安装到 $PWD/.claude/
  bash install.sh /path/to/proj                # 安装到 /path/to/proj/.claude/
  bash install.sh --global                     # 安装到 ~/.claude/

安装后启动 claude，使用 Workflow:
  Workflow({ name: "cannbot-ops-direct-invoke",
             args: { operator_name: "abs_custom", requirement: "..." } })
EOF
}

# ---- 参数解析 ----
TARGET="$PWD"
GLOBAL=0
for arg in "$@"; do
  case "$arg" in
    --help)   show_help; exit 0 ;;
    --global) GLOBAL=1 ;;
    *)        TARGET="$arg" ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$SCRIPT_DIR"
LOCAL_AGENT_ROOT="$PLUGIN_ROOT/agents"
LOCAL_WORKFLOW="$PLUGIN_ROOT/workflows/cannbot-ops-direct-invoke.js"

# 共享 skills 在父级 .../plugins-official/../ops/ （与原 init.sh 一致）
if [ -d "$PLUGIN_ROOT/../../ops" ]; then
  SHARED_SKILL_ROOT="$(cd "$PLUGIN_ROOT/../../ops" && pwd)"
else
  SHARED_SKILL_ROOT=""  # 无共享 skills 也能装，仅缺失 skill 引用
fi

# Skill 白名单（与原 init.sh 一致：3 个角色实际需要的 skill 集合）
INCLUDED_SKILLS="ascendc-tiling-design npu-arch ascendc-api-best-practices ascendc-regbase-best-practice \
ops-precision-standard ascendc-docs-search ascendc-env-check ascendc-precision-debug ops-profiling \
ascendc-direct-invoke-template torch-ascendc-op-extension ascendc-runtime-debug ascendc-crash-debug \
ascendc-code-review"

# ---- 决定 CONFIG_ROOT ----
if [ $GLOBAL -eq 1 ]; then
  CONFIG_ROOT="$HOME/.claude"
  INSTALL_BASE="$HOME"
else
  TARGET="$(cd "$TARGET" && pwd)"
  CONFIG_ROOT="$TARGET/.claude"
  INSTALL_BASE="$TARGET"
fi

# ---- Banner ----
echo ""
echo -e "${C}${B}CANNBot Dynamic Workflow${N}  — 纯净版安装脚本"
echo ""
echo "  目标: $CONFIG_ROOT"
echo "  模式: $([ $GLOBAL -eq 1 ] && echo 'global' || echo 'project')"
echo "  源码: $PLUGIN_ROOT"
echo ""

mkdir -p "$CONFIG_ROOT/agents" "$CONFIG_ROOT/workflows" "$CONFIG_ROOT/skills"

# ---- Step 1: 软链 agents ----
step "[1/4] 软链 3 个 Subagent..."
agent_count=0
for a in ascendc-kernel-architect.md ascendc-kernel-developer.md ascendc-kernel-reviewer.md; do
  src="$LOCAL_AGENT_ROOT/$a"
  dst="$CONFIG_ROOT/agents/$a"
  if [ ! -f "$src" ]; then
    err "源文件缺失: $src"; continue
  fi
  [ -e "$dst" ] || [ -L "$dst" ] && rm -f "$dst"
  ln -sfn "$src" "$dst"
  agent_count=$((agent_count + 1))
done
ok "Agents: $agent_count 个软链已建立"
echo ""

# ---- Step 2: 软链 workflow 脚本 ----
step "[2/4] 软链 Workflow 脚本..."
if [ ! -f "$LOCAL_WORKFLOW" ]; then
  err "源文件缺失: $LOCAL_WORKFLOW"; exit 1
fi
WF_DST="$CONFIG_ROOT/workflows/cannbot-ops-direct-invoke.js"
[ -e "$WF_DST" ] || [ -L "$WF_DST" ] && rm -f "$WF_DST"
ln -sfn "$LOCAL_WORKFLOW" "$WF_DST"
ok "Workflow: cannbot-ops-direct-invoke.js"
echo ""

# ---- Step 3: 软链共享 skills（白名单）----
step "[3/4] 软链共享 Skills..."
if [ -z "$SHARED_SKILL_ROOT" ] || [ ! -d "$SHARED_SKILL_ROOT" ]; then
  warn "共享 skills 目录未找到（$PLUGIN_ROOT/../../ops/）"
  warn "Workflow 仍可运行，但若 agent 引用某 skill 将报缺失"
  skill_count=0
else
  skill_count=0
  for s in $INCLUDED_SKILLS; do
    src="$SHARED_SKILL_ROOT/$s"
    if [ ! -d "$src" ]; then continue; fi
    dst="$CONFIG_ROOT/skills/$s"
    [ -e "$dst" ] || [ -L "$dst" ] && rm -rf "$dst"
    ln -sfn "$src" "$dst"
    skill_count=$((skill_count + 1))
  done
  ok "Skills: $skill_count 个软链已建立（来源 $SHARED_SKILL_ROOT）"
fi
echo ""

# ---- Step 4: 生成 CLAUDE.md（如不存在）----
step "[4/4] 部署 CLAUDE.md..."
CLAUDE_MD="$INSTALL_BASE/CLAUDE.md"
if [ -f "$CLAUDE_MD" ]; then
  info "CLAUDE.md 已存在，跳过（如需覆盖请手动删除）"
else
  cat > "$CLAUDE_MD" << CLAUDE_EOF
# CANNBot · Dynamic Workflow

本项目通过 CANNBot 动态 Workflow 进行 Ascend C Kernel 直调算子开发：环境检查→设计→串讲→开发→审查→修复→性能验收→汇报，全程由 \`workflows/cannbot-ops-direct-invoke.js\` 编排，一次调用确定性跑完。

## 调用

\`\`\`
Workflow({ name: "cannbot-ops-direct-invoke",
           args: { operator_name: "<算子名>", requirement: "<需求描述>" } })
\`\`\`

或直接自然语言："用 Workflow 跑一遍 <算子名> 算子开发，<需求描述>"。

## 详细文档

- 仓库 README: \`$PLUGIN_ROOT/README.md\`
- 快速入门: \`$PLUGIN_ROOT/quickstart.md\`
- Workflow 内部细节: \`$PLUGIN_ROOT/workflows/WORKFLOW.md\`

## 产出位置

代码与文档落盘到 \`operators/<operator_name>/\` 与 \`operators/<operator_name>/docs/\`。
CLAUDE_EOF
  ok "CLAUDE.md 已生成 → $CLAUDE_MD"
fi
echo ""

# ---- 健康检查 ----
step "[健康检查]"
[ -d "$CONFIG_ROOT/agents" ] && [ "$(ls -A "$CONFIG_ROOT/agents")" ] && ok "agents/ 非空" || err "agents/ 缺失或空"
[ -f "$CONFIG_ROOT/workflows/cannbot-ops-direct-invoke.js" ] && ok "workflows/cannbot-ops-direct-invoke.js 存在" || err "workflow 缺失"
[ -d "$CONFIG_ROOT/skills" ] && ok "skills/ 已建" || warn "skills/ 未建"
[ -f "$CLAUDE_MD" ] && ok "CLAUDE.md 存在" || err "CLAUDE.md 缺失"

# 生成 manifest
cat > "$CONFIG_ROOT/cannbot-dynamic-workflow-manifest.json" << EOF
{
  "brand": "CANNBot Dynamic Workflow (Pure)",
  "version": "1.0.0",
  "mode": "$([ $GLOBAL -eq 1 ] && echo 'global' || echo 'project')",
  "plugin_root": "$PLUGIN_ROOT",
  "config_root": "$CONFIG_ROOT",
  "agent_count": $agent_count,
  "skill_count": $skill_count,
  "install_time": "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
}
EOF
ok "Manifest: $CONFIG_ROOT/cannbot-dynamic-workflow-manifest.json"

echo ""
echo -e "  ${G}${B}✓ 安装完成${N}"
echo ""
echo -e "  ${B}快速使用：${N}"
echo -e "  ${C}1.${N} 启动: ${G}claude${N}"
echo -e "  ${C}2.${N} 在会话里说: ${G}${B}用 Workflow 帮我开发一个 abs 算子，支持 float16，shape [1,128]/[4,2048]/[32,4096]${N}"
echo ""
echo -e "  详细用法见: ${C}$PLUGIN_ROOT/quickstart.md${N}"
echo ""
