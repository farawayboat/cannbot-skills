#!/bin/bash
# ============================================================================
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# quant_matmul_gelu_example 算子 aclnn 随机输入调用示例执行脚本
#
# 前置条件：
#   - 算子包已编译并安装：
#       bash ../build.sh --soc=ascend950
#       ./../build/custom_opp_ubuntu_*.run
#   - NPU 设备可用 (Ascend950)
#   - CANN 环境已加载
#
# 用法: bash run.sh [M K N]   (默认 256 256 256)
# ============================================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="${SCRIPT_DIR}/build-eager"

M=${1:-256}
K=${2:-256}
N=${3:-256}

echo "========================================"
echo "quant_matmul_gelu_example aclnn 示例"
echo "  M=${M} K=${K} N=${N}"
echo "========================================"

# [MODIFY] 替换为您的 CANN 环境路径
CANN_SET_ENV="/home/y00949561/Ascend/cann/set_env.sh"
if [ -f "${CANN_SET_ENV}" ]; then
  source "${CANN_SET_ENV}"
  echo "CANN 环境已加载: ${CANN_SET_ENV}"
fi

if [ -z "$ASCEND_HOME_PATH" ]; then
  export ASCEND_HOME_PATH=/usr/local/Ascend/cann
fi
export LD_LIBRARY_PATH=${ASCEND_HOME_PATH}/lib64:${LD_LIBRARY_PATH}

# [MODIFY] 替换 quant_matmul_gelu_example_custom 为您的算子包名
VENDOR_LIB_DIR="${ASCEND_HOME_PATH}/opp/vendors/quant_matmul_gelu_example_custom/op_api/lib"
if [ ! -d "${VENDOR_LIB_DIR}" ]; then
  VENDOR_LIB_DIR=$(find "${ASCEND_HOME_PATH}/opp/vendors" -path "*/quant_matmul_gelu_example_custom/op_api/lib" -type d 2>/dev/null | grep -v "/packages/" | head -1)
fi
if [ -n "${VENDOR_LIB_DIR}" ]; then
  export LD_LIBRARY_PATH=${VENDOR_LIB_DIR}:${LD_LIBRARY_PATH}
fi

# 生成输入与 golden
DATA_DIR="${BUILD_DIR}/data"
python3 "${SCRIPT_DIR}/gen_golden.py" "${M}" "${K}" "${N}" "${DATA_DIR}"

# 构建
mkdir -p "${BUILD_DIR}"
cd "${BUILD_DIR}"
cmake -DCMAKE_CXX_COMPILER=g++ "${SCRIPT_DIR}"
make -j"$(nproc)"

# 运行
echo ""
echo "========================================"
echo "执行 aclnn 调用示例"
echo "========================================"
"${BUILD_DIR}/bin/test_aclnn_quant_matmul_gelu_example" "${M}" "${K}" "${N}" "${DATA_DIR}"
RESULT=$?

echo ""
echo "========================================"
[ $RESULT -eq 0 ] && echo "执行结果: PASS" || echo "执行结果: FAIL"
echo "========================================"
exit $RESULT