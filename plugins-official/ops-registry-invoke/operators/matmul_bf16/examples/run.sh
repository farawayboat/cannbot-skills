#!/bin/bash
# ============================================================================
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under
# the terms and conditions of CANN Open Software License Agreement Version 2.0
# (the "License"). Please refer to the License for details. You may not use this
# file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND,
# EITHER EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT,
# MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the
# License.
# ============================================================================
# matmul_bf16 算子调用示例执行脚本

set -e

# ============================================================================
# 配置
# ============================================================================
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXAMPLE_MODE="eager"
CLEAN_BUILD=false

# ============================================================================
# 帮助信息
# ============================================================================
show_help() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "matmul_bf16 算子调用示例：演示 aclnn / 图模式 (GE IR) 调用方式"
    echo ""
    echo "Options:"
    echo "  --eager          运行 aclnn 调用示例（默认）"
    echo "  --graph          运行图模式 (GE IR) 调用示例"
    echo "  --clean          清理构建目录后退出"
    echo "  -h, --help       显示帮助信息"
    echo ""
    echo "前置条件："
    echo "  - 算子包已编译并安装（bash build.sh --soc=ascend950 && ./build/custom_opp_ubuntu_aarch64.run）"
    echo "  - NPU 设备可用（Ascend950PR/Ascend950DT）"
    echo "  - CANN 环境已配置：source /home/y00949561/Ascend/cann/set_env.sh"
    echo ""
    echo "Examples:"
    echo "  $0               # aclnn 调用示例"
    echo "  $0 --graph       # GE IR 调用示例"
}

# ============================================================================
# 解析参数
# ============================================================================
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
        --clean)
            CLEAN_BUILD=true
            shift
            ;;
        -h|--help)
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

if [ "$EXAMPLE_MODE" = "graph" ]; then
    BUILD_DIR="${SCRIPT_DIR}/build-geir"
else
    BUILD_DIR="${SCRIPT_DIR}/build-eager"
fi

# ============================================================================
# 清理
# ============================================================================
if [ "$CLEAN_BUILD" = true ]; then
    echo "清理构建目录..."
    rm -rf "${SCRIPT_DIR}/build-eager" "${SCRIPT_DIR}/build-geir"
    echo "清理完成"
    exit 0
fi

# ============================================================================
# 配置信息
# ============================================================================
echo "========================================"
echo "matmul_bf16 算子调用示例"
echo "========================================"
if [ "$EXAMPLE_MODE" = "graph" ]; then
    echo "模式: 图模式 (GE IR)"
else
    echo "模式: aclnn (eager)"
fi
echo "========================================"
echo ""

# ============================================================================
# 环境设置
# ============================================================================
echo "设置环境..."
CANN_SET_ENV="/home/y00949561/Ascend/cann/set_env.sh"
if [ -f "${CANN_SET_ENV}" ]; then
    source "${CANN_SET_ENV}"
    echo "CANN 环境已加载: ${CANN_SET_ENV}"
else
    echo "警告: CANN set_env.sh 未找到: ${CANN_SET_ENV}"
fi

if [ -z "$ASCEND_HOME_PATH" ]; then
    echo "警告: ASCEND_HOME_PATH 未设置，使用默认路径"
    export ASCEND_HOME_PATH=/usr/local/Ascend/cann
fi

export LD_LIBRARY_PATH=${ASCEND_HOME_PATH}/lib64:${LD_LIBRARY_PATH}

VENDOR_LIB_DIR="${ASCEND_HOME_PATH}/opp/vendors/matmul_bf16_custom/op_api/lib"
if [ -d "${VENDOR_LIB_DIR}" ]; then
    export LD_LIBRARY_PATH=${VENDOR_LIB_DIR}:${LD_LIBRARY_PATH}
    echo "VENDOR_LIB_DIR: ${VENDOR_LIB_DIR}"
else
    VENDOR_LIB_DIR=$(find "${ASCEND_HOME_PATH}/opp/vendors" -path "*/matmul_bf16_custom/op_api/lib" -type d 2>/dev/null | head -1)
    if [ -n "${VENDOR_LIB_DIR}" ]; then
        export LD_LIBRARY_PATH=${VENDOR_LIB_DIR}:${LD_LIBRARY_PATH}
        echo "VENDOR_LIB_DIR: ${VENDOR_LIB_DIR}"
    fi
fi

echo "ASCEND_HOME_PATH: ${ASCEND_HOME_PATH}"
echo ""

# ============================================================================
# 构建与运行 aclnn 示例
# ============================================================================
if [ "$EXAMPLE_MODE" = "eager" ]; then
    echo "创建构建目录: ${BUILD_DIR}"
    mkdir -p "${BUILD_DIR}"
    cd "${BUILD_DIR}"

    echo "CMake 配置..."
    cmake -DCMAKE_CXX_COMPILER=g++ "${SCRIPT_DIR}"

    echo "编译 aclnn 示例..."
    make -j$(nproc)

    echo ""
    echo "========================================"
    echo "执行 aclnn 调用示例"
    echo "========================================"
    "${BUILD_DIR}/bin/test_aclnn_matmul_bf16"
    EXAMPLE_RESULT=$?

# ============================================================================
# 构建与运行 GE IR 示例
# ============================================================================
elif [ "$EXAMPLE_MODE" = "graph" ]; then
    echo "创建构建目录: ${BUILD_DIR}"
    mkdir -p "${BUILD_DIR}"
    cd "${BUILD_DIR}"

    # GE IR 示例需要独立的 CMakeLists (CMakeLists_geir.txt)
    GEIR_CMAKE="${SCRIPT_DIR}/CMakeLists_geir.txt"
    if [ ! -f "${GEIR_CMAKE}" ]; then
        echo "错误: CMakeLists_geir.txt 不存在，GE IR 示例暂不可用"
        exit 1
    fi

    echo "CMake 配置 (GE IR)..."
    # 临时替换 CMakeLists.txt
    _ORIG="${SCRIPT_DIR}/CMakeLists.txt"
    _BACKUP="${SCRIPT_DIR}/.CMakeLists_aclnn.bak"
    mv "${_ORIG}" "${_BACKUP}"
    cp "${GEIR_CMAKE}" "${_ORIG}"
    trap 'mv "${_BACKUP}" "${_ORIG}" 2>/dev/null' EXIT

    cmake -DCMAKE_CXX_COMPILER=g++ "${SCRIPT_DIR}"

    # 恢复原始 CMakeLists
    mv "${_BACKUP}" "${_ORIG}"
    trap - EXIT

    echo "编译 GE IR 示例..."
    make -j$(nproc)

    echo ""
    echo "========================================"
    echo "执行 GE IR 调用示例"
    echo "========================================"
    ./test_geir_matmul_bf16 0
    EXAMPLE_RESULT=$?
fi

# ============================================================================
# 输出结果
# ============================================================================
echo ""
echo "========================================"
if [ $EXAMPLE_RESULT -eq 0 ]; then
    echo "执行结果: PASS"
else
    echo "执行结果: FAIL"
fi
echo "========================================"
echo ""

exit $EXAMPLE_RESULT