#!/bin/bash
# ----------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# Build + generate data + run + verify for matmul A-full-load direct-invoke sample.
#
# Usage:
#   bash run.sh                      # 默认 M=128 K=256 N=4096, transA=transB=false
#   bash run.sh M K N                # 指定 shape（保持 transA=transB=false）
#   bash run.sh M K N TA TB          # 仅 false/false 合法；其它组合 host 会直接 throw
#   bash run.sh --skip-build ...     # 复用已有编译产物（代码审查阶段使用）
# ----------------------------------------------------------------------------
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

# [MODIFY N1] 替换为实际的算子二进制名称（与 CMake 目标、launcher 函数名三处保持一致）
OP_NAME="matmul_a_full_load"

SKIP_BUILD=0
if [ "${1:-}" == "--skip-build" ]; then
    SKIP_BUILD=1
    shift
fi

# 默认形状 —— A 全载典型场景：small M·K + 大 N（M·K·2 = 64KB ≤ ~256KB L1 预算）
M="${1:-128}"
K="${2:-256}"
N="${3:-4096}"
TRANS_A="${4:-false}"
TRANS_B="${5:-false}"

die() { echo "ERROR: $*" >&2; exit 1; }

echo "=== [1/4] 设置 CANN 环境 ==="
[ -n "${ASCEND_HOME_PATH:-}" ] || die "ASCEND_HOME_PATH 未设置，请先配置 CANN 环境"
source "${ASCEND_HOME_PATH}/set_env.sh" || die "set_env.sh 执行失败"

if [ "${SKIP_BUILD}" -eq 1 ]; then
    [ -f "build/${OP_NAME}" ] || die "--skip-build 指定但 build/${OP_NAME} 不存在"
    echo "=== [2/4] 跳过编译（复用已有产物）==="
else
    echo "=== [2/4] 编译 ==="
    mkdir -p build
    cmake -S "${SCRIPT_DIR}" -B "${SCRIPT_DIR}/build" || die "cmake 配置失败"
    cmake --build "${SCRIPT_DIR}/build" --parallel "$(nproc 2>/dev/null || echo 4)" || die "编译失败"
fi

echo "=== [3/4] 生成测试数据 (M=${M} K=${K} N=${N} transA=${TRANS_A} transB=${TRANS_B}) ==="
cd build
python3 ../scripts/gen_data.py "${M}" "${K}" "${N}" "${TRANS_A}" "${TRANS_B}" || die "gen_data.py 执行失败"

echo "=== [4/4] 运行 Kernel ==="
rm -f output/output.bin
"./${OP_NAME}" "${M}" "${K}" "${N}" "${TRANS_A}" "${TRANS_B}" || die "Kernel 运行失败 (exit $?)"
[ -f output/output.bin ] || die "Kernel 运行后 output/output.bin 不存在"

echo "=== 精度验证 ==="
python3 ../scripts/verify_result.py "${M}" "${N}" || die "精度验证失败"

echo "=== 完成 ==="
exit 0
