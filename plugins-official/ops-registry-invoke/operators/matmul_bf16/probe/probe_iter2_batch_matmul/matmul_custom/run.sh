#!/bin/bash
# ----------------------------------------------------------------------------
# Build + generate data + run + verify for BMM (Batch MatMul) probe.
#
# Usage:
#   bash run.sh                      # 默认 M=32 K=64 N=32 batch=8 transB=true
#   bash run.sh M K N batch          # 指定 shape + batch
#   bash run.sh M K N batch TA TB    # 指定 shape + batch + transA/transB
#   bash run.sh --skip-build ...     # 复用已有编译产物
# ----------------------------------------------------------------------------
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

OP_NAME="matmul_custom"

SKIP_BUILD=0
if [ "${1:-}" == "--skip-build" ]; then
    SKIP_BUILD=1
    shift
fi

# 默认 BMM shape: [8, 32, 64] x [8, 64, 32] -> [8, 32, 32]
M="${1:-32}"
K="${2:-64}"
N="${3:-32}"
BATCH="${4:-8}"
TRANS_A="${5:-false}"
TRANS_B="${6:-true}"

die() { echo "ERROR: $*" >&2; exit 1; }

echo "=== [1/4] 设置 CANN 环境 ==="
if [ -n "${ASCEND_HOME_PATH:-}" ]; then
    source "${ASCEND_HOME_PATH}/set_env.sh" || die "set_env.sh 执行失败"
else
    # 尝试从已知路径加载
    source /home/y00949561/Ascend/cann/set_env.sh || die "CANN set_env.sh 执行失败"
fi

if [ "${SKIP_BUILD}" -eq 1 ]; then
    [ -f "build/${OP_NAME}" ] || die "--skip-build 指定但 build/${OP_NAME} 不存在"
    echo "=== [2/4] 跳过编译（复用已有产物）==="
else
    echo "=== [2/4] 编译 ==="
    mkdir -p build
    cmake -S "${SCRIPT_DIR}" -B "${SCRIPT_DIR}/build" || die "cmake 配置失败"
    cmake --build "${SCRIPT_DIR}/build" --parallel "$(nproc 2>/dev/null || echo 4)" || die "编译失败"
fi

echo "=== [3/4] 生成测试数据 (B=${BATCH} M=${M} K=${K} N=${N} transB=${TRANS_B}) ==="
cd build
python3 ../scripts/gen_data.py "${M}" "${K}" "${N}" "${BATCH}" "${TRANS_A}" "${TRANS_B}" || die "gen_data.py 执行失败"

echo "=== [4/4] 运行 Kernel ==="
rm -f output/output.bin
"./${OP_NAME}" "${M}" "${K}" "${N}" "${BATCH}" "${TRANS_A}" "${TRANS_B}" || die "Kernel 运行失败 (exit $?)"

# 验证 output.bin 存在且大小正确
OUTPUT_SIZE=$(stat -c%s output/output.bin 2>/dev/null || echo "0")
EXPECTED_SIZE=$((BATCH * M * N * 2))  # bf16 = 2 bytes per element
echo "  output.bin size: ${OUTPUT_SIZE} bytes (expected: ${EXPECTED_SIZE} bytes)"
[ -f output/output.bin ] || die "Kernel 运行后 output/output.bin 不存在"
[ "${OUTPUT_SIZE}" -eq "${EXPECTED_SIZE}" ] || die "output.bin 大小不匹配 (got=${OUTPUT_SIZE}, expected=${EXPECTED_SIZE})"

echo "=== 精度验证 ==="
python3 ../scripts/verify_result.py "${M}" "${N}" "${BATCH}" || die "精度验证失败"

echo "=== 完成 ==="
exit 0