#!/bin/bash
# ttk_run.sh — TTK 算子测试一键运行脚本（支持真机和仿真模式）
# 用法: bash ttk_run.sh --csv <file.csv> --mode <onboard|sim> [OPTIONS]
set -euo pipefail

TTK_DIR="{workspace_root}/opstest/tbetoolkits"
ASCEND_HOME="${ASCEND_HOME_PATH:-/home/developer/Ascend/cann-9.0.0}"

# Defaults
CSV_FILE=""
MODE="onboard"
MODEL=""
SHAPE="static"
TESTCASE=""
COMPILE_ONLY=false
EXTRA_ARGS=""

usage() {
    cat <<'EOF'
Usage: bash ttk_run.sh --csv <file.csv> [OPTIONS]

Required:
  --csv <file>          Test case CSV file path

Options:
  --mode MODE           Run mode: onboard (default) or sim
                        onboard: run on real NPU hardware
                        sim: run via ESL/CA simulator
  --model MODEL         Simulation model (only for --mode sim, default: 1982model)
                        Available: 1982model (Ascend910D1 ESL)
                                   1982model=pv (Ascend910D1 PV)
                                   1980model=ca (Ascend910A CA)
                                   1980model (Ascend910A PEM)
                                   1971model (Ascend910B2 ESL)
  --shape MODE          Shape mode: static, dynamic, both (default: static)
  --testcase NAME       Run specific testcase by name
  --compile-only        Compile only, skip execution
  --dump                Dump input/output data
  --extra "ARGS"        Additional TTK arguments (quoted string)
  --help                Show this help

Examples:
  # Onboard: run on real NPU (default)
  bash ttk_run.sh --csv add.csv

  # Onboard: dynamic + static shapes
  bash ttk_run.sh --csv add.csv --shape both

  # Simulation: Ascend910D1 ESL
  bash ttk_run.sh --csv add.csv --mode sim

  # Simulation: Ascend910A CA model
  bash ttk_run.sh --csv add.csv --mode sim --model 1980model=ca

  # Compile only
  bash ttk_run.sh --csv add.csv --compile-only
EOF
    exit 0
}

while [[ $# -gt 0 ]]; do
    case $1 in
        --csv) CSV_FILE="$2"; shift 2;;
        --mode) MODE="$2"; shift 2;;
        --model) MODEL="$2"; shift 2;;
        --shape) SHAPE="$2"; shift 2;;
        --testcase) TESTCASE="$2"; shift 2;;
        --compile-only) COMPILE_ONLY=true; shift;;
        --dump) EXTRA_ARGS="${EXTRA_ARGS} --dump"; shift;;
        --extra) EXTRA_ARGS="${EXTRA_ARGS} $2"; shift 2;;
        --help|-h) usage;;
        *) echo "[ERROR] Unknown option: $1"; usage;;
    esac
done

if [ -z "${CSV_FILE}" ]; then
    echo "[ERROR] --csv is required."
    usage
fi

if [ ! -f "${CSV_FILE}" ]; then
    echo "[ERROR] CSV file not found: ${CSV_FILE}"
    exit 1
fi

# Validate mode
if [[ "${MODE}" != "onboard" && "${MODE}" != "sim" ]]; then
    echo "[ERROR] Invalid --mode: ${MODE}. Use onboard or sim."
    exit 1
fi

# --- Pre-flight checks ---
echo "=== TTK Operator Test ==="
echo "CSV:    ${CSV_FILE}"
echo "Mode:   ${MODE}"

if [ "${MODE}" = "sim" ]; then
    [ -z "${MODEL}" ] && MODEL="1982model"
    echo "Model:  --${MODEL}"

    # Check simulator
    SIM_CHECK="${ASCEND_HOME}/aarch64-linux/simulator/dav_3510/camodel/libruntime_camodel.so"
    if [ ! -f "${SIM_CHECK}" ]; then
        echo "[ERROR] Simulator not found at ${SIM_CHECK}"
        echo "        Run setup_simulator.sh first."
        exit 1
    fi
else
    # Check NPU device
    if ! command -v npu-smi &>/dev/null; then
        echo "[ERROR] npu-smi not found. Is the NPU driver installed?"
        exit 1
    fi
    NPU_INFO=$(npu-smi info 2>/dev/null) || true
    if ! echo "${NPU_INFO}" | grep -qE "^\| [0-9]"; then
        echo "[ERROR] No NPU device detected. Use --mode sim for simulation."
        exit 1
    fi
    NPU_NAME=$(echo "${NPU_INFO}" | grep -oP '(?<=\| [0-9]     )\S+' | head -1)
    echo "NPU:    ${NPU_NAME} detected"
fi

echo "Shape:  ${SHAPE}"
echo ""

# Build TTK arguments
TTK_ARGS="${CSV_FILE}"

if [ "${MODE}" = "sim" ]; then
    TTK_ARGS="${TTK_ARGS} --${MODEL} --model-download=false"
fi

case "${SHAPE}" in
    static)  TTK_ARGS="${TTK_ARGS} -d";;
    dynamic) TTK_ARGS="${TTK_ARGS} -d";;
    both)    TTK_ARGS="${TTK_ARGS} -d";;
    *) echo "[ERROR] Invalid --shape: ${SHAPE}. Use static/dynamic/both."; exit 1;;
esac

if [ -n "${TESTCASE}" ]; then
    TTK_ARGS="${TTK_ARGS} -t ${TESTCASE}"
fi

if [ "${COMPILE_ONLY}" = true ]; then
    TTK_ARGS="${TTK_ARGS} --co"
fi

TTK_ARGS="${TTK_ARGS} ${EXTRA_ARGS}"

# --- Ensure vendor operator libraries are discoverable ---
VENDOR_DIR="${ASCEND_HOME}/opp/vendors"
if [ -d "${VENDOR_DIR}" ]; then
    for vendor_lib in "${VENDOR_DIR}"/*/op_api/lib; do
        if [ -d "${vendor_lib}" ]; then
            export LD_LIBRARY_PATH="${vendor_lib}:${LD_LIBRARY_PATH}"
        fi
    done
    echo "Vendor LD_LIBRARY_PATH entries added"
fi

# --- Run ---
echo "[RUN] cd ${TTK_DIR}"
echo "[RUN] TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh ${TTK_ARGS}"
echo ""

cd "${TTK_DIR}"
export TORCH_DEVICE_BACKEND_AUTOLOAD=0

bash run.sh ${TTK_ARGS}
EXIT_CODE=$?

echo ""
if [ ${EXIT_CODE} -eq 0 ]; then
    echo "=== Test completed successfully ==="
else
    echo "=== Test finished with exit code ${EXIT_CODE} ==="
fi

# Show result CSV path
CSV_BASE=$(basename "${CSV_FILE}" .csv)
CSV_DIR=$(dirname "$(realpath "${CSV_FILE}")")
RESULT_CSV="${CSV_DIR}/${CSV_BASE}_result.csv"
if [ -f "${RESULT_CSV}" ]; then
    echo "Result CSV: ${RESULT_CSV}"
fi

exit ${EXIT_CODE}
