#!/bin/bash
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# Ascend C Kernel 直调运行脚本
# 用法:
#   bash run.sh              # 完整流程（含编译），默认 FP32 32768 元素
#   bash run.sh 1024         # 指定元素数
#   bash run.sh 1024 fp16    # 指定元素数和 dtype
#   bash run.sh --skip-build # 跳过编译
# ----------------------------------------------------------------------------------------------------------
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

OP_NAME="add_custom"

# 解析参数
SKIP_BUILD=0
TOTAL_LENGTH=""
DTYPE=""

for arg in "$@"; do
    case "$arg" in
        --skip-build) SKIP_BUILD=1 ;;
        fp16|FP16|half) DTYPE="fp16" ;;
        fp32|FP32|float) DTYPE="fp32" ;;
        *) TOTAL_LENGTH="$arg" ;;
    esac
done

# 默认值
TOTAL_LENGTH="${TOTAL_LENGTH:-32768}"
DTYPE="${DTYPE:-fp32}"

die() { echo "ERROR: $*" >&2; exit 1; }

echo "=== 参数: total_length=${TOTAL_LENGTH}, dtype=${DTYPE} ==="

echo "=== [1/4] 设置 CANN 环境 ==="
[ -n "${ASCEND_HOME_PATH:-}" ] || die "ASCEND_HOME_PATH 未设置，请先配置 CANN 环境"
source "${ASCEND_HOME_PATH}/set_env.sh" || die "set_env.sh 执行失败"

if [ "${SKIP_BUILD}" -eq 1 ]; then
    [ -f "build/${OP_NAME}" ] || die "--skip-build 指定但 build/${OP_NAME} 不存在，请先完整编译"
    echo "=== [2/4] 跳过编译（复用已有产物）==="
else
    echo "=== [2/4] 编译 ==="
    mkdir -p build
    cd build
    cmake .. || die "cmake 配置失败"
    make -j4  || die "make 编译失败"
    cd ..
fi

echo "=== [3/4] 生成测试数据 ==="
cd build
python3 ../scripts/gen_data.py "${TOTAL_LENGTH}" "${DTYPE}" || die "gen_data.py 执行失败"

echo "=== [4/4] 运行 Kernel ==="
rm -f output/output.bin
"./${OP_NAME}" "${TOTAL_LENGTH}" "${DTYPE}" || die "Kernel 运行失败（exit code $?）"
[ -f output/output.bin ] || die "Kernel 运行后 output.bin 不存在（静默失败）"

echo "=== 精度验证 ==="
python3 ../scripts/verify_result.py output/output.bin output/golden.bin "${DTYPE}" \
    || die "精度验证失败（verify_result.py 返回非零）"

echo "=== 完成 ==="
exit 0
