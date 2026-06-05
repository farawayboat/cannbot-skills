#!/bin/bash
# ----------------------------------------------------------------------------
# probe3_non_aligned: Non-aligned tail block verification
# Shape: M=100, K=100, N=100, transA=false, transB=true
# Verifies Tiling engine tail block splitting + Slice auto-clipping + non-aligned shape precision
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

# Default: non-aligned shape for tail block testing
M="${1:-100}"
K="${2:-100}"
N="${3:-100}"
TRANS_A="${4:-false}"
TRANS_B="${5:-true}"

die() { echo "ERROR: $*" >&2; exit 1; }

echo "=== [1/4] Setting CANN environment ==="
source /home/y00949561/Ascend/cann/set_env.sh || die "set_env.sh failed"

if [ "${SKIP_BUILD}" -eq 1 ]; then
    [ -f "build/${OP_NAME}" ] || die "--skip-build specified but build/${OP_NAME} not found"
    echo "=== [2/4] Skipping build (reusing existing artifact) ==="
else
    echo "=== [2/4] Building ==="
    mkdir -p build
    cmake -S "${SCRIPT_DIR}" -B "${SCRIPT_DIR}/build" || die "cmake configuration failed"
    cmake --build "${SCRIPT_DIR}/build" --parallel "$(nproc 2>/dev/null || echo 4)" || die "Build failed"
fi

echo "=== [3/4] Generating test data (M=${M} K=${K} N=${N} transB=${TRANS_B}) ==="
cd build
python3 ../scripts/gen_data.py "${M}" "${K}" "${N}" "${TRANS_A}" "${TRANS_B}" || die "gen_data.py failed"

echo "=== [4/4] Running Kernel ==="
rm -f output/output.bin
"./${OP_NAME}" "${M}" "${K}" "${N}" "${TRANS_A}" "${TRANS_B}" || die "Kernel execution failed (exit $?)"
[ -f output/output.bin ] || die "output/output.bin not found after kernel execution"

echo "=== Precision verification (MERE < 0.00781, MARE < 0.0781) ==="
python3 ../scripts/verify_result.py "${M}" "${N}" || die "Precision verification failed"

echo "=== Probe3 Complete ==="
exit 0