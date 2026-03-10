#!/bin/bash
# cannsim_run.sh - One-command Ascend950 operator simulation
#
# Usage:
#   cannsim_run.sh --op <op_name> --repo <repo_path> [--soc <soc>] [--vendor <vendor>] [--cores <cores>]
#
# Examples:
#   cannsim_run.sh --op add --repo /path/to/your/ops-repo
#   cannsim_run.sh --op add --repo /path/to/your/ops-repo --soc Ascend950 --vendor custom --cores all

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
  --repo <path>       Ops repo root (must contain build.sh)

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

VENDOR_MATH="${VENDOR}_math"

# ============================================================
# Detect CANN toolkit
# ============================================================
if [[ -z "${ASCEND_HOME_PATH:-}" ]]; then
    CANN_ENV=""
    for p in /usr/local/Ascend/ascend-toolkit/latest/set_env.sh /usr/local/Ascend/cann-*/set_env.sh /home/*/Ascend/cann-*/set_env.sh; do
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
    RUN_PKG=$(ls -t build_out/*.run 2>/dev/null | head -1)
    if [[ -z "$RUN_PKG" ]]; then
        echo "ERROR: No .run package found in build_out/"
        exit 1
    fi
    echo ">>> Installing $RUN_PKG"
    ./"$RUN_PKG"
    echo ">>> Install completed."
else
    echo ">>> Skipping install (--skip-install)"
fi

# Set LD_LIBRARY_PATH for custom vendor
export LD_LIBRARY_PATH="${ASCEND_HOME_PATH}/opp/vendors/${VENDOR_MATH}/op_api/lib/:${LD_LIBRARY_PATH:-}"

# ============================================================
# Step 3: Compile example binary
# ============================================================
echo ""
echo "============================================================"
echo " Step 3: Compiling example binary"
echo "============================================================"
cd "$REPO_PATH"
# build.sh --run_example will compile and try to run; the run may fail
# on non-matching hardware, but we only need the binary.
bash build.sh --run_example "$OP_NAME" eager cust --vendor_name="$VENDOR" 2>&1 || true

BINARY="build/test_aclnn_${OP_NAME}"
if [[ ! -f "$BINARY" ]]; then
    echo "ERROR: Binary not found at $REPO_PATH/$BINARY"
    exit 1
fi
echo ">>> Binary ready: $REPO_PATH/$BINARY"

# ============================================================
# Step 4: Run cannsim simulation
# ============================================================
echo ""
echo "============================================================"
echo " Step 4: Running cannsim simulation (this may take minutes)"
echo "============================================================"
cd "$REPO_PATH/build"
cannsim record "./${BINARY##*/}" -s "$SOC" --gen-report

# Find the latest cannsim output directory
SIM_DIR=$(ls -dt cannsim_*_"${BINARY##*/}" 2>/dev/null | head -1)
if [[ -z "$SIM_DIR" ]]; then
    SIM_DIR=$(ls -dt cannsim_* 2>/dev/null | head -1)
fi

# ============================================================
# Step 5: Generate additional reports if --cores specified
# ============================================================
if [[ -n "$CORES" && -n "$SIM_DIR" ]]; then
    echo ""
    echo "============================================================"
    echo " Step 5: Generating report for cores: $CORES"
    echo "============================================================"
    cannsim report -e "$SIM_DIR" -o "$SIM_DIR/report" -n "$CORES"
fi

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
