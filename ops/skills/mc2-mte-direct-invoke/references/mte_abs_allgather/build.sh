#!/bin/bash
set -e

echo "Setting up environment..."
[ -n "${ASCEND_HOME_PATH:-}" ] || { echo "ERROR: ASCEND_HOME_PATH 未设置，请先配置 CANN 环境" >&2; exit 1; }
source "${ASCEND_HOME_PATH}/set_env.sh" || { echo "ERROR: set_env.sh 执行失败" >&2; exit 1; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "Building in: $SCRIPT_DIR/build"
rm -rf build
mkdir -p build
cd build

echo "Running CMake..."
cmake ..

echo "Compiling..."
make -j$(nproc)

if [ -f "lib/libascendc_kernels.so" ] && [ -f "test_abs_all_gather" ]; then
    echo ""
    echo "Build successful!"
    echo "  Kernel library: $(pwd)/lib/libascendc_kernels.so"
    echo "  Test binary:    $(pwd)/test_abs_all_gather"
    echo ""
    ls -lh lib/libascendc_kernels.so test_abs_all_gather
else
    echo "Build failed!"
    exit 1
fi
