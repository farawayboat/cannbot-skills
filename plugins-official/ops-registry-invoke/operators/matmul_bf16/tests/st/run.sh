#!/bin/bash
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ============================================================================
# matmul_bf16 算子 ST 测试执行脚本
# 迭代三: L0/L1/L2 全量用例 + 确定性测试 + 路由验证

set -e

# ============================================================================
# 配置
# ============================================================================
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USE_MOCK=""
BUILD_DIR=""
CANN_ENV_SCRIPT="/home/y00949561/Ascend/cann/set_env.sh"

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
    echo "  # Mock 模式（迭代一推荐，无 NPU 环境）"
    echo "  $0 --mock"
    echo ""
    echo "  # Real 模式（需要 NPU + 算子已安装）"
    echo "  $0"
    echo ""
    echo "  # Real 模式（显式指定）"
    echo "  $0 --real"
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

# ============================================================================
# 设置 CANN 环境变量
# ============================================================================
echo "设置 CANN 环境..."

if [ -f "$CANN_ENV_SCRIPT" ]; then
    source "$CANN_ENV_SCRIPT"
    echo "CANN 环境已加载: $CANN_ENV_SCRIPT"
else
    echo "警告: CANN 环境脚本不存在: $CANN_ENV_SCRIPT"
    echo "尝试从 ASCEND_HOME_PATH 推导..."
    if [ -n "$ASCEND_HOME_PATH" ]; then
        echo "ASCEND_HOME_PATH 已设置: $ASCEND_HOME_PATH"
    else
        echo "警告: ASCEND_HOME_PATH 未设置"
        if [ -z "$USE_MOCK" ]; then
            echo "错误: Real 模式需要 CANN 环境"
            exit 1
        fi
        echo "Mock 模式不依赖 CANN 环境，继续执行"
    fi
fi

echo ""

# ============================================================================
# 根据模式设置构建目录
# ============================================================================
if [ -n "$USE_MOCK" ]; then
    BUILD_DIR="${SCRIPT_DIR}/build-mock"
else
    BUILD_DIR="${SCRIPT_DIR}/build-real"
fi

# ============================================================================
# 显示配置信息
# ============================================================================
echo "========================================"
echo "matmul_bf16 算子 ST 测试 (C++)"
echo "========================================"
if [ -n "$USE_MOCK" ]; then
    echo "模式: Mock (CPU golden 验证)"
    echo "迭代: 迭代三 — L0/L1/L2 全量用例 + 确定性 + 路由验证"
else
    echo "模式: Real (NPU 执行 + CPU golden 对拍)"
    echo "迭代: 迭代三 — L0/L1/L2 全量用例 + 确定性 + 路由验证"
fi
echo "工作目录: ${SCRIPT_DIR}"
echo "构建目录: ${BUILD_DIR}"
echo "========================================"
echo ""

# ============================================================================
# 检查依赖
# ============================================================================
echo "检查依赖..."

if ! command -v cmake &> /dev/null; then
    echo "错误: 未找到 cmake"
    exit 1
fi
echo "cmake: $(cmake --version | head -1)"

if ! command -v g++ &> /dev/null; then
    echo "错误: 未找到 g++"
    exit 1
fi
echo "g++: $(g++ --version | head -1)"

if [ -z "$USE_MOCK" ]; then
    if [ -z "$ASCEND_HOME_PATH" ]; then
        echo "错误: ASCEND_HOME_PATH 未设置（Real 模式必需）"
        exit 1
    fi
    echo "ASCEND_HOME_PATH: $ASCEND_HOME_PATH"

    # 检查 AscendCL 库
    if [ ! -f "$ASCEND_HOME_PATH/lib64/libascendcl.so" ]; then
        echo "错误: libascendcl.so 不存在"
        exit 1
    fi
    echo "libascendcl.so: 存在"

    # 检查自定义算子头文件
    HEADER_FOUND=0
    for candidate_dir in \
        "$ASCEND_HOME_PATH/opp/vendors/matmul_bf16_custom/op_api/include" \
        "/usr/local/Ascend/opp/vendors/matmul_bf16_custom/op_api/include" \
        "$HOME/Ascend/opp/vendors/matmul_bf16_custom/op_api/include"; do
        if [ -f "$candidate_dir/aclnn_matmul_bf16.h" ]; then
            echo "aclnn_matmul_bf16.h: $candidate_dir"
            HEADER_FOUND=1
            break
        fi
    done
    if [ "$HEADER_FOUND" -eq 0 ]; then
        echo "警告: aclnn_matmul_bf16.h 未找到（需要先安装算子包）"
        echo "请执行: cd operators/matmul_bf16 && bash build.sh --pkg --soc=ascend950 && ./custom_opp_*.run"
    fi
fi

echo "依赖检查完成"
echo ""

# ============================================================================
# 设置 LD_LIBRARY_PATH
# ============================================================================
if [ -z "$USE_MOCK" ]; then
    echo "设置 LD_LIBRARY_PATH..."
    CUSTOM_OP_LIB_DIR=""
    for candidate_dir in \
        "$ASCEND_HOME_PATH/opp/vendors/matmul_bf16_custom/op_api/lib" \
        "/usr/local/Ascend/opp/vendors/matmul_bf16_custom/op_api/lib" \
        "$HOME/Ascend/opp/vendors/matmul_bf16_custom/op_api/lib"; do
        if [ -d "$candidate_dir" ]; then
            CUSTOM_OP_LIB_DIR="$candidate_dir"
            break
        fi
    done
    if [ -n "$CUSTOM_OP_LIB_DIR" ]; then
        export LD_LIBRARY_PATH=${CUSTOM_OP_LIB_DIR}:${ASCEND_HOME_PATH}/lib64:${LD_LIBRARY_PATH}
        echo "LD_LIBRARY_PATH += ${CUSTOM_OP_LIB_DIR}"
    else
        echo "警告: matmul_bf16_custom op_api lib 目录未找到"
        export LD_LIBRARY_PATH=${ASCEND_HOME_PATH}/lib64:${LD_LIBRARY_PATH}
    fi
    echo ""
fi

# ============================================================================
# 编译并安装算子（可选）
# ============================================================================
COMPILE_OPERATOR=${COMPILE_OPERATOR:-"false"}

if [ "$COMPILE_OPERATOR" == "true" ] && [ -z "$USE_MOCK" ]; then
    echo "========================================"
    echo "编译并安装算子"
    echo "========================================"

    OPERATOR_DIR="${SCRIPT_DIR}/../.."
    cd "${OPERATOR_DIR}"

    if [ -d "build" ]; then
        echo "清理旧构建..."
        rm -rf build
    fi

    mkdir -p build
    cd build

    echo "编译算子 (ascend950)..."
    bash ../build.sh --pkg --soc=ascend950 -j$(nproc)

    if [ $? -ne 0 ]; then
        echo "错误: 算子编译失败"
        exit 1
    fi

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
rm -rf "${BUILD_DIR}"  # 清理旧构建（避免缓存冲突）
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

./test_aclnn_matmul_bf16

TEST_RESULT=$?

# ============================================================================
# 输出结果
# ============================================================================
echo ""
echo "========================================"
if [ $TEST_RESULT -eq 0 ]; then
    echo "测试结果: PASS ✓"
else
    echo "测试结果: FAIL ✗"
fi
echo "========================================"
echo ""

exit $TEST_RESULT