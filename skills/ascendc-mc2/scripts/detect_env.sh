#!/bin/bash
# ops-transformer 构建环境探测脚本
# 输出结构化 JSON，供 skill/subagent 消费
# 默认 SoC: ascend950

set -euo pipefail

DEFAULT_SOC="ascend950"

json_escape() {
    local s="$1"
    s="${s//\\/\\\\}"
    s="${s//\"/\\\"}"
    s="${s//$'\n'/\\n}"
    s="${s//$'\r'/\\r}"
    s="${s//$'\t'/\\t}"
    echo "$s"
}

join_array() {
    local IFS=','
    echo "[$*]"
}

detect_soc_from_npu_smi() {
    if ! command -v npu-smi &>/dev/null; then
        return 1
    fi

    local info
    info=$(npu-smi info 2>/dev/null || true)
    if [ -z "$info" ]; then
        return 1
    fi

    if echo "$info" | grep -qi "Ascend 910B\|Atlas A2\|ascend910b"; then
        echo "ascend910b"
    elif echo "$info" | grep -qi "Ascend 910.*93\|Atlas A3.*93\|ascend910_93"; then
        echo "ascend910_93"
    elif echo "$info" | grep -qi "Ascend 950\|ascend950\|950PR\|950DT"; then
        echo "ascend950"
    else
        return 1
    fi
}

detect_npu_count() {
    if ! command -v npu-smi &>/dev/null; then
        echo 1
        return 0
    fi

    local info
    info=$(npu-smi info 2>/dev/null || true)
    if [ -z "$info" ]; then
        echo 1
        return 0
    fi

    local count
    count=$(echo "$info" | grep -cE "NPU\s+[0-9]+" || true)
    if [ "$count" -gt 0 ] 2>/dev/null; then
        echo "$count"
    else
        echo 1
    fi
    return 0
}

detect_soc() {
    local soc
    soc=$(detect_soc_from_npu_smi) && echo "$soc" && return 0

    if [ -n "${ASCEND_HOME_PATH:-}" ]; then
        if echo "$ASCEND_HOME_PATH" | grep -qi "910b"; then
            echo "ascend910b" && return 0
        elif echo "$ASCEND_HOME_PATH" | grep -qi "910_93\|910-93"; then
            echo "ascend910_93" && return 0
        fi
    fi

    echo "$DEFAULT_SOC"
    return 0
}

find_set_env() {
    local candidates=(
        "/usr/local/Ascend/cann/set_env.sh"
        "$HOME/Ascend/cann/set_env.sh"
    )

    if [ -n "${ASCEND_HOME_PATH:-}" ] && [ -f "$ASCEND_HOME_PATH/set_env.sh" ]; then
        echo "$ASCEND_HOME_PATH/set_env.sh"
        return 0
    fi

    for p in "${candidates[@]}"; do
        if [ -f "$p" ]; then
            echo "$p"
            return 0
        fi
    done

    return 1
}

collect_vendors() {
    local opp_path="${1:-}"

    if [ -z "$opp_path" ] || [ ! -d "$opp_path/vendors" ]; then
        echo "[]"
        return 0
    fi

    local entries=()
    for d in "$opp_path"/vendors/*/; do
        [ -d "$d" ] || continue
        local name
        name=$(basename "$d")
        entries+=("\"$(json_escape "$name")\"")
    done

    if [ ${#entries[@]} -eq 0 ]; then
        echo "[]"
        return 0
    fi

    join_array "${entries[@]}"
}

main() {
    local err_items=()
    local warn_items=()

    local ascend_home_path="${ASCEND_HOME_PATH:-}"
    local set_env_path=""
    local set_env_found=false
    local env_ok=true

    if [ -n "$ascend_home_path" ]; then
        if [ -f "$ascend_home_path/set_env.sh" ]; then
            set_env_path="$ascend_home_path/set_env.sh"
            set_env_found=true
        fi
    else
        err_items+=("\"ASCEND_HOME_PATH not set\"")
        env_ok=false
    fi

    if [ "$set_env_found" = false ]; then
        if set_env_path=$(find_set_env) 2>/dev/null; then
            set_env_found=true
        else
            set_env_path=""
            if [ "$env_ok" = true ]; then
                err_items+=("\"set_env.sh not found\"")
                env_ok=false
            fi
        fi
    fi

    local opp_path="${ASCEND_OPP_PATH:-}"
    if [ -z "$opp_path" ] && [ -n "$ascend_home_path" ]; then
        opp_path="$ascend_home_path/opp"
    fi

    local soc_version
    soc_version=$(detect_soc)
    local soc_source
    if [ "$soc_version" = "$DEFAULT_SOC" ] && ! command -v npu-smi &>/dev/null; then
        soc_source="default"
        warn_items+=("\"npu-smi not available, using default SoC: $DEFAULT_SOC\"")
    else
        soc_source="npu-smi"
    fi

    local vendor_name="custom"
    local vendor_transformer="${vendor_name}_transformer"

    local ld_library_configured=false
    if [ -n "$ascend_home_path" ] && [ -d "$ascend_home_path/opp/vendors/$vendor_transformer/op_api/lib" ]; then
        if echo "${LD_LIBRARY_PATH:-}" | grep -q "vendors/$vendor_transformer"; then
            ld_library_configured=true
        else
            warn_items+=("\"LD_LIBRARY_PATH missing vendors/$vendor_transformer/op_api/lib\"")
        fi
    fi

    local npu_count
    npu_count=$(detect_npu_count)

    local vendors
    vendors=$(collect_vendors "$opp_path")

    local errors_json
    if [ ${#err_items[@]} -eq 0 ]; then
        errors_json="[]"
    else
        errors_json=$(join_array "${err_items[@]}")
    fi

    local warnings_json
    if [ ${#warn_items[@]} -eq 0 ]; then
        warnings_json="[]"
    else
        warnings_json=$(join_array "${warn_items[@]}")
    fi

    cat <<EOF
{
  "ascend_home_path": "$(json_escape "${ascend_home_path}")",
  "set_env_path": "$(json_escape "${set_env_path}")",
  "soc_version": "$(json_escape "${soc_version}")",
  "soc_source": "$(json_escape "${soc_source}")",
  "opp_path": "$(json_escape "${opp_path}")",
  "vendors": ${vendors},
  "vendor_name": "$(json_escape "${vendor_name}")",
  "vendor_transformer": "$(json_escape "${vendor_transformer}")",
  "ld_library_configured": ${ld_library_configured},
  "npu_count": ${npu_count},
  "env_ok": ${env_ok},
  "errors": ${errors_json},
  "warnings": ${warnings_json}
}
EOF
}

main
