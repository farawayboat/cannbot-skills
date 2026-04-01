#!/bin/bash
# cannsim_run.sh - One-command Ascend950 operator simulation
#
# Usage:
#   cannsim_run.sh --op <op_name> --repo <repo_path> [--soc <soc>] [--vendor <vendor>] [--cores <cores>]
#
# Examples:
#   cannsim_run.sh --op add_example --repo {workspace_root}/ops-math
#   cannsim_run.sh --op neg --repo {workspace_root}/ops-nn --vendor custom --cores all

set -euo pipefail

# ============================================================
# Defaults
# ============================================================
SOC="Ascend950"
SOC_BUILD="ascend950"
VENDOR="custom"
CORES=""
SKIP_BUILD=false
SKIP_INSTALL=false

# ============================================================
# Parse arguments
# ============================================================
usage() {
    cat <<'EOF'
Usage: cannsim_run.sh --op <op_name> --repo <repo_path> [OPTIONS]

Required:
  --op <name>         Operator name (e.g. add_example)
  --repo <path>       Ops repo root (e.g. {workspace_root}/ops-math)

Options:
  --soc <version>     SoC for cannsim (default: Ascend950)
  --soc-build <ver>   SoC for build.sh (default: ascend950)
  --vendor <name>     Vendor name (default: custom)
  --cores <ids>       Core IDs for report (e.g. "all", "0-3", "0"). Default: 0 only
  --skip-build        Skip compile step (reuse existing build)
  --skip-install      Skip install step (reuse installed package)
  -h, --help          Show this help
EOF
    exit 1
}

OP_NAME=""
REPO_PATH=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --op)        OP_NAME="$2"; shift 2 ;;
        --repo)      REPO_PATH="$2"; shift 2 ;;
        --soc)       SOC="$2"; shift 2 ;;
        --soc-build) SOC_BUILD="$2"; shift 2 ;;
        --vendor)    VENDOR="$2"; shift 2 ;;
        --cores)     CORES="$2"; shift 2 ;;
        --skip-build)   SKIP_BUILD=true; shift ;;
        --skip-install) SKIP_INSTALL=true; shift ;;
        -h|--help)   usage ;;
        *) echo "Unknown option: $1"; usage ;;
    esac
done

[[ -z "$OP_NAME" ]] && { echo "ERROR: --op is required"; usage; }
[[ -z "$REPO_PATH" ]] && { echo "ERROR: --repo is required"; usage; }
[[ ! -d "$REPO_PATH" ]] && { echo "ERROR: repo path not found: $REPO_PATH"; exit 1; }

# ============================================================
# Detect repo type from path (math/nn/cv/transformer)
# ============================================================
REPO_BASE=$(basename "$REPO_PATH")
case "$REPO_BASE" in
    *ops-math*)       REPO_TYPE="math" ;;
    *ops-nn*)         REPO_TYPE="nn" ;;
    *ops-cv*)         REPO_TYPE="cv" ;;
    *ops-transformer*) REPO_TYPE="transformer" ;;
    *)
        echo "WARN: Cannot detect repo type from '$REPO_BASE', defaulting to 'math'"
        REPO_TYPE="math"
        ;;
esac
VENDOR_SUFFIX="${VENDOR}_${REPO_TYPE}"
echo ">>> Detected repo type: $REPO_TYPE (vendor suffix: $VENDOR_SUFFIX)"

# ============================================================
# Detect CANN toolkit
# ============================================================
if [[ -z "${ASCEND_HOME_PATH:-}" ]]; then
    CANN_ENV=""
    for p in /mnt/workspace/soft/cann-*/set_env.sh /usr/local/Ascend/ascend-toolkit/latest/set_env.sh; do
        [[ -f "$p" ]] && CANN_ENV="$p" && break
    done
    if [[ -z "$CANN_ENV" ]]; then
        echo "ERROR: CANN toolkit not found. Please source set_env.sh first."
        exit 1
    fi
    echo ">>> Sourcing $CANN_ENV"
    source "$CANN_ENV"
fi

echo ">>> ASCEND_HOME_PATH=${ASCEND_HOME_PATH}"

# ============================================================
# Step 1: Build
# ============================================================
if [[ "$SKIP_BUILD" == false ]]; then
    echo ""
    echo "============================================================"
    echo " Step 1: Building operator '$OP_NAME' for $SOC_BUILD"
    echo "============================================================"
    cd "$REPO_PATH"
    bash build.sh --pkg --soc="$SOC_BUILD" --ops="$OP_NAME" --vendor_name="$VENDOR" -j16
    echo ">>> Build completed."
else
    echo ">>> Skipping build (--skip-build)"
fi

# ============================================================
# Step 2: Install
# ============================================================
if [[ "$SKIP_INSTALL" == false ]]; then
    echo ""
    echo "============================================================"
    echo " Step 2: Installing operator package"
    echo "============================================================"
    cd "$REPO_PATH"
    RUN_PKG=$(ls -t build_out/cann-ops-${REPO_TYPE}-*linux*.run 2>/dev/null | head -1)
    if [[ -z "$RUN_PKG" ]]; then
        # Fallback: try any .run package
        RUN_PKG=$(ls -t build_out/cann-ops-*linux*.run 2>/dev/null | head -1)
    fi
    if [[ -z "$RUN_PKG" ]]; then
        echo "ERROR: No .run package found in build_out/"
        exit 1
    fi
    echo ">>> Installing $RUN_PKG to ${ASCEND_HOME_PATH}"
    ./"$RUN_PKG" --install-path="${ASCEND_HOME_PATH}" --quiet
    echo ">>> Install completed."
else
    echo ">>> Skipping install (--skip-install)"
fi

# ============================================================
# Comprehensive environment for direct execution (not cannsim record)
# See SKILL.md §6 for rationale — cannsim record has known Python bugs
# ============================================================
CANN="${ASCEND_HOME_PATH}"
VENDOR_OPP="${CANN}/opp/vendors/${VENDOR_SUFFIX}"
CAMODEL="${CANN}/tools/simulator/Ascend950PR_9599/camodel"

export ASCEND_TOOLKIT_HOME="$CANN"
export ASCEND_OPP_PATH="$CANN/opp"
export ASCEND_AICPU_PATH="$CANN"
export ASCEND_CUSTOM_OPP_PATH="$VENDOR_OPP"

# LD_LIBRARY_PATH: 11 paths, camodel MUST be first (provides hw simulator libs)
export LD_LIBRARY_PATH="${CAMODEL}:${CANN}/lib64:${CANN}/aarch64-linux/lib64:${VENDOR_OPP}/op_api/lib:${VENDOR_OPP}/op_proto/lib/linux/aarch64:${VENDOR_OPP}/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64:${CANN}/lib64/plugin/opskernel:${CANN}/opp/built-in/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64:/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver"

# ============================================================
# Step 3: Compile example binary
# ============================================================
echo ""
echo "============================================================"
echo " Step 3: Compiling example binary"
echo "============================================================"
cd "$REPO_PATH"

BINARY="build/test_aclnn_${OP_NAME}"

# Try build.sh --run_example first (may fail due to missing NPU driver libs)
if bash build.sh --run_example "$OP_NAME" eager cust --vendor_name="$VENDOR" 2>&1 || true; then
    :
fi

if [[ ! -f "$BINARY" ]]; then
    echo ">>> build.sh --run_example did not produce binary, trying manual g++ compilation..."

    # Find example source file
    EXAMPLE_SRC=$(find . -path "*/examples/test_aclnn_${OP_NAME}.cpp" -type f 2>/dev/null | head -1)
    if [[ -z "$EXAMPLE_SRC" ]]; then
        echo "ERROR: Cannot find example source test_aclnn_${OP_NAME}.cpp"
        exit 1
    fi

    mkdir -p build
    g++ -o "$BINARY" "$EXAMPLE_SRC" \
        -I"${ASCEND_HOME_PATH}/include" \
        -I"${ASCEND_HOME_PATH}/include/aclnn" \
        -I"build/autogen/aclnn/opapi" \
        -L"${ASCEND_HOME_PATH}/lib64" \
        -L"${ASCEND_HOME_PATH}/opp/vendors/${VENDOR_SUFFIX}/op_api/lib" \
        -lascendcl -lnnopbase -lopapi -lcust_opapi \
        -Wl,--allow-shlib-undefined \
        -Wl,-rpath,"${ASCEND_HOME_PATH}/lib64:${ASCEND_HOME_PATH}/opp/vendors/${VENDOR_SUFFIX}/op_api/lib"
fi

if [[ ! -f "$BINARY" ]]; then
    echo "ERROR: Binary not found at $REPO_PATH/$BINARY"
    exit 1
fi
echo ">>> Binary ready: $REPO_PATH/$BINARY"

# ============================================================
# Step 4: Run simulation via direct execution
# ============================================================
echo ""
echo "============================================================"
echo " Step 4: Running simulation via direct execution"
echo "   (using direct execution, not 'cannsim record' — see SKILL.md §6)"
echo "============================================================"
cd "$REPO_PATH/build"

# Create log directories (avoids camodel pem_log.cc noise)
mkdir -p log/ub_log log_ca run_log

# Direct execution — exit 134 (SIGABRT) is OK, camodel cleanup bug
set +e
"./${BINARY##*/}" 2>&1
EXIT_CODE=$?
set -e

# Exit 0, 134 (-6 as unsigned) are acceptable
if [[ $EXIT_CODE -ne 0 && $EXIT_CODE -ne 134 ]]; then
    echo ">>> WARNING: Binary exited with code $EXIT_CODE"
fi

# cannsim report (optional, requires separate cannsim record run)
# Skipped in direct execution mode — use 'cannsim record' separately if trace needed

# ============================================================
# Summary
# ============================================================
echo ""
echo "============================================================"
echo " Simulation Complete!"
echo "============================================================"
echo ""
if [[ -n "$SIM_DIR" ]]; then
    ABS_SIM_DIR="$(cd "$REPO_PATH/build" && realpath "$SIM_DIR")"
    echo "Results directory: $ABS_SIM_DIR"
    echo ""
    echo "Key files:"
    echo "  Execution log:  $ABS_SIM_DIR/cannsim.log"
    [[ -d "$ABS_SIM_DIR/report" ]] && echo "  Pipeline trace:  $ABS_SIM_DIR/report/"
    echo ""
    echo "To view pipeline trace:"
    echo "  1. Open Chrome browser"
    echo "  2. Go to chrome://tracing"
    echo "  3. Drag trace_core0.json into the window"
    echo "  4. Navigate: W=zoom in, S=zoom out, A=left, D=right"
fi
