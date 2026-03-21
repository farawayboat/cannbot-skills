#!/bin/bash
# ReduceNansum 算子 ST 测试执行脚本

set -e

# ============================================================================
# 配置
# ============================================================================
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USE_MOCK=""  # 默认使用 Real 模式（NPU）
BUILD_DIR=""  # 根据 USE_MOCK 动态设置

# ============================================================================
# 帮助信息
# ============================================================================
show_help() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  --mock          使用 Mock 模式（CPU golden 验证，无需 NPU）"
    echo "  --real          使用 Real 模式（NPU 执行，默认）"
    echo "  --help          显示帮助信息"
    echo ""
    echo "Examples:"
    echo "  # Real 模式（默认，需要 NPU 和已安装的算子包）"
    echo "  $0"
    echo ""
    echo "  # Mock 模式（无 NPU 环境，验证 golden 和测试框架）"
    echo "  $0 --mock"
}

# ============================================================================
# 解析参数
# ============================================================================
while [[ $# -gt 0 ]]; do
    case $1 in
        --mock)
            USE_MOCK="-DUSE_MOCK=ON"
            shift
            ;;
        --real)
            USE_MOCK=""
            shift
            ;;
        --help|-h)
            show_help
            exit 0
            ;;
        *)
            echo "未知参数: $1"
            show_help
            exit 1
            ;;
    esac
done

# 根据模式设置独立的构建目录，避免 mock/real 缓存冲突
if [ -n "$USE_MOCK" ]; then
    BUILD_DIR="${SCRIPT_DIR}/build-mock"
else
    BUILD_DIR="${SCRIPT_DIR}/build-real"
fi

# ============================================================================
# 显示配置信息
# ============================================================================
echo "========================================"
echo "ReduceNansum 算子 ST 测试"
echo "========================================"
if [ -n "$USE_MOCK" ]; then
    echo "模式: Mock (CPU golden 验证)"
else
    echo "模式: Real (NPU 执行)"
fi
echo "工作目录: ${SCRIPT_DIR}"
echo "========================================"
echo ""

# ============================================================================
# 检查依赖
# ============================================================================
echo "检查依赖..."

# 检查 cmake
if ! command -v cmake &> /dev/null; then
    echo "错误: 未找到 cmake"
    exit 1
fi

# 检查 g++
if ! command -v g++ &> /dev/null; then
    echo "错误: 未找到 g++"
    exit 1
fi

# 检查 AscendCL（Real 模式需要）
if [ -z "$USE_MOCK" ]; then
    if [ -z "$ASCEND_HOME_PATH" ]; then
        echo "警告: 未设置 ASCEND_HOME_PATH 环境变量"
        echo "建议设置: source set_env.sh (in CANN install directory)"
    fi
fi

echo "依赖检查完成"
echo ""

# ============================================================================
# 设置环境变量
# ============================================================================
echo "设置环境变量..."

OP_PKG_NAME="reduce_nansum_custom"

# 设置 LD_LIBRARY_PATH
if [ -n "$ASCEND_HOME_PATH" ] && [ -d "${ASCEND_HOME_PATH}/opp/vendors/${OP_PKG_NAME}/op_api/lib" ]; then
    export LD_LIBRARY_PATH=${ASCEND_HOME_PATH}/opp/vendors/${OP_PKG_NAME}/op_api/lib:${LD_LIBRARY_PATH}
    echo "LD_LIBRARY_PATH 已添加: ${ASCEND_HOME_PATH}/opp/vendors/${OP_PKG_NAME}/op_api/lib"
fi

echo "环境变量设置完成"
echo ""

# ============================================================================
# 编译并安装算子（可选）
# ============================================================================
COMPILE_OPERATOR=${COMPILE_OPERATOR:-"false"}

if [ "$COMPILE_OPERATOR" == "true" ]; then
    echo "========================================"
    echo "编译并安装算子"
    echo "========================================"

    OPERATOR_DIR="${SCRIPT_DIR}/../.."
    cd "${OPERATOR_DIR}"

    # 清理旧构建
    if [ -d "build" ]; then
        echo "清理旧构建..."
        rm -rf build
    fi

    # 创建构建目录
    mkdir -p build
    cd build

    # 编译（包含 kernel binary）
    echo "编译算子..."
    bash ../build.sh --pkg --soc=ascend910b -j$(nproc)

    if [ $? -ne 0 ]; then
        echo "错误: 算子编译失败"
        exit 1
    fi

    # 安装
    echo "安装算子..."
    ./custom_opp_ubuntu_aarch64.run

    if [ $? -ne 0 ]; then
        echo "错误: 算子安装失败"
        exit 1
    fi

    echo "算子编译并安装成功"
    cd "${SCRIPT_DIR}"
    echo ""
fi

# ============================================================================
# 创建构建目录
# ============================================================================
echo "创建构建目录..."
mkdir -p "${BUILD_DIR}"

# ============================================================================
# CMake 配置
# ============================================================================
echo ""
echo "CMake 配置..."
cd "${BUILD_DIR}"

if [ -n "$USE_MOCK" ]; then
    cmake .. -DUSE_MOCK=ON
else
    cmake ..
fi

if [ $? -ne 0 ]; then
    echo "错误: CMake 配置失败"
    exit 1
fi

# ============================================================================
# 编译
# ============================================================================
echo ""
echo "编译测试程序..."
make -j$(nproc)

if [ $? -ne 0 ]; then
    echo "错误: 编译失败"
    exit 1
fi

echo "编译成功"
echo ""

# ============================================================================
# 执行测试
# ============================================================================
echo "========================================"
echo "执行测试"
echo "========================================"

./test_aclnn_reduce_nansum

TEST_RESULT=$?

# ============================================================================
# 输出结果
# ============================================================================
echo ""
echo "========================================"
if [ $TEST_RESULT -eq 0 ]; then
    echo "测试结果: PASS"
else
    echo "测试结果: FAIL"
fi
echo "========================================"
echo ""

exit $TEST_RESULT
