#!/usr/bin/env bash
# common.sh — shared helpers for evolution loop hooks.
#
# Sourced by:
#   hooks/loop-stop.sh
#   hooks/loop-bash-safety.sh
#
# Provides:
#   - HOOK_DISABLED — 1 if LOOP_HOOK_DISABLE=1 (downgrades blocks to warn)
#   - hook_log "msg"            — stderr log with prefix
#   - hook_block "msg" [code]   — emit block reason, exit 2 (or 0 if HOOK_DISABLED=1)
#   - hook_allow                — exit 0 silently
#   - find_evo_dir              — echo absolute path containing state.json or empty
#   - read_state_field FIELD    — echo state.json field via python json.load
#   - read_stdin_json           — slurp stdin JSON into $STDIN_JSON
#   - json_get FIELD            — extract field from $STDIN_JSON (uses python)

if [[ -n "${LOOP_HOOK_COMMON_SOURCED:-}" ]]; then
    return 0
fi
LOOP_HOOK_COMMON_SOURCED=1

HOOK_NAME="${HOOK_NAME:-loop-hook}"
HOOK_DISABLED=0
if [[ "${LOOP_HOOK_DISABLE:-}" == "1" ]]; then
    HOOK_DISABLED=1
fi

# Locate state_ops.py relative to repo root.
# CLAUDE_PROJECT_DIR is set by Claude Code; fallback to script-relative resolution.
_resolve_project_root() {
    if [[ -n "${CLAUDE_PROJECT_DIR:-}" && -d "${CLAUDE_PROJECT_DIR}" ]]; then
        echo "${CLAUDE_PROJECT_DIR}"
        return
    fi
    # script lives at <root>/.claude/hooks/lib/common.sh — walk up 3 levels
    local self
    self="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    echo "$(cd "${self}/../../.." && pwd)"
}

PROJECT_ROOT="$(_resolve_project_root)"

# 探测 skills 目录（支持多种工具配置目录）
_find_skills_dir() {
    for d in .claude/skills .opencode/skills .trae/skills .trae-cn/skills .marscode/skills .cursor/skills .codex/skills .copilot/skills; do
        if [[ -d "${PROJECT_ROOT}/${d}" ]]; then
            echo "${d}"
            return
        fi
    done
    echo ".claude/skills"
}

SKILLS_DIR="$(_find_skills_dir)"
STATE_OPS_PY="${PROJECT_ROOT}/${SKILLS_DIR}/evolution-world-model/scripts/state_ops.py"

hook_log() {
    echo "[${HOOK_NAME}] $*" >&2
}

# Emit a block message. Always exits the process.
#   exit 2 in strict mode (default)
#   exit 0 in warn-only mode (LOOP_HOOK_DISABLE=1)
hook_block() {
    local msg="$1"
    local code="${2:-2}"
    if [[ ${HOOK_DISABLED} -eq 1 ]]; then
        hook_log "WARN-ONLY (disabled): ${msg}"
        exit 0
    fi
    echo "${msg}" >&2
    exit "${code}"
}

# Allow the operation. Always exits 0.
hook_allow() {
    exit 0
}

# Walk upward from CWD looking for a directory that contains state.json.
# Echo the directory path, or empty string if none found.
find_evo_dir() {
    local dir="${PWD}"
    while [[ "${dir}" != "/" ]]; do
        if [[ -f "${dir}/state.json" ]]; then
            echo "${dir}"
            return
        fi
        dir="$(dirname "${dir}")"
    done
    echo ""
}

# Read a top-level field from state.json in evo_dir.
# Echoes the raw string value (or empty).
read_state_field() {
    local evo_dir="$1"
    local field="$2"
    python3 -c "
import json, sys
try:
    with open('${evo_dir}/state.json') as f:
        d = json.load(f)
    v = d.get('${field}')
    if v is None:
        sys.exit(0)
    if isinstance(v, (dict, list)):
        print(json.dumps(v))
    else:
        print(v)
except Exception:
    sys.exit(0)
" 2>/dev/null
}

# Slurp stdin into $STDIN_JSON.
read_stdin_json() {
    STDIN_JSON=""
    local line
    while IFS= read -r line; do
        STDIN_JSON="${STDIN_JSON}${line}\n"
    done
}

# Extract a field from $STDIN_JSON using python.
json_get() {
    local field="$1"
    python3 -c "
import json, sys
try:
    d = json.loads('''${STDIN_JSON}''')
    v = d
    for part in '${field}'.split('.'):
        if isinstance(v, dict):
            v = v.get(part)
        else:
            v = None
            break
    if v is None:
        sys.exit(0)
    if isinstance(v, bool):
        print(v)
    elif isinstance(v, (dict, list)):
        print(json.dumps(v))
    else:
        print(v)
except Exception:
    sys.exit(0)
" 2>/dev/null
}

# Check world_model.json integrity (R15/R16).
# Echoes violations to stdout; returns 1 if any.
check_wm_integrity_rules() {
    local evo_dir="$1"
    local wm_path="${evo_dir}/world_model.json"
    if [[ ! -f "${wm_path}" ]]; then
        return 0
    fi

    local issues
    issues="$(python3 -c "
import json, sys
try:
    with open('${wm_path}') as f:
        wm = json.load(f)
    nodes = wm.get('decision_tree', {}).get('nodes', {})
    issues = []
    for nid, node in nodes.items():
        if node.get('mode') == 'open_exploration':
            sc = node.get('strategy_combination', [])
            if sc:
                issues.append(f'R15: open_exploration node {nid} has non-empty strategy_combination: {sc}')
            desc = node.get('description', '')
            if desc and len(desc) < 100 and node.get('status') != 'open':
                issues.append(f'R16: open_exploration node {nid} has stub description ({len(desc)} chars)')
    for issue in issues:
        print(issue)
except Exception as e:
    pass
" 2>/dev/null)"

    if [[ -n "${issues}" ]]; then
        echo "${issues}"
        return 1
    fi
    return 0
}
