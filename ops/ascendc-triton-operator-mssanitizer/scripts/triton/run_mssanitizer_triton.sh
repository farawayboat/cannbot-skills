#!/bin/bash
# ============================================================================
# mssanitizer 内存检测主脚本 — Triton 算子专用
#
# 使用方法:
#   bash run_mssanitizer_triton.sh <triton_test_script.py> [cann_root] [--kernel-name <name>]
#
# 参数:
#   $1 — Triton 算子测试脚本路径（必须），如 vector_add_test.py
#   $2 — CANN 安装根路径（可选），默认取 ASCEND_HOME_PATH
#   --kernel-name <name> — 只检测指定 kernel（可选，推荐）
#
# 本脚本会:
#   1. 锁定 CANN 环境，避免多版本污染
#   2. 关闭 PyTorch 内存池（消除内存检测干扰）
#   3. 定位 mssanitizer 工具
#   4. 依次执行 memcheck(device-heap) → racecheck → initcheck → synccheck
#   5. 生成汇总报告（含日志解析）
# ============================================================================

set -euo pipefail

# ── 参数解析 ────────────────────────────────────────────────────────────────
TEST_SCRIPT="${1:?用法: bash run_mssanitizer_triton.sh <triton_test_script.py> [cann_root] [--kernel-name <name>]}"
TEST_SCRIPT="$(cd "$(dirname "$TEST_SCRIPT")" && pwd)/$(basename "$TEST_SCRIPT")"

shift
CANN_ROOT=""
KERNEL_NAME=""

while [ $# -gt 0 ]; do
    case "$1" in
        --kernel-name)
            KERNEL_NAME="${2:?--kernel-name 需要指定 kernel 名称}"
            shift 2
            ;;
        *)
            if [ -z "$CANN_ROOT" ]; then
                CANN_ROOT="$1"
            else
                echo "错误: 未知参数 $1"
                exit 1
            fi
            shift
            ;;
    esac
done

if [ -z "$CANN_ROOT" ]; then
    CANN_ROOT="${ASCEND_HOME_PATH:-}"
fi
if [ -z "$CANN_ROOT" ]; then
    echo "错误: 请通过第二个参数或 ASCEND_HOME_PATH 指定 CANN 安装根路径"
    exit 1
fi

KERNEL_ARGS=()
if [ -n "$KERNEL_NAME" ]; then
    KERNEL_ARGS=(--kernel-name "$KERNEL_NAME")
fi

# ── 锁定 CANN 环境 ─────────────────────────────────────────────────────────
export ASCEND_HOME_PATH="$CANN_ROOT"
export ASCEND_AICPU_PATH="$CANN_ROOT"
export LD_LIBRARY_PATH="${CANN_ROOT}/lib64:${CANN_ROOT}/lib64/plugin/opskernel:${CANN_ROOT}/lib64/plugin/nnengine:${LD_LIBRARY_PATH:-}"

# ── Triton 算子检测特有设置 ─────────────────────────────────────────────────
# 关闭 PyTorch 内存池，消除内存检测干扰
export PYTORCH_NO_NPU_MEMORY_CACHING=1
# 强制 Triton JIT 重编译，避免缓存算子影响检测结果
export TRITON_ALWAYS_COMPILE=1
# 启用全量检测
export TRITON_ENABLE_SANITIZER=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$TEST_SCRIPT")"
LOG_DIR="${PROJECT_DIR}/mssanitizer_logs"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
PARSE_TOOL="${SCRIPT_DIR}/parse_mssanitizer_log.py"

echo "========================================"
echo "mssanitizer 内存检测 (Triton 算子)"
echo "========================================"
echo "CANN 根路径:   ${CANN_ROOT}"
echo "测试脚本:      ${TEST_SCRIPT}"
echo "项目目录:      ${PROJECT_DIR}"
echo "日志目录:      ${LOG_DIR}"
echo "时间戳:        ${TIMESTAMP}"
if [ -n "$KERNEL_NAME" ]; then
    echo "指定 kernel:   ${KERNEL_NAME}"
fi
echo "内存池已关闭:  PYTORCH_NO_NPU_MEMORY_CACHING=1"
echo "强制重编译:    TRITON_ALWAYS_COMPILE=1"
echo "全量检测:      TRITON_ENABLE_SANITIZER=1"
echo ""

# ── 定位 mssanitizer ───────────────────────────────────────────────────────
MSSANITIZER_PATH="${CANN_ROOT}/tools/mssanitizer/bin/mssanitizer"
if [ ! -x "$MSSANITIZER_PATH" ]; then
    MSSANITIZER_PATH=$(find "$CANN_ROOT" -name mssanitizer -type f 2>/dev/null | head -1)
fi
if [ -z "$MSSANITIZER_PATH" ]; then
    echo "错误: 未找到 mssanitizer (CANN_ROOT=$CANN_ROOT)"
    exit 1
fi
echo "使用 mssanitizer: ${MSSANITIZER_PATH}"
mkdir -p "${LOG_DIR}"

# ── 通用执行函数 ───────────────────────────────────────────────────────────
# 追踪每个检测项是否执行成功
declare -A CHECK_EXIT_CODES

run_check() {
    local label="$1"; shift
    local log_file="${LOG_DIR}/${label}_${TIMESTAMP}.log"

    echo "========================================"
    echo ">>> ${label}"
    echo "========================================"

    local exit_code=0
    "$MSSANITIZER_PATH" "$@" \
        --log-file="${log_file}" \
        -- python3 "${TEST_SCRIPT}" || exit_code=$?

    CHECK_EXIT_CODES["${label}"]="${exit_code}"
    if [ "${exit_code}" -ne 0 ]; then
        echo "⚠️ ${label} 退出码: ${exit_code}（程序可能崩溃，检测结果可能不完整）"
    else
        echo "${label} 完成. 日志: ${log_file}"
    fi
    echo ""
}

# ── 1. memcheck — device-heap ──────────────────────────────────────────────
run_check "memcheck_device" -t memcheck --leak-check=yes --check-device-heap=yes "${KERNEL_ARGS[@]}"

# ── 2. racecheck ──────────────────────────────────────────────────────────
run_check "racecheck" -t racecheck "${KERNEL_ARGS[@]}"

# ── 3. initcheck ──────────────────────────────────────────────────────────
run_check "initcheck" -t initcheck "${KERNEL_ARGS[@]}"

# ── 4. synccheck ──────────────────────────────────────────────────────────
run_check "synccheck" -t synccheck "${KERNEL_ARGS[@]}"

# ── 5. 生成汇总报告（含解析） ──────────────────────────────────────────────
echo "========================================"
echo ">>> 生成汇总报告"
echo "========================================"

SUMMARY_FILE="${LOG_DIR}/mssanitizer_summary_${TIMESTAMP}.md"
{
    echo "# mssanitizer 内存检测汇总报告 (Triton 算子)"
    echo ""
    echo "**生成时间**: $(date)"
    echo "**CANN 路径**: ${CANN_ROOT}"
    echo "**测试脚本**: ${TEST_SCRIPT}"
    if [ -n "$KERNEL_NAME" ]; then
        echo "**指定 kernel**: ${KERNEL_NAME}"
    fi
    echo "**内存池状态**: 已关闭 (PYTORCH_NO_NPU_MEMORY_CACHING=1)"
    echo "**重编译**: 已启用 (TRITON_ALWAYS_COMPILE=1)"
    echo "**全量检测**: 已启用 (TRITON_ENABLE_SANITIZER=1)"
    echo ""

    echo "## 检测工具执行结果总览"
    echo ""
    echo "| 检测工具 | 错误数 | 执行状态 | 状态 |"
    echo "|---------|--------|---------|------|"

    total_errors=0
    has_crash=false
    for check_type in memcheck_device racecheck initcheck synccheck; do
        log_file="${LOG_DIR}/${check_type}_${TIMESTAMP}.log"
        if [ -f "${log_file}" ]; then
            error_count=$(grep -c "ERROR" "${log_file}" 2>/dev/null | head -1 || echo "0")
            error_count=$(echo "${error_count}" | grep -o '[0-9]*' | head -1)
            error_count=${error_count:-0}
        else
            error_count=0
        fi
        total_errors=$((total_errors + error_count))

        exit_code="${CHECK_EXIT_CODES[${check_type}]:-0}"
        if [ "${exit_code}" -ne 0 ]; then
            exec_status="⚠️ 异常退出(${exit_code})"
            has_crash=true
        else
            exec_status="正常完成"
        fi

        if [ "${error_count}" -eq 0 ]; then
            status="🟢 通过"
        elif [ "${error_count}" -lt 3 ]; then
            status="🟡 中等"
        else
            status="🔴 严重"
        fi
        echo "| **${check_type}** | ${error_count} | ${exec_status} | ${status} |"
    done

    echo ""
    if [ "${has_crash}" = true ]; then
        echo "**整体评级**: ⚠️ **结果不完整** — 被测程序在检测过程中崩溃，结果可能不准确。应先修复导致崩溃的问题，再重新执行检测。"
    elif [ "${total_errors}" -eq 0 ]; then
        echo "**整体评级**: 🟢 **良好 (GOOD)** — 未检测到内存错误"
    elif [ "${total_errors}" -lt 5 ]; then
        echo "**整体评级**: 🟡 **中等 (MODERATE)** — 检测到 ${total_errors} 个内存问题"
    else
        echo "**整体评级**: 🔴 **严重 (CRITICAL)** — 检测到 ${total_errors} 个内存问题"
    fi
    echo ""
    echo "---"
    echo ""

    for check_type in memcheck_device racecheck initcheck synccheck; do
        log_file="${LOG_DIR}/${check_type}_${TIMESTAMP}.log"

        echo "## ${check_type}"
        echo ""

        if [ ! -f "${log_file}" ]; then
            echo "日志文件不存在，跳过。"
            echo ""
            echo "---"
            echo ""
            continue
        fi

        error_count=$(grep -c "ERROR" "${log_file}" 2>/dev/null | head -1 || echo "0")
        error_count=$(echo "${error_count}" | grep -o '[0-9]*' | head -1)
        error_count=${error_count:-0}

        echo "- 检测到错误数: ${error_count}"
        echo ""

        if [ -s "${log_file}" ] && [ -f "${PARSE_TOOL}" ]; then
            echo "### 解析报告"
            echo ""
            python3 "${PARSE_TOOL}" "${log_file}" --no-title --heading-offset 2 || true
            echo ""
        fi

        if [ -s "${log_file}" ]; then
            echo "### 原始日志"
            echo ""
            echo '```'
            cat "${log_file}"
            echo '```'
            echo ""
        elif [ "${error_count}" -eq 0 ]; then
            echo "日志为空，未检测到问题。"
            echo ""
        fi

        echo "---"
        echo ""
    done

    echo "## 检测输出文件清单"
    echo ""
    echo "所有检测日志和报告保存在 \`${LOG_DIR}\` 目录下："
    echo ""
    echo "| 文件 | 说明 |"
    echo "|------|------|"
    for f in "${LOG_DIR}"/*_${TIMESTAMP}.*; do
        fname=$(basename "${f}")
        case "${fname}" in
            *summary*)  desc="汇总报告（本文件）" ;;
            *.log)       desc="原始日志" ;;
            *)           desc="其他" ;;
        esac
        echo "| \`${fname}\` | ${desc} |"
    done
} > "${SUMMARY_FILE}"

echo "汇总报告: ${SUMMARY_FILE}"

echo ""
echo "========================================"
echo "所有 mssanitizer 检测完成!"
echo "========================================"
ls -la "${LOG_DIR}"/*_${TIMESTAMP}.*
