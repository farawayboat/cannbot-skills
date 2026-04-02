#!/bin/bash
# ============================================================================
# Ascend C Kernel 直调运行脚本
# 编译 → 生成测试数据 → 运行 → 精度验证
#
# 用法：
#   bash run.sh              # 完整流程（含编译）
#   bash run.sh --skip-build # 跳过编译，复用已有产物（代码审查阶段使用）
# ============================================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

# [MODIFY] 替换为实际的算子二进制名称
OP_NAME="add"

SKIP_BUILD=0
if [ "${1}" == "--skip-build" ]; then
    SKIP_BUILD=1
fi

echo "=== [1/4] 设置 CANN 环境 ==="
source "${ASCEND_HOME_PATH}/set_env.sh"

if [ "${SKIP_BUILD}" -eq 1 ]; then
    if [ ! -f "build/${OP_NAME}" ]; then
        echo "ERROR: --skip-build 指定但 build/${OP_NAME} 不存在，请先完整编译。" >&2
        exit 1
    fi
    echo "=== [2/4] 跳过编译（复用已有产物）==="
else
    echo "=== [2/4] 编译 ==="
    mkdir -p build
    cd build
    cmake ..
    make -j4
    cd ..
fi

echo "=== [3/4] 生成测试数据 ==="
cd build
python3 ../scripts/gen_data.py

echo "=== [4/4] 运行 Kernel ==="
rm -f output/output.bin
./${OP_NAME}

echo "=== 精度验证 ==="
python3 ../scripts/verify_result.py output/output.bin output/golden.bin

echo "=== 完成 ==="
