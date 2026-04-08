#!/bin/bash
set -e

# 设置环境
echo "Setting up environment..."
[ -n "${ASCEND_HOME_PATH:-}" ] || { echo "ERROR: ASCEND_HOME_PATH 未设置，请先配置 CANN 环境" >&2; exit 1; }
source "${ASCEND_HOME_PATH}/set_env.sh" || { echo "ERROR: set_env.sh 执行失败" >&2; exit 1; }

# 进入项目目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 创建并进入 build 目录
echo "Building in: $SCRIPT_DIR/build"
rm -rf build
mkdir -p build
cd build

# CMake 配置
echo "Running CMake..."
cmake ..

# 编译
echo "Compiling..."
make -j$(nproc)

# 检查编译结果
if [ -f "lib/libascendc_kernels.so" ] && [ -f "test_all_gather_abs" ]; then
    echo ""
    echo "✅ Build successful!"
    echo "  Kernel library: $(pwd)/lib/libascendc_kernels.so"
    echo "  Test binary:    $(pwd)/test_all_gather_abs"
    echo ""
    ls -lh lib/libascendc_kernels.so test_all_gather_abs
else
    echo "❌ Build failed!"
    exit 1
fi
