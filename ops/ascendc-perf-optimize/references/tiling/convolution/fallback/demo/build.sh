#!/bin/bash
set -e

# Source CANN environment — set ASCEND_HOME or CANN_ROOT before running
if [ -z "${ASCEND_HOME}" ] && [ -z "${CANN_ROOT}" ]; then
    echo "Error: ASCEND_HOME or CANN_ROOT must be set."
    echo "Usage: export ASCEND_HOME=/path/to/cann before running this script."
    exit 1
fi

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
CANN_ROOT="${CANN_ROOT:-${ASCEND_HOME}}"

# Source setup script if available
if [ -f "${CANN_ROOT}/bin/setenv.bash" ]; then
    source "${CANN_ROOT}/bin/setenv.bash"
fi

# Include paths (only CANN + local stubs + local arch35)
INCLUDES=(
    -I"${DEMO_DIR}/include"                          # stub headers (log/log.h, error_util.h)
    -I"${DEMO_DIR}/arch35"                           # local algorithm headers
    -I"${DEMO_DIR}"                                  # for main.cpp to find arch35/*.h or local .h
    -I"${CANN_ROOT}/include"                         # register/, graph/, platform/
    -I"${CANN_ROOT}/asc/include"                     # tiling/
    -I"${CANN_ROOT}/pkg_inc/op_common"               # op_common/ (needed by some CANN headers)
)

# Source files — all local (no ops-nn dependency)
SOURCES=(
    "${DEMO_DIR}/arch35/conv_api_tiling_util.cpp"
    "${DEMO_DIR}/arch35/conv_api_tiling_base.cpp"
    "${DEMO_DIR}/arch35/conv_api_tiling_algorithm_base.cpp"
    "${DEMO_DIR}/arch35/conv_api_tiling_algorithm_Mmode.cpp"
    "${DEMO_DIR}/arch35/conv_api_tiling_algorithm_HWmode.cpp"
    "${DEMO_DIR}/arch35/conv2d_v2_api_tiling.cpp"
    "${DEMO_DIR}/main.cpp"
    "${DEMO_DIR}/stubs.cpp"
)

OUTPUT="${DEMO_DIR}/conv2d_tiling_demo"

echo "=== Building Conv2D Tiling Demo ==="
echo "Compiling ${#SOURCES[@]} source files..."

g++ -std=c++17 -O2 -Wno-format \
    "${INCLUDES[@]}" \
    "${SOURCES[@]}" \
    -lpthread -ldl \
    -o "${OUTPUT}" \
    2>&1

if [ $? -eq 0 ]; then
    echo "Build successful: ${OUTPUT}"
    echo "Demo is self-contained — no ops-nn dependency."
else
    echo "Build failed!"
    exit 1
fi
