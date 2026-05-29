#!/bin/bash
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ============================================================================
# add_custom 算子示例运行脚本
#
# 使用方法:
#   bash run.sh           # 默认：eager 模式（ACLNN 调用）
#   bash run.sh --eager   # ACLNN 调用示例
#   bash run.sh --graph   # GE 图模式示例（预留）

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="${SCRIPT_DIR}/build"
EXAMPLE_MODE="eager"

show_help() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  --eager     ACLNN 调用示例（默认）"
    echo "  --graph     GE 图模式示例（预留）"
    echo "  --help, -h  显示帮助信息"
    echo ""
    echo "Examples:"
    echo "  $0              # ACLNN 调用示例"
    echo "  $0 --eager      # ACLNN 调用示例"
}

while [[ $# -gt 0 ]]; do
    case $1 in
        --eager)
            EXAMPLE_MODE="eager"
            shift
            ;;
        --graph)
            EXAMPLE_MODE="graph"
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

echo "========================================"
echo "add_custom 算子调用示例"
echo "========================================"
echo "模式: ${EXAMPLE_MODE}"
echo "工作目录: ${SCRIPT_DIR}"
echo "构建目录: ${BUILD_DIR}"
echo "========================================"
echo ""

# 检查依赖
echo "检查依赖..."
if ! command -v cmake &> /dev/null; then
    echo "错误: 未找到 cmake"
    exit 1
fi
if ! command -v g++ &> /dev/null; then
    echo "错误: 未找到 g++"
    exit 1
fi
if [ -z "$ASCEND_HOME_PATH" ]; then
    echo "警告: 未设置 ASCEND_HOME_PATH"
    echo "建议执行: source set_env.sh (in CANN install directory)"
fi
echo "依赖检查完成"
echo ""

# 设置环境变量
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
fi
echo ""

# 构建
echo "创建构建目录..."
mkdir -p "${BUILD_DIR}"

echo "CMake 配置..."
cd "${BUILD_DIR}"
cmake ..

echo "编译..."
make -j$(nproc)
echo "编译成功"
echo ""

# 执行
echo "========================================"
echo "执行示例 (${EXAMPLE_MODE})"
echo "========================================"
if [ "$EXAMPLE_MODE" = "eager" ]; then
    ./test_aclnn_add_custom
else
    echo "图模式示例预留，待实现"
fi

EXAMPLE_RESULT=$?

echo ""
echo "========================================"
if [ $EXAMPLE_RESULT -eq 0 ]; then
    echo "示例执行成功 ✓"
else
    echo "示例执行失败 ✗"
fi
echo "========================================"

exit $EXAMPLE_RESULT
