#!/bin/bash
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# quant_matmul_gelu_example 算子 ST 测试执行脚本

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USE_MOCK=""
USE_TORCH=""
BUILD_DIR=""

show_help() {
    echo "Usage: $0 [OPTIONS]"
    echo "  --mock    Mock 模式（CPU golden，无需 NPU）"
    echo "  --real    Real 模式（NPU 执行，默认）"
    echo "  --torch   PyTorch 测试（需 NPU）"
    echo "  --help    显示帮助"
}

while [[ $# -gt 0 ]]; do
    case $1 in
        --mock) USE_MOCK="-DUSE_MOCK=ON"; shift ;;
        --real) USE_MOCK=""; shift ;;
        --torch) USE_TORCH="1"; shift ;;
        --help|-h) show_help; exit 0 ;;
        *) echo "未知参数: $1"; exit 1 ;;
    esac
done

if [ -n "$USE_TORCH" ]; then
    if [ -n "$USE_MOCK" ]; then echo "错误: PyTorch 不支持 Mock"; exit 1; fi
    TORCH_DIR="${SCRIPT_DIR}/torch"
    TORCH_BUILD_DIR="${TORCH_DIR}/build"
    mkdir -p "$TORCH_BUILD_DIR"
    cd "$TORCH_BUILD_DIR"
    TORCH_CMAKE_PATH=$(python3 -c "import torch; print(torch.utils.cmake_prefix_path)" 2>/dev/null)
    if [ -n "$TORCH_CMAKE_PATH" ]; then cmake .. -DCMAKE_PREFIX_PATH="$TORCH_CMAKE_PATH"; else cmake ..; fi
    make -j$(nproc)
    cd "$TORCH_DIR"
    python3 test.py --lib "${TORCH_BUILD_DIR}/libtorch_adapter.so"
    exit $?
fi

if [ -n "$USE_MOCK" ]; then BUILD_DIR="${SCRIPT_DIR}/build-mock"; else BUILD_DIR="${SCRIPT_DIR}/build-real"; fi

echo "========================================"
echo "quant_matmul_gelu_example ST (C++)"
if [ -n "$USE_MOCK" ]; then echo "模式: Mock"; else echo "模式: Real"; fi
echo "========================================"

if [ -z "$USE_MOCK" ]; then
    if [ -z "$ASCEND_HOME_PATH" ]; then echo "警告: ASCEND_HOME_PATH 未设置"; fi
    CUSTOM_OP_LIB_DIR=$(find "${ASCEND_HOME_PATH}/opp/vendors" -path "*quant_matmul_gelu_example_custom/op_api/lib" -type d 2>/dev/null | grep -v "/packages/" | head -1)
    if [ -n "$CUSTOM_OP_LIB_DIR" ]; then export LD_LIBRARY_PATH=${CUSTOM_OP_LIB_DIR}:${LD_LIBRARY_PATH}; fi
fi

mkdir -p "${BUILD_DIR}"
cd "${BUILD_DIR}"
if [ -n "$USE_MOCK" ]; then cmake .. -DUSE_MOCK=ON; else cmake ..; fi
make -j$(nproc)

./test_aclnn_quant_matmul_gelu_example
RESULT=$?

echo ""
if [ $RESULT -eq 0 ]; then echo "测试结果: PASS"; else echo "测试结果: FAIL"; fi
exit $RESULT