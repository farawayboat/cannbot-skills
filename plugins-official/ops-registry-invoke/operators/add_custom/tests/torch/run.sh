#!/bin/bash
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ============================================================================
# add_custom 算子 ST 测试执行脚本 (PyTorch 接入)
#
# 使用方法:
#   bash run.sh              # 完整测试 (L0 + L1)
#   bash run.sh --level L0   # 仅 L0
#   bash run.sh --level L1   # 仅 L1
#   bash run.sh --rebuild    # 重新编译后再测试

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="${SCRIPT_DIR}/build"
LEVEL="ALL"
REBUILD=""

# ============================================================================
# 解析参数
# ============================================================================
while [[ $# -gt 0 ]]; do
    case $1 in
        --level)
            LEVEL="$2"
            shift 2
            ;;
        --rebuild)
            REBUILD="true"
            shift
            ;;
        --help|-h)
            echo "Usage: bash run.sh [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --level L0|L1|ALL  测试级别 (默认: ALL)"
            echo "  --rebuild          重新编译"
            echo "  --help, -h         显示帮助信息"
            exit 0
            ;;
        *)
            echo "未知参数: $1"
            exit 1
            ;;
    esac
done

echo "========================================"
echo "add_custom 算子 ST 测试 (PyTorch 接入)"
echo "========================================"
echo "模式: Real (NPU 执行 + CPU golden 比对)"
echo "级别: ${LEVEL}"
echo "工作目录: ${SCRIPT_DIR}"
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

if ! command -v g++ &> /dev/null; then
    echo "错误: 未找到 g++"
    exit 1
fi

if ! command -v python3 &> /dev/null; then
    echo "错误: 未找到 python3"
    exit 1
fi

# 检查 PyTorch
python3 -c "import torch; print(f'PyTorch {torch.__version__}')" 2>/dev/null || {
    echo "错误: PyTorch 未安装"
    exit 1
}

# 检查 torch_npu
python3 -c "import torch_npu; print(f'torch_npu ok')" 2>/dev/null || {
    echo "警告: torch_npu 未安装，NPU 将不可用"
}

# 检查 ASCEND_HOME_PATH
if [ -z "$ASCEND_HOME_PATH" ]; then
    echo "警告: 未设置 ASCEND_HOME_PATH 环境变量"
    echo "建议设置: source set_env.sh (in CANN install directory)"
fi

echo "依赖检查完成"
echo ""

# ============================================================================
# 设置环境变量
# ============================================================================
echo "设置环境变量..."

CUSTOM_OP_LIB_DIR=""
for candidate_dir in \
    "${ASCEND_HOME_PATH}/opp/vendors/add_custom_custom/op_api/lib" \
    "/usr/local/Ascend/opp/vendors/add_custom_custom/op_api/lib" \
    "${HOME}/Ascend/opp/vendors/add_custom_custom/op_api/lib"; do
    if [ -d "$candidate_dir" ]; then
        CUSTOM_OP_LIB_DIR="$candidate_dir"
        break
    fi
done
if [ -n "$CUSTOM_OP_LIB_DIR" ]; then
    export LD_LIBRARY_PATH=${CUSTOM_OP_LIB_DIR}:${LD_LIBRARY_PATH}
    echo "LD_LIBRARY_PATH: ${CUSTOM_OP_LIB_DIR}"
else
    echo "信息: 未找到 add_custom_custom op_api lib 目录"
fi

echo "环境变量设置完成"
echo ""

# ============================================================================
# 编译
# ============================================================================
if [ "$REBUILD" = "true" ]; then
    echo "清理构建目录..."
    rm -rf "${BUILD_DIR}"
fi

if [ ! -d "${BUILD_DIR}" ] || [ "$REBUILD" = "true" ]; then
    echo "创建构建目录..."
    mkdir -p "${BUILD_DIR}"

    echo ""
    echo "CMake 配置..."
    cd "${BUILD_DIR}"
    cmake .. \
        -DCMAKE_PREFIX_PATH=$(python3 -c "import torch; print(torch.utils.cmake_prefix_path)")
    
    if [ $? -ne 0 ]; then
        echo "错误: CMake 配置失败"
        exit 1
    fi
fi

echo ""
echo "编译..."
cd "${BUILD_DIR}"
make -j$(nproc)

if [ $? -ne 0 ]; then
    echo "错误: 编译失败"
    exit 1
fi

echo "编译成功"
echo ""

# ============================================================================
# 检查编译产物
# ============================================================================
LIB_PATH="${BUILD_DIR}/libtorch_adapter.so"
if [ ! -f "$LIB_PATH" ]; then
    echo "错误: 未找到 ${LIB_PATH}"
    exit 1
fi
echo "共享库: ${LIB_PATH}"

# ============================================================================
# 执行测试
# ============================================================================
echo ""
echo "========================================"
echo "执行测试"
echo "========================================"

cd "${SCRIPT_DIR}"

LEVEL_ARGS=""
if [ "$LEVEL" != "ALL" ]; then
    LEVEL_ARGS="--level ${LEVEL}"
fi

python3 test.py --lib "${LIB_PATH}" ${LEVEL_ARGS}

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
