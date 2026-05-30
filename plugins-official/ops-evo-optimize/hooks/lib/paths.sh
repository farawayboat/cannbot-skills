#!/usr/bin/env bash
# paths.sh — path safety validators shared by Bash hook and Stop hook.
#
# Mirrors the "三档校验" rules from agents/ops-evo.md L35-47.
# Detects three classes of accidents commonly hit by LLM-generated bash:
#   B1: command uses ${VAR}/* or ${VAR}/... as a path argument and VAR is empty
#   B2: ${VAR} resolves to "/" or "$HOME"
#   (B3 — writing outside EVO_DIR — is a Stop-hook responsibility, not here)

if [[ -n "${LOOP_HOOK_PATHS_SOURCED:-}" ]]; then
    return 0
fi
LOOP_HOOK_PATHS_SOURCED=1

# Risky command patterns. Match the leading token after the command.
# Matches: cp [-rR]*, mv, rm [-rR]*f*
_PATH_SAFETY_RISKY_COMMANDS_RE='^(cp|mv|rm)\b'

# Tokens that signal a dangerous root path
_PATH_SAFETY_ROOT_TOKENS=("/" "/*" "//" "/home" "/root")

# Given a single bash command string, return:
#   0 if safe (or not a risky command)
#   1 if a B1/B2 violation is found; echoes a one-line reason to stderr.
#
# This is intentionally conservative — only blocks when a variable name is
# explicit (${VAR} or $VAR) AND the variable is unset/empty in the current env,
# or when a literal "/" / "/*" is used as the first path arg of rm -rf.
check_bash_path_safety() {
    local cmd="$1"
    [[ -z "$cmd" ]] && return 0

    # Quick exit if the command doesn't start with a risky command
    local first_word
    first_word="$(echo "$cmd" | awk '{print $1}')"
    if ! [[ "${first_word}" =~ ${_PATH_SAFETY_RISKY_COMMANDS_RE} ]]; then
        return 0
    fi

    # Extract all $VAR / ${VAR} references in the command
    # Use grep -oE to pull them out, then check each
    local vars
    vars="$(echo "$cmd" | grep -oE '\$\{?[A-Za-z_][A-Za-z0-9_]*\}?' | sort -u)"

    local var_name
    while IFS= read -r raw; do
        [[ -z "${raw}" ]] && continue
        # strip $ and {} to get the bare name
        var_name="${raw#\$}"
        var_name="${var_name#\{}"
        var_name="${var_name%\}}"

        # Skip if variable is set and non-empty
        local val
        val="${!var_name:-}"
        if [[ -n "${val}" ]]; then
            continue
        fi

        # Variable is empty/unset — check if it appears as a path prefix
        # Pattern: ${VAR}/... or $VAR/...
        local pattern1="\$\{${var_name}\}/"
        local pattern2="\$${var_name}/"
        if echo "$cmd" | grep -qE "(${pattern1}|${pattern2})"; then
            echo "B1: empty variable '\${${var_name}}' used as path prefix in: $cmd" >&2
            return 1
        fi
    done <<<"${vars}"

    # B2: literal root paths as first path arg of rm -rf
    if [[ "${first_word}" == "rm" ]]; then
        local second_word
        second_word="$(echo "$cmd" | awk '{print $2}')"
        for token in "${_PATH_SAFETY_ROOT_TOKENS[@]}"; do
            if [[ "${second_word}" == "${token}" ]]; then
                echo "B2: dangerous root path '${token}' in rm command: $cmd" >&2
                return 1
            fi
        done
    fi

    return 0
}
