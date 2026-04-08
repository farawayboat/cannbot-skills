#!/bin/bash
set -e

# ============================================================================
# Ascend C MTE+AIV 融合算子编译脚本（AllGather + Abs）
#
# 用法：bash build.sh
#
# 前置条件：
#   export ASCEND_HOME_PATH=/path/to/CANN
#
# 产物：
#   build/lib/libascendc_kernels.so  — Kernel 共享库
#   build/test_all_gather_abs        — 多 rank 测试可执行文件
# ============================================================================

# 检查并加载 CANN 环境
echo "Setting up environment..."
[ -n "${ASCEND_HOME_PATH:-}" ] || { echo "ERROR: ASCEND_HOME_PATH 未设置，请先配置 CANN 环境" >&2; exit 1; }
source "${ASCEND_HOME_PATH}/set_env.sh" || { echo "ERROR: set_env.sh 执行失败" >&2; exit 1; }

# 定位脚本所在目录（支持软链接场景）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 全量清理重建，确保无残留产物
echo "Building in: $SCRIPT_DIR/build"
rm -rf build
mkdir -p build
cd build

# CMake 配置（依赖 CANN_HOME_PATH / HCCL 等环境变量）
echo "Running CMake..."
cmake ..

# 并行编译
echo "Compiling..."
make -j$(nproc)

# 验证关键产物是否生成
if [ -f "lib/libascendc_kernels.so" ] && [ -f "test_all_gather_abs" ]; then
    echo ""
    echo "Build successful!"
    echo "  Kernel library: $(pwd)/lib/libascendc_kernels.so"
    echo "  Test binary:    $(pwd)/test_all_gather_abs"
    echo ""
    ls -lh lib/libascendc_kernels.so test_all_gather_abs
else
    echo "Build failed!"
    exit 1
fi
