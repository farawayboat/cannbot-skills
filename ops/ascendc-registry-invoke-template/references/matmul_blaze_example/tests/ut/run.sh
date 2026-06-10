#!/bin/bash
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# quant_matmul_gelu_example 算子 UT 测试执行脚本

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="${SCRIPT_DIR}/build"
CLEAN_BUILD=true
VERBOSE=""
RUN_OP_HOST=true
RUN_OP_API=true

show_help() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "UT 测试（单元测试）：测试 Tiling、InferShape、op_api 逻辑"
    echo ""
    echo "Options:"
    echo "  -c, --clean      清理构建目录（默认: true）"
    echo "  -v, --verbose    显示详细输出"
    echo "  --ophost         仅运行 op_host 测试"
    echo "  --opapi          仅运行 op_api 测试"
    echo "  -h, --help       显示帮助信息"
}

while [[ $# -gt 0 ]]; do
    case $1 in
        -c|--clean)
            if [ "$2" = "false" ]; then CLEAN_BUILD=false; shift 2; else CLEAN_BUILD=true; shift; fi ;;
        -v|--verbose) VERBOSE="VERBOSE=1"; shift ;;
        --ophost) RUN_OP_HOST=true; RUN_OP_API=false; shift ;;
        --opapi) RUN_OP_HOST=false; RUN_OP_API=true; shift ;;
        -h|--help) show_help; exit 0 ;;
        *) echo "未知参数: $1"; show_help; exit 1 ;;
    esac
done

echo "========================================"
echo "quant_matmul_gelu_example 算子 UT 测试"
echo "========================================"
echo "清理构建: ${CLEAN_BUILD}"
echo "测试范围: op_host=${RUN_OP_HOST}, op_api=${RUN_OP_API}"
echo "========================================"

if ! command -v cmake &> /dev/null; then echo "错误: 未找到 cmake"; exit 1; fi
if ! command -v g++ &> /dev/null; then echo "错误: 未找到 g++"; exit 1; fi

if [ -z "$ASCEND_HOME_PATH" ]; then
    echo "警告: 未设置 ASCEND_HOME_PATH"
    export ASCEND_HOME_PATH=/home/developer/Ascend/cann
fi
export LD_LIBRARY_PATH=${ASCEND_HOME_PATH}/lib64:${LD_LIBRARY_PATH}

if [ "$CLEAN_BUILD" = true ]; then rm -rf "${BUILD_DIR}"; fi
mkdir -p "${BUILD_DIR}"

cd "${BUILD_DIR}"
cmake .. ${VERBOSE}
if [ $? -ne 0 ]; then echo "错误: CMake 配置失败"; exit 1; fi

make -j$(nproc) ${VERBOSE}
if [ $? -ne 0 ]; then echo "错误: 编译失败"; exit 1; fi

echo "========================================"
echo "执行 UT 测试"
echo "========================================"

FAILED_TESTS=()
PASSED_TESTS=()

if [ "$RUN_OP_HOST" = true ]; then
    cd "${BUILD_DIR}/op_host"
    if [ ! -f "./quant_matmul_gelu_example_op_host_ut" ]; then
        FAILED_TESTS+=("op_host")
    else
        if ./quant_matmul_gelu_example_op_host_ut; then PASSED_TESTS+=("op_host"); else FAILED_TESTS+=("op_host"); fi
    fi
fi

if [ "$RUN_OP_API" = true ]; then
    cd "${BUILD_DIR}/op_api"
    if [ ! -f "./quant_matmul_gelu_example_op_api_ut" ]; then
        FAILED_TESTS+=("op_api")
    else
        if ./quant_matmul_gelu_example_op_api_ut; then PASSED_TESTS+=("op_api"); else FAILED_TESTS+=("op_api"); fi
    fi
fi

echo ""
echo "========================================"
if [ ${#FAILED_TESTS[@]} -gt 0 ]; then
    echo "测试结果: FAIL"
    exit 1
else
    echo "测试结果: PASS"
    exit 0
fi