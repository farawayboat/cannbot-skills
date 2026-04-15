#!/usr/bin/env bash
set -euo pipefail

###############################################################################
# session-export.sh - Export Claude Code / OpenCode session transcripts to markdown
# Version: 1.0.1
# Dependencies: jq (1.6+), bash (4+)
# Platform: Claude Code (~/.claude) and OpenCode (~/.opencode)
###############################################################################

SCRIPT_VERSION="1.0.1"

_detect_config_dir() {
    # 智能检测: 优先检查有 projects 目录且有 jsonl 文件的配置目录
    # 检测顺序: OPENCODE_CONFIG_DIR > CLAUDE_CONFIG_DIR > ~/.opencode > ~/.claude
    # 每个候选目录必须满足: projects 子目录存在且至少有一个 jsonl 文件
    
    local candidates=()
    
    # 环境变量优先
    if [[ -n "${OPENCODE_CONFIG_DIR:-}" ]]; then
        candidates+=("${OPENCODE_CONFIG_DIR}")
    fi
    if [[ -n "${CLAUDE_CONFIG_DIR:-}" ]]; then
        candidates+=("${CLAUDE_CONFIG_DIR}")
    fi
    
    # 默认路径
    candidates+=("$HOME/.opencode" "$HOME/.claude")
    
    # 检查每个候选目录是否有实际的 session 数据
    for config_dir in "${candidates[@]}"; do
        if [[ -d "$config_dir/projects" ]]; then
            # 检查是否有 jsonl 文件 (排除 subagents 目录)
            if find "$config_dir/projects" -maxdepth 2 -name '*.jsonl' -type f 2>/dev/null | grep -v '/subagents/' | head -1 | grep -q .; then
                echo "$config_dir"
                return
            fi
        fi
    done
    
    # 兜底: 返回第一个存在的目录
    for config_dir in "${candidates[@]}"; do
        if [[ -d "$config_dir" ]]; then
            echo "$config_dir"
            return
        fi
    done
    
    # 最后兜底
    echo "$HOME/.claude"
}
CONFIG_DIR="$(_detect_config_dir)"
DEFAULT_OUTPUT_DIR="./session-exports"

# --- Colors ---
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
NC='\033[0m'

log()  { echo -e "${GREEN}[export]${NC} $*" >&2; }
warn() { echo -e "${YELLOW}[warn]${NC} $*" >&2; }
err()  { echo -e "${RED}[error]${NC} $*" >&2; }

# --- Pricing (USD per million tokens) ---
price_for() {
    local model="$1" field="$2"
    case "$model" in
        *opus*)
            case "$field" in
                input)       echo "15.00" ;;
                output)      echo "75.00" ;;
                cache_read)  echo "1.875" ;;
                cache_write) echo "18.75" ;;
            esac ;;
        *sonnet*)
            case "$field" in
                input)       echo "3.00" ;;
                output)      echo "15.00" ;;
                cache_read)  echo "0.30" ;;
                cache_write) echo "3.75" ;;
            esac ;;
        *haiku*)
            case "$field" in
                input)       echo "1.00" ;;
                output)      echo "5.00" ;;
                cache_read)  echo "0.10" ;;
                cache_write) echo "1.25" ;;
            esac ;;
        *)
            case "$field" in
                input)       echo "15.00" ;;
                output)      echo "75.00" ;;
                cache_read)  echo "1.875" ;;
                cache_write) echo "18.75" ;;
            esac ;;
    esac
}

calc_cost() {
    local model="$1" input="$2" output="$3" cache_read="$4" cache_write="$5"
    local pi po pcr pcw
    pi=$(price_for "$model" input)
    po=$(price_for "$model" output)
    pcr=$(price_for "$model" cache_read)
    pcw=$(price_for "$model" cache_write)
    awk "BEGIN { printf \"%.4f\", ($input*$pi + $output*$po + $cache_read*$pcr + $cache_write*$pcw) / 1000000 }"
}

# --- Argument parsing ---
MODE="auto"         # auto|current|all|list|specific|merge
OUTPUT_DIR="$DEFAULT_OUTPUT_DIR"
INCLUDE_THINKING=true
INCLUDE_AGENTS=true
COMPACT=false
JSON_OUTPUT=false
SUMMARY_ONLY=false
SESSION_IDS=()
OP_NAMES=()
MERGE=false
TRUNCATE_LEN=10000

usage() {
    cat <<'USAGE'
Usage: session-export.sh [OPTIONS] [SESSION_ID...]

Export Claude Code / OpenCode session transcripts to markdown reports.

Options:
  --current          Export the currently active session
  --all              Export all available sessions
  --list             List all available sessions (no export)
  --merge            Merge specified sessions into one report
  -d, --dir DIR      Output directory (default: ./session-exports)
  --no-thinking      Exclude thinking blocks
  --no-agents        Exclude subagent transcripts
  --compact          Omit tool result details
  --json             Output stats as JSON (no markdown)
  --summary-only     Only output statistics, skip conversation
  -h, --help         Show this help

Examples:
  session-export.sh                     # Export latest session
  session-export.sh --current           # Export active session
  session-export.sh --list              # List all sessions
  session-export.sh <session-id>        # Export specific session
  session-export.sh --all --compact     # Export all, compact
  session-export.sh --merge id1 id2     # Merge two sessions
USAGE
    exit 0
}

# --- Operator name detection ---
is_uuid() {
    [[ "$1" =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]]
}

is_operator_name() {
    [[ "$1" =~ ^[a-z][a-z0-9_]{2,}$ ]] && ! is_uuid "$1"
}

find_sessions_for_op() {
    local op="$1"
    local matched=()
    local seen=()
    for jl in $(find "$CONFIG_DIR/projects" -maxdepth 2 -name '*.jsonl' -type f 2>/dev/null); do
        local dir_name
        dir_name=$(basename "$(dirname "$jl")")
        # Skip subagent files
        [[ "$dir_name" == "subagents" ]] && continue
        local sid
        sid=$(basename "$jl" .jsonl)
        # Check first 50KB of JSONL for operator name
        if head -c 51200 "$jl" 2>/dev/null | grep -q "$op"; then
            matched+=("$sid")
            continue
        fi
        # Check subagent meta files
        local sa_dir="${jl%.jsonl}/subagents"
        if [[ -d "$sa_dir" ]]; then
            for m in "$sa_dir"/agent-*.meta.json; do
                [[ -f "$m" ]] || continue
                if grep -q "$op" "$m" 2>/dev/null; then
                    matched+=("$sid")
                    break
                fi
            done
        fi
    done
    printf '%s\n' "${matched[@]}" | sort -u
}

parse_args() {
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --current)      MODE="current"; shift ;;
            --all)          MODE="all"; shift ;;
            --list)         MODE="list"; shift ;;
            --merge)        MERGE=true; MODE="specific"; shift ;;
            -d|--dir)       OUTPUT_DIR="$2"; shift 2 ;;
            --no-thinking)  INCLUDE_THINKING=false; shift ;;
            --no-agents)    INCLUDE_AGENTS=false; shift ;;
            --compact)      COMPACT=true; shift ;;
            --json)         JSON_OUTPUT=true; shift ;;
            --summary-only) SUMMARY_ONLY=true; shift ;;
            -h|--help)      usage ;;
            -*)             err "Unknown option: $1"; usage ;;
            *)              if is_operator_name "$1"; then
                                OP_NAMES+=("$1"); MODE="specific"
                            else
                                SESSION_IDS+=("$1"); MODE="specific"
                            fi; shift ;;
        esac
    done
}

# --- Session discovery ---
encode_project_path() {
    echo "$1" | sed 's|/|-|g'
}

find_all_sessions() {
    find "$CONFIG_DIR/projects" -maxdepth 2 -name '*.jsonl' -type f 2>/dev/null | sort
}

find_session_jsonl() {
    local sid="$1"
    find "$CONFIG_DIR/projects" -maxdepth 2 -name "${sid}.jsonl" -type f 2>/dev/null | head -1
}

find_current_session() {
    local latest_file latest_sid

    # Method 1: Match parent PID to session filename (most reliable when called from Claude)
    if [[ -n "${PPID:-}" && -f "$CONFIG_DIR/sessions/${PPID}.json" ]]; then
        latest_sid=$(jq -r '.sessionId // empty' "$CONFIG_DIR/sessions/${PPID}.json" 2>/dev/null)
        if [[ -n "$latest_sid" ]]; then
            echo "$latest_sid"
            return 0
        fi
    fi

    # Method 2: Find the most recently modified JSONL (reflects actual writes)
    local newest_jsonl
    newest_jsonl=$(find "$CONFIG_DIR/projects" -maxdepth 2 -name '*.jsonl' -type f -printf '%T@ %p\n' 2>/dev/null | sort -rn | head -1 | awk '{print $2}')
    if [[ -n "$newest_jsonl" ]]; then
        latest_sid=$(basename "$newest_jsonl" .jsonl)
        echo "$latest_sid"
        return 0
    fi

    # Method 3: Fallback to newest session/*.json by mtime
    latest_file=$(ls -t "$CONFIG_DIR"/sessions/*.json 2>/dev/null | head -1)
    if [[ -z "$latest_file" ]]; then
        err "No active session found in $CONFIG_DIR/sessions/"
        return 1
    fi
    latest_sid=$(jq -r '.sessionId' "$latest_file")
    echo "$latest_sid"
}

find_latest_session() {
    local latest=""
    local latest_ts=""
    for f in $(find_all_sessions); do
        local ts
        ts=$(jq -r 'select(.type=="user" and .isMeta!=true) | .timestamp // "" | tostring' "$f" 2>/dev/null | head -1)
        if [[ -n "$ts" && "$ts" != "null" && "$ts" != "0" ]]; then
            if [[ -z "$latest_ts" || "$ts" > "$latest_ts" ]]; then
                latest_ts="$ts"
                latest=$(basename "$f" .jsonl)
            fi
        fi
    done
    echo "$latest"
}

list_sessions() {
    log "Available sessions:"
    echo ""
    printf "%-38s %-20s %-12s %-30s %s\n" "SESSION ID" "STARTED" "MESSAGES" "PROJECT" "MODEL"
    printf "%s\n" "$(printf '%.0s-' {1..130})"

    for jsonl in $(find_all_sessions); do
        local sid project_dir msg_count first_ts model started
        sid=$(basename "$jsonl" .jsonl)
        project_dir=$(basename "$(dirname "$jsonl")")

        # Get first non-meta user timestamp
        first_ts=$(jq -r 'select(.type=="user" and .isMeta!=true) | .timestamp | tostring' "$jsonl" 2>/dev/null | head -1)
        if [[ -z "$first_ts" || "$first_ts" == "null" ]]; then
            first_ts=""
        fi
        started=$(format_timestamp "${first_ts:-0}")

        msg_count=$(jq -c 'select(.type=="user" or .type=="assistant") | select(.isMeta!=true)' "$jsonl" 2>/dev/null | wc -l)

        model=$(jq -r 'select(.type=="assistant") | .message.model // empty' "$jsonl" 2>/dev/null | head -1)
        model=${model:-unknown}

        printf "%-38s %-20s %-12s %-30s %s\n" "$sid" "$started" "$msg_count" "$project_dir" "$model"
    done
}

# --- Parsing functions ---

extract_metadata() {
    local jsonl="$1"
    local sid project_dir

    sid=$(jq -r 'select(.type=="user" and .isMeta!=true) | .sessionId // empty' "$jsonl" 2>/dev/null | head -1)
    project_dir=$(basename "$(dirname "$jsonl")")

    jq -n \
        --arg sid "$sid" \
        --arg project "$project_dir" \
        --argjson meta "$(jq -s '
            [.[] | select(.type=="user" and .isMeta!=true)] |
            {
                sessionId: (.[0].sessionId // "unknown"),
                version: (.[0].version // "unknown"),
                cwd: (.[0].cwd // "unknown"),
                entrypoint: (.[0].entrypoint // "unknown"),
                gitBranch: (.[0].gitBranch // "unknown"),
                slug: (.[0].slug // ""),
                firstTimestamp: (.[0].timestamp // 0),
                lastTimestamp: (.[-1].timestamp // 0)
            }
        ' "$jsonl" 2>/dev/null)" \
        --argjson models "$(jq -s '
            [.[] | select(.type=="assistant") | .message.model // "unknown"] | unique
        ' "$jsonl" 2>/dev/null)" \
        --argjson msg_counts "$(jq -s '{
            user: ([.[] | select(.type=="user" and .isMeta!=true)] | length),
            assistant: ([.[] | select(.type=="assistant")] | length),
            total: ([.[] | select((.type=="user" and .isMeta!=true) or .type=="assistant")] | length)
        }' "$jsonl" 2>/dev/null)" \
        --argjson turns "$(jq -s '
            [.[] | select(.type=="system" and .subtype=="turn_duration")] | length
        ' "$jsonl" 2>/dev/null)" \
        '{
            sessionId: $meta.sessionId,
            project: $project,
            version: $meta.version,
            cwd: $meta.cwd,
            entrypoint: $meta.entrypoint,
            gitBranch: $meta.gitBranch,
            slug: $meta.slug,
            firstTimestamp: $meta.firstTimestamp,
            lastTimestamp: $meta.lastTimestamp,
            models: $models,
            messageCounts: $msg_counts,
            turnCount: $turns
        }'
}

compute_token_stats() {
    local jsonl="$1"
    jq -s '[.[] | select(.type=="assistant") | .message.usage // {}] | {
        input_tokens: ([.[].input_tokens // 0] | add // 0),
        output_tokens: ([.[].output_tokens // 0] | add // 0),
        cache_read: ([.[].cache_read_input_tokens // 0] | add // 0),
        cache_create: ([.[].cache_creation_input_tokens // 0] | add // 0)
    }' "$jsonl" 2>/dev/null
}

compute_model_breakdown() {
    local jsonl="$1"
    jq -s '[.[] | select(.type=="assistant") | {model: (.message.model // "unknown"), usage: (.message.usage // {})}] |
        group_by(.model) |
        map({
            model: .[0].model,
            input: ([.[].usage.input_tokens // 0] | add // 0),
            output: ([.[].usage.output_tokens // 0] | add // 0),
            cache_read: ([.[].usage.cache_read_input_tokens // 0] | add // 0),
            cache_create: ([.[].usage.cache_creation_input_tokens // 0] | add // 0),
            count: length
        })' "$jsonl" 2>/dev/null
}

compute_turn_stats() {
    local jsonl="$1"
    jq -c 'select(.type=="system" and .subtype=="turn_duration") |
        {durationMs, messageCount, timestamp}' "$jsonl" 2>/dev/null
}

# --- Content extraction ---

format_timestamp() {
    local ts="$1"
    if [[ "$ts" == "0" || "$ts" == "null" || -z "$ts" ]]; then
        echo "unknown"
        return
    fi
    # ISO 8601 string (e.g. 2026-03-30T10:41:57.651Z)
    if [[ "$ts" == *T* ]]; then
        echo "${ts%%.*}" | sed 's/T/ /'
        return
    fi
    # Millisecond integer
    date -d "@$((ts / 1000))" '+%Y-%m-%d %H:%M:%S' 2>/dev/null ||
    date -r "$((ts / 1000))" '+%Y-%m-%d %H:%M:%S' 2>/dev/null ||
    echo "$ts"
}

# Convert timestamp to epoch seconds for arithmetic
ts_to_epoch() {
    local ts="$1"
    if [[ "$ts" == "0" || "$ts" == "null" || -z "$ts" ]]; then
        echo "0"
        return
    fi
    if [[ "$ts" == *T* ]]; then
        # ISO 8601 -> epoch via date
        date -d "$ts" '+%s' 2>/dev/null || echo "0"
    else
        echo "$((ts / 1000))"
    fi
}

format_duration() {
    local ms="$1"
    local total_sec=$((ms / 1000))
    local hours=$((total_sec / 3600))
    local mins=$(( (total_sec % 3600) / 60 ))
    local secs=$((total_sec % 60))
    if (( hours > 0 )); then
        printf "%dh %dm %ds" "$hours" "$mins" "$secs"
    elif (( mins > 0 )); then
        printf "%dm %ds" "$mins" "$secs"
    else
        printf "%ds" "$secs"
    fi
}

format_duration_secs() {
    local total_sec="$1"
    local hours=$((total_sec / 3600))
    local mins=$(( (total_sec % 3600) / 60 ))
    local secs=$((total_sec % 60))
    if (( hours > 0 )); then
        printf "%dh %dm %ds" "$hours" "$mins" "$secs"
    elif (( mins > 0 )); then
        printf "%dm %ds" "$mins" "$secs"
    else
        printf "%ds" "$secs"
    fi
}

truncate_text() {
    local text="$1" max="$2"
    if (( ${#text} > max )); then
        echo "${text:0:$max}

[... truncated, ${#text} chars total]"
    else
        echo "$text"
    fi
}

# Strip ANSI escape codes, control characters, and leaked JSON metadata
sanitize_text() {
    local text="$1"
    # Use perl for reliable multi-pattern stripping (faster than chained sed)
    text=$(printf '%s' "$text" | perl -pe '
        s/\x1b\[[0-9;]*[a-zA-Z]//g;        # ESC [ ... letter
        s/\[[\d;]*m//g;                      # bare [0;32m etc
        s/<system-reminder>.*?<\/system-reminder>//gs;  # system reminders
        s/"(?:parentUuid|isSidechain|promptId|agentId|sourceToolAssistantUUID|userType|entrypoint|sessionId|version|gitBranch|slug)":"[^"]*",?\s*//g;
    ' 2>/dev/null || echo "$text")
    echo "$text"
}

extract_conversation_md() {
    local jsonl="$1"
    local session_dir="${jsonl%.jsonl}"
    local turn_num=0

    # Build agent metadata index: agent_id -> "type|description"
    declare -A AGENT_META
    if [[ -d "$session_dir/subagents" ]]; then
        for meta_file in "$session_dir"/subagents/agent-*.meta.json; do
            [[ -f "$meta_file" ]] || continue
            local aid atype adesc
            aid=$(basename "$meta_file" .meta.json)
            atype=$(jq -r '.agentType // "unknown"' "$meta_file" 2>/dev/null)
            adesc=$(jq -r '.description // ""' "$meta_file" 2>/dev/null)
            AGENT_META["$aid"]="${atype}|${adesc}"
        done
    fi

    jq -c 'select((.type=="user" and .isMeta!=true) or .type=="assistant")' "$jsonl" 2>/dev/null | while IFS= read -r line; do
        local msg_type timestamp
        msg_type=$(echo "$line" | jq -r '.type')
        timestamp=$(echo "$line" | jq -r '.timestamp // 0')
        local ts_fmt
        ts_fmt=$(format_timestamp "$timestamp")

        if [[ "$msg_type" == "user" ]]; then
            turn_num=$((turn_num + 1))
            echo ""
            echo "---"
            echo ""
            echo "### Turn $turn_num"
            echo "> $ts_fmt"
            echo ""
            echo "#### User"
            echo ""

            local content_type
            content_type=$(echo "$line" | jq -r '.message.content | type')

            if [[ "$content_type" == "string" ]]; then
                local text
                text=$(echo "$line" | jq -r '.message.content')
                text=$(sanitize_text "$text")
                # Skip system-reminder noise
                if [[ "$text" != *"<system-reminder>"* ]]; then
                    echo "$text"
                else
                    # Extract user text before system-reminder
                    local clean
                    clean=$(echo "$text" | sed 's/<system-reminder>.*//g' | head -c 3000)
                    [[ -n "$clean" ]] && echo "$clean" || echo "*[system notification]*"
                fi
            elif [[ "$content_type" == "array" ]]; then
                echo "$line" | jq -r '.message.content[] |
                    if .type == "text" then .text
                    elif .type == "tool_result" then
                        "> **Tool Result**: \(.content // .text // "[no content]" | tostring | .[0:300])"
                    else ""
                    end | select(length > 0)' 2>/dev/null | while IFS= read -r chunk; do
                    echo "$(sanitize_text "$chunk")"
                done
            fi
            echo ""

        elif [[ "$msg_type" == "assistant" ]]; then
            echo "#### Assistant"
            echo ""

            local model
            model=$(echo "$line" | jq -r '.message.model // "unknown"')

            # Collect Agent spawns for inline expansion
            local agent_spawns=()

            echo "$line" | jq -c '.message.content[]?' 2>/dev/null | while IFS= read -r block; do
                local block_type
                block_type=$(echo "$block" | jq -r '.type')

                case "$block_type" in
                    thinking)
                        if [[ "$INCLUDE_THINKING" == true ]]; then
                            local thinking_text thinking_len
                            thinking_text=$(echo "$block" | jq -r '.thinking // ""')
                            thinking_len=${#thinking_text}
                            echo "<details>"
                            echo "<summary>Thinking ($thinking_len chars)</summary>"
                            echo ""
                            echo '```'
                            echo "$thinking_text"
                            echo '```'
                            echo ""
                            echo "</details>"
                            echo ""
                        fi
                        ;;
                    text)
                        local raw_text
                        raw_text=$(echo "$block" | jq -r '.text // ""')
                        echo "$(sanitize_text "$raw_text")"
                        echo ""
                        ;;
                    tool_use)
                        local tool_name tool_id
                        tool_name=$(echo "$block" | jq -r '.name // "unknown"')
                        tool_id=$(echo "$block" | jq -r '.id // ""')

                        if [[ "$tool_name" == "Agent" ]]; then
                            # Inline subagent expansion
                            local agent_desc agent_subtype agent_prompt
                            agent_desc=$(echo "$block" | jq -r '.input.description // ""')
                            agent_subtype=$(echo "$block" | jq -r '.input.subagent_type // ""')
                            agent_prompt=$(echo "$block" | jq -r '.input.prompt // "" | .[0:300]')

                            echo "##### Subagent: \`$agent_subtype\` — $agent_desc"
                            echo ""
                            echo "<details>"
                            echo "<summary>Prompt (click to expand)</summary>"
                            echo ""
                            echo '```'
                            echo "$agent_prompt"
                            if (( $(echo "$block" | jq -r '.input.prompt // "" | length') > 300 )); then
                                echo "[... truncated]"
                            fi
                            echo '```'
                            echo ""
                            echo "</details>"
                            echo ""

                            # Find and inline the subagent transcript
                            _inline_subagent "$session_dir" "$agent_desc" "$agent_subtype"

                        elif [[ "$COMPACT" == true ]]; then
                            echo "> **Tool**: \`$tool_name\`"
                            echo ""
                        else
                            local tool_input
                            tool_input=$(echo "$block" | jq -r '.input | tostring | .[0:1000]' 2>/dev/null)
                            echo "> **Tool**: \`$tool_name\`"
                            if [[ ${#tool_input} -gt 5 && "$tool_input" != "null" ]]; then
                                echo '> ```json'
                                echo "> $tool_input"
                                echo '> ```'
                            fi
                            echo ""
                        fi
                        ;;
                esac
            done

            # Token usage line
            local in_tok out_tok cr_tok
            in_tok=$(echo "$line" | jq -r '.message.usage.input_tokens // 0')
            out_tok=$(echo "$line" | jq -r '.message.usage.output_tokens // 0')
            cr_tok=$(echo "$line" | jq -r '.message.usage.cache_read_input_tokens // 0')
            if [[ "$in_tok" != "0" || "$out_tok" != "0" ]]; then
                echo "> *Tokens: in=$in_tok out=$out_tok cache_read=$cr_tok | $model*"
                echo ""
            fi
        fi
    done
}

# Inline a subagent's transcript into the conversation timeline
_inline_subagent() {
    local session_dir="$1" target_desc="$2" target_type="$3"

    [[ ! -d "$session_dir/subagents" ]] && return

    # Find matching agent by description
    local matched_jsonl=""
    for meta_file in "$session_dir"/subagents/agent-*.meta.json; do
        [[ -f "$meta_file" ]] || continue
        local adesc atype
        adesc=$(jq -r '.description // ""' "$meta_file" 2>/dev/null)
        atype=$(jq -r '.agentType // ""' "$meta_file" 2>/dev/null)
        if [[ "$adesc" == "$target_desc" ]] || { [[ -n "$target_type" ]] && [[ "$atype" == "$target_type" ]] && [[ "$adesc" == "$target_desc" ]]; }; then
            local aid
            aid=$(basename "$meta_file" .meta.json)
            matched_jsonl="$session_dir/subagents/${aid}.jsonl"
            break
        fi
    done

    if [[ -z "$matched_jsonl" || ! -f "$matched_jsonl" ]]; then
        echo "> *[Subagent transcript not found]*"
        echo ""
        return
    fi

    # Compute stats
    local a_stats a_in a_out a_msgs
    a_stats=$(compute_token_stats "$matched_jsonl")
    a_in=$(echo "$a_stats" | jq '.input_tokens')
    a_out=$(echo "$a_stats" | jq '.output_tokens')
    a_msgs=$(jq -c 'select((.type=="user" and .isMeta!=true) or .type=="assistant")' "$matched_jsonl" 2>/dev/null | wc -l)

    echo "<details>"
    echo "<summary>Subagent Transcript ($a_msgs messages, tokens: in=$a_in out=$a_out)</summary>"
    echo ""

    # Extract subagent conversation
    jq -c 'select((.type=="user" and .isMeta!=true) or .type=="assistant")' "$matched_jsonl" 2>/dev/null | while IFS= read -r aline; do
        local atype
        atype=$(echo "$aline" | jq -r '.type')

        if [[ "$atype" == "assistant" ]]; then
            echo "$aline" | jq -c '.message.content[]?' 2>/dev/null | while IFS= read -r ablock; do
                local abt
                abt=$(echo "$ablock" | jq -r '.type')
                case "$abt" in
                    thinking)
                        if [[ "$INCLUDE_THINKING" == true ]]; then
                            local atxt alen
                            atxt=$(echo "$ablock" | jq -r '.thinking // ""')
                            alen=${#atxt}
                            if (( alen > 0 )); then
                                echo "<details>"
                                echo "<summary>Agent Thinking ($alen chars)</summary>"
                                echo ""
                                echo '```'
                                if (( alen > TRUNCATE_LEN )); then
                                    echo "${atxt:0:$TRUNCATE_LEN}"
                                    echo "[... truncated, $alen chars total]"
                                else
                                    echo "$atxt"
                                fi
                                echo '```'
                                echo "</details>"
                                echo ""
                            fi
                        fi
                        ;;
                    text)
                        local atxt
                        atxt=$(echo "$ablock" | jq -r '.text // ""')
                        if (( ${#atxt} > 0 )); then
                            echo "$atxt"
                            echo ""
                        fi
                        ;;
                    tool_use)
                        local atn
                        atn=$(echo "$ablock" | jq -r '.name // "?"')
                        if [[ "$COMPACT" == true ]]; then
                            echo "> Tool: \`$atn\`"
                        else
                            local ainput
                            ainput=$(echo "$ablock" | jq -r '.input | tostring | .[0:500]' 2>/dev/null)
                            echo "> Tool: \`$atn\` — $ainput"
                        fi
                        echo ""
                        ;;
                esac
            done
        fi
    done

    echo "</details>"
    echo ""
}

# --- Subagent parsing ---

parse_subagents_md() {
    local jsonl="$1"
    local session_dir="${jsonl%.jsonl}"

    if [[ ! -d "$session_dir/subagents" ]]; then
        echo "*No subagents in this session.*"
        return
    fi

    local has_agents=false
    local idx=0

    echo "| # | Type | Description | Messages | Input Tokens | Output Tokens |"
    echo "|---|------|-------------|----------|-------------|--------------|"

    for meta_file in "$session_dir"/subagents/agent-*.meta.json; do
        [[ -f "$meta_file" ]] || continue
        has_agents=true
        idx=$((idx + 1))

        local agent_id agent_type description
        agent_id=$(basename "$meta_file" .meta.json)
        agent_type=$(jq -r '.agentType // "unknown"' "$meta_file")
        description=$(jq -r '.description // ""' "$meta_file")

        local agent_jsonl="${session_dir}/subagents/${agent_id}.jsonl"
        local a_in=0 a_out=0 a_msgs=0
        if [[ -f "$agent_jsonl" ]]; then
            local agent_stats
            agent_stats=$(compute_token_stats "$agent_jsonl")
            a_in=$(echo "$agent_stats" | jq '.input_tokens')
            a_out=$(echo "$agent_stats" | jq '.output_tokens')
            a_msgs=$(jq -c 'select((.type=="user" and .isMeta!=true) or .type=="assistant")' "$agent_jsonl" 2>/dev/null | wc -l)
        fi

        printf "| %d | %s | %s | %d | %'d | %'d |\n" "$idx" "$agent_type" "${description:0:60}" "$a_msgs" "$a_in" "$a_out"
    done
    echo ""

    if [[ "$has_agents" == false ]]; then
        echo "*No subagents in this session.*"
    else
        echo "> Subagent transcripts are inlined in the conversation timeline above."
    fi
}

# --- Tasks ---

parse_tasks_md() {
    local sid="$1"
    local task_dir="$CONFIG_DIR/tasks/$sid"

    if [[ ! -d "$task_dir" ]]; then
        echo "*No tasks recorded for this session.*"
        return
    fi

    local has_tasks=false

    for status in completed in_progress pending; do
        local tasks_of_status=()
        for f in "$task_dir"/[0-9]*.json; do
            [[ -f "$f" ]] || continue
            has_tasks=true
            local s
            s=$(jq -r '.status // "pending"' "$f")
            if [[ "$s" == "$status" ]]; then
                tasks_of_status+=("$f")
            fi
        done

        if (( ${#tasks_of_status[@]} > 0 )); then
            local status_label
            case "$status" in
                completed)   status_label="Completed" ;;
                in_progress) status_label="In Progress" ;;
                pending)     status_label="Pending" ;;
            esac

            echo "### ${status_label} (${#tasks_of_status[@]})"
            echo ""
            echo "| ID | Subject | Description |"
            echo "|----|---------|-------------|"

            for f in "${tasks_of_status[@]}"; do
                local tid subj desc
                tid=$(jq -r '.id' "$f")
                subj=$(jq -r '.subject // ""' "$f")
                desc=$(jq -r '.description // "" | .[0:100]' "$f")
                echo "| $tid | $subj | $desc |"
            done
            echo ""
        fi
    done

    if [[ "$has_tasks" == false ]]; then
        echo "*No tasks recorded for this session.*"
    fi
}

# --- Tool usage summary ---

tool_usage_summary() {
    local jsonl="$1"
    jq -r 'select(.type=="assistant") | .message.content[]? | select(.type=="tool_use") | .name' "$jsonl" 2>/dev/null | sort | uniq -c | sort -rn | while read -r count name; do
        echo "  - \`$name\`: $count calls"
    done
}

# --- Report generation ---

generate_report() {
    local sid="$1" jsonl="$2" output_file="$3"

    log "Parsing session: $sid"

    local meta stats model_stats
    meta=$(extract_metadata "$jsonl")
    stats=$(compute_token_stats "$jsonl")
    model_stats=$(compute_model_breakdown "$jsonl")

    local first_ts last_ts duration_secs duration_fmt
    first_ts=$(echo "$meta" | jq -r '.firstTimestamp')
    last_ts=$(echo "$meta" | jq -r '.lastTimestamp')
    local epoch_start epoch_end
    epoch_start=$(ts_to_epoch "$first_ts")
    epoch_end=$(ts_to_epoch "$last_ts")
    duration_secs=$((epoch_end - epoch_start))
    duration_fmt=$(format_duration_secs "$duration_secs")

    local start_fmt end_fmt
    start_fmt=$(format_timestamp "$first_ts")
    end_fmt=$(format_timestamp "$last_ts")

    local total_in total_out total_cr total_cw grand_total
    total_in=$(echo "$stats" | jq '.input_tokens')
    total_out=$(echo "$stats" | jq '.output_tokens')
    total_cr=$(echo "$stats" | jq '.cache_read')
    total_cw=$(echo "$stats" | jq '.cache_create')
    grand_total=$((total_in + total_out + total_cr + total_cw))

    # Estimate total cost from model breakdown
    local total_cost=0
    while IFS= read -r model_line; do
        local m mi mo mcr mcw mc
        m=$(echo "$model_line" | jq -r '.model')
        mi=$(echo "$model_line" | jq '.input')
        mo=$(echo "$model_line" | jq '.output')
        mcr=$(echo "$model_line" | jq '.cache_read')
        mcw=$(echo "$model_line" | jq '.cache_create')
        mc=$(calc_cost "$m" "$mi" "$mo" "$mcr" "$mcw")
        total_cost=$(awk "BEGIN { printf \"%.4f\", $total_cost + $mc }")
    done < <(echo "$model_stats" | jq -c '.[]')

    {
        echo "# Session Export Report"
        echo ""
        echo "> Generated: $(date '+%Y-%m-%d %H:%M:%S') | Script: v${SCRIPT_VERSION}"
        echo ""
        echo "---"
        echo ""

        # --- Metadata ---
        echo "## Session Metadata"
        echo ""
        echo "| Field | Value |"
        echo "|-------|-------|"
        echo "| Session ID | \`$(echo "$meta" | jq -r '.sessionId')\` |"
        local slug
        slug=$(echo "$meta" | jq -r '.slug // ""')
        [[ -n "$slug" && "$slug" != "null" ]] && echo "| Session Name | $slug |"
        echo "| Started | $start_fmt |"
        echo "| Ended | $end_fmt |"
        echo "| Duration | $duration_fmt |"
        echo "| Model(s) | $(echo "$meta" | jq -r '.models | join(", ")') |"
        echo "| Claude Code Version | $(echo "$meta" | jq -r '.version') |"
        echo "| Working Directory | \`$(echo "$meta" | jq -r '.cwd')\` |"
        echo "| Git Branch | $(echo "$meta" | jq -r '.gitBranch') |"
        echo "| Turns | $(echo "$meta" | jq '.turnCount') |"
        echo "| Messages | $(echo "$meta" | jq -r '.messageCounts | "\(.user) user, \(.assistant) assistant (\(.total) total)"') |"
        echo ""

        # --- Token stats ---
        echo "## Token Statistics"
        echo ""
        echo "### Totals"
        echo ""
        echo "| Metric | Tokens |"
        echo "|--------|--------|"
        echo "| Input Tokens | $(printf "%'d" "$total_in") |"
        echo "| Output Tokens | $(printf "%'d" "$total_out") |"
        echo "| Cache Read Tokens | $(printf "%'d" "$total_cr") |"
        echo "| Cache Creation Tokens | $(printf "%'d" "$total_cw") |"
        echo "| **Total Tokens** | **$(printf "%'d" "$grand_total")** |"
        echo "| **Estimated Cost** | **\$${total_cost}** |"
        echo ""

        echo "### By Model"
        echo ""
        echo "| Model | Input | Output | Cache Read | Cache Write | Calls | Est. Cost |"
        echo "|-------|-------|--------|------------|-------------|-------|-----------|"
        echo "$model_stats" | jq -c '.[]' | while IFS= read -r ml; do
            local mn mi mo mcr mcw mcnt mc
            mn=$(echo "$ml" | jq -r '.model')
            mi=$(echo "$ml" | jq '.input')
            mo=$(echo "$ml" | jq '.output')
            mcr=$(echo "$ml" | jq '.cache_read')
            mcw=$(echo "$ml" | jq '.cache_create')
            mcnt=$(echo "$ml" | jq '.count')
            mc=$(calc_cost "$mn" "$mi" "$mo" "$mcr" "$mcw")
            printf "| %s | %'d | %'d | %'d | %'d | %d | \$%s |\n" "$mn" "$mi" "$mo" "$mcr" "$mcw" "$mcnt" "$mc"
        done
        echo ""

        # --- Per-turn stats ---
        echo "### Per-Turn Breakdown"
        echo ""
        echo "| Turn | Duration | Messages |"
        echo "|------|----------|----------|"
        local tn=0
        compute_turn_stats "$jsonl" | while IFS= read -r tl; do
            tn=$((tn + 1))
            local td tm
            td=$(echo "$tl" | jq '.durationMs')
            tm=$(echo "$tl" | jq '.messageCount')
            printf "| %d | %s | %d |\n" "$tn" "$(format_duration "$td")" "$tm"
        done
        echo ""

        # --- Conversation ---
        if [[ "$SUMMARY_ONLY" == false ]]; then
            echo "---"
            echo ""
            echo "## Conversation Timeline"
            echo ""
            extract_conversation_md "$jsonl"
            echo ""

            # --- Agents ---
            if [[ "$INCLUDE_AGENTS" == true ]]; then
                echo "---"
                echo ""
                echo "## Background Agents"
                echo ""
                parse_subagents_md "$jsonl"
                echo ""
            fi

            # --- Tasks ---
            echo "---"
            echo ""
            echo "## Tasks"
            echo ""
            parse_tasks_md "$sid"
            echo ""
        fi

        # --- Summary ---
        echo "---"
        echo ""
        echo "## Summary"
        echo ""
        echo "- **Session**: \`$sid\` ($duration_fmt)"
        echo "- **Messages**: $(echo "$meta" | jq -r '.messageCounts | "\(.user) user, \(.assistant) assistant"')"
        echo "- **Total Tokens**: $(printf "%'d" "$grand_total") (est. \$${total_cost})"
        echo "- **Tools Used**:"
        tool_usage_summary "$jsonl"

        local agent_count=0
        local session_dir="${jsonl%.jsonl}"
        if [[ -d "$session_dir/subagents" ]]; then
            agent_count=$(ls "$session_dir"/subagents/agent-*.meta.json 2>/dev/null | wc -l)
        fi
        echo "- **Agents Spawned**: $agent_count"

    } > "$output_file"

    log "Report saved: $output_file ($(wc -c < "$output_file") bytes)"
}

# --- Merge report ---

generate_merge_report() {
    local output_file="$1"
    shift
    local sids=("$@")

    log "Generating merged report for ${#sids[@]} sessions"

    local all_stats=()
    local grand_in=0 grand_out=0 grand_cr=0 grand_cw=0

    {
        echo "# Merged Session Export Report"
        echo ""
        echo "> Generated: $(date '+%Y-%m-%d %H:%M:%S') | Script: v${SCRIPT_VERSION}"
        echo "> Sessions: ${#sids[@]}"
        echo ""
        echo "---"
        echo ""

        echo "## Sessions Overview"
        echo ""
        echo "| # | Session ID | Started | Duration | Messages | Tokens | Cost |"
        echo "|---|-----------|---------|----------|----------|--------|------|"

        local idx=0
        for sid in "${sids[@]}"; do
            idx=$((idx + 1))
            local jsonl
            jsonl=$(find_session_jsonl "$sid")
            if [[ -z "$jsonl" ]]; then
                warn "Session $sid not found, skipping"
                continue
            fi

            local meta stats
            meta=$(extract_metadata "$jsonl")
            stats=$(compute_token_stats "$jsonl")

            local ft lt dur si so scr scw st
            ft=$(echo "$meta" | jq -r '.firstTimestamp')
            lt=$(echo "$meta" | jq -r '.lastTimestamp')
            local eft elt
            eft=$(ts_to_epoch "$ft")
            elt=$(ts_to_epoch "$lt")
            dur=$(format_duration_secs $((elt - eft)))
            si=$(echo "$stats" | jq '.input_tokens')
            so=$(echo "$stats" | jq '.output_tokens')
            scr=$(echo "$stats" | jq '.cache_read')
            scw=$(echo "$stats" | jq '.cache_create')
            st=$((si + so + scr + scw))

            grand_in=$((grand_in + si))
            grand_out=$((grand_out + so))
            grand_cr=$((grand_cr + scr))
            grand_cw=$((grand_cw + scw))

            local start_fmt
            start_fmt=$(format_timestamp "$ft")
            local msgs
            msgs=$(echo "$meta" | jq '.messageCounts.total')

            printf "| %d | \`%s\` | %s | %s | %d | %'d | - |\n" "$idx" "$sid" "$start_fmt" "$dur" "$msgs" "$st"
        done

        local grand_total=$((grand_in + grand_out + grand_cr + grand_cw))
        echo ""
        echo "### Aggregate Tokens"
        echo ""
        echo "| Metric | Tokens |"
        echo "|--------|--------|"
        echo "| Input | $(printf "%'d" $grand_in) |"
        echo "| Output | $(printf "%'d" $grand_out) |"
        echo "| Cache Read | $(printf "%'d" $grand_cr) |"
        echo "| Cache Create | $(printf "%'d" $grand_cw) |"
        echo "| **Total** | **$(printf "%'d" $grand_total)** |"
        echo ""

        # Individual session details
        if [[ "$SUMMARY_ONLY" == false ]]; then
            for sid in "${sids[@]}"; do
                local jsonl
                jsonl=$(find_session_jsonl "$sid")
                [[ -z "$jsonl" ]] && continue

                echo "---"
                echo ""
                echo "## Session: \`$sid\`"
                echo ""
                extract_conversation_md "$jsonl"
                echo ""

                if [[ "$INCLUDE_AGENTS" == true ]]; then
                    echo "### Agents"
                    echo ""
                    parse_subagents_md "$jsonl"
                    echo ""
                fi
            done
        fi

    } > "$output_file"

    log "Merged report saved: $output_file ($(wc -c < "$output_file") bytes)"
}

# --- JSON stats output ---

generate_json_stats() {
    local sid="$1" jsonl="$2"
    local meta stats model_stats
    meta=$(extract_metadata "$jsonl")
    stats=$(compute_token_stats "$jsonl")
    model_stats=$(compute_model_breakdown "$jsonl")

    jq -n \
        --argjson meta "$meta" \
        --argjson stats "$stats" \
        --argjson models "$model_stats" \
        '{metadata: $meta, tokenStats: $stats, modelBreakdown: $models}'
}

# --- Main ---

main() {
    parse_args "$@"

    # Check jq
    if ! command -v jq &>/dev/null; then
        err "jq is required but not installed."
        err "Install: apt-get install jq / brew install jq"
        exit 1
    fi

    # List mode
    if [[ "$MODE" == "list" ]]; then
        list_sessions
        exit 0
    fi

    # Determine session IDs
    if [[ "$MODE" == "current" ]]; then
        local current_sid
        current_sid=$(find_current_session)
        SESSION_IDS=("$current_sid")
    elif [[ "$MODE" == "all" ]]; then
        mapfile -t SESSION_IDS < <(find_all_sessions | while read -r f; do basename "$f" .jsonl; done)
    elif [[ "$MODE" == "auto" ]]; then
        local latest_sid
        latest_sid=$(find_latest_session)
        if [[ -z "$latest_sid" ]]; then
            err "No sessions found in $CONFIG_DIR/projects/"
            exit 1
        fi
        SESSION_IDS=("$latest_sid")
    fi

    # Resolve operator names to session IDs
    if (( ${#OP_NAMES[@]} > 0 )); then
        for op in "${OP_NAMES[@]}"; do
            log "Searching sessions for operator: $op"
            local found_sids
            found_sids=$(find_sessions_for_op "$op")
            if [[ -z "$found_sids" ]]; then
                warn "No sessions found for operator: $op"
            else
                while IFS= read -r sid; do
                    # Deduplicate
                    local dup=false
                    for existing in "${SESSION_IDS[@]}"; do
                        if [[ "$existing" == "$sid" ]]; then dup=true; break; fi
                    done
                    if [[ "$dup" == false ]]; then
                        SESSION_IDS+=("$sid")
                        log "  Found session: $sid"
                    fi
                done <<< "$found_sids"
            fi
        done
    fi

    if (( ${#SESSION_IDS[@]} == 0 )); then
        err "No sessions specified or found."
        echo ""
        list_sessions
        exit 1
    fi

    mkdir -p "$OUTPUT_DIR"

    if [[ "$MERGE" == true ]] && (( ${#SESSION_IDS[@]} > 1 )); then
        local merge_file="$OUTPUT_DIR/merged-$(date '+%Y%m%d-%H%M%S').md"
        generate_merge_report "$merge_file" "${SESSION_IDS[@]}"
    else
        for sid in "${SESSION_IDS[@]}"; do
            local jsonl
            jsonl=$(find_session_jsonl "$sid")
            if [[ -z "$jsonl" ]]; then
                warn "Session $sid not found, skipping"
                continue
            fi

            if [[ "$JSON_OUTPUT" == true ]]; then
                local json_file="$OUTPUT_DIR/${sid}.json"
                generate_json_stats "$sid" "$jsonl" > "$json_file"
                log "JSON stats saved: $json_file"
            else
                local md_file="$OUTPUT_DIR/${sid}.md"
                generate_report "$sid" "$jsonl" "$md_file"
            fi
        done
    fi

    log "Done!"
}

main "$@"
