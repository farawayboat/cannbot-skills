# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

# ============================================================================
# Ascend C Kernel 直调运行脚本 — probe_broadcast_1x64_8x64
# 验证 MultiDim 广播路径: TK_BROADCAST, float16, input1=[1,64], input2=[8,64]
#
# 用法:
#   bash run.sh              # 完整流程（编译 → 生成数据 → 运行 → 验证）
#   bash run.sh --skip-build # 跳过编译
#   bash run.sh --sim        # 使用 CANN 模拟器运行
#
# 退出码:
#   0  全部步骤成功
#   1  某步骤失败
# ============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

OP_NAME="probe_broadcast_1x64_8x64"
USE_SIM=0

SKIP_BUILD=0
for arg in "$@"; do
    case "$arg" in
        --skip-build) SKIP_BUILD=1 ;;
        --sim)        USE_SIM=1 ;;
    esac
done

die() { echo "ERROR: $*" >&2; exit 1; }

echo "=== [1/4] 设置 CANN 环境 ==="
[ -n "${ASCEND_HOME_PATH:-}" ] || die "ASCEND_HOME_PATH 未设置，请先配置 CANN 环境"
source "${ASCEND_HOME_PATH}/set_env.sh" || die "set_env.sh 执行失败"

if [ "${SKIP_BUILD}" -eq 1 ]; then
    [ -f "build/${OP_NAME}" ] || die "--skip-build 指定但 build/${OP_NAME} 不存在"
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
python3 ../scripts/gen_data.py || die "gen_data.py 执行失败"

echo "=== [4/4] 运行 Kernel ==="
rm -f output/output.bin

if [ "${USE_SIM}" -eq 1 ]; then
    echo "Running with CANN simulator (cannsim)..."
    cannsim record -s Ascend910B -o ./output/sim "./${OP_NAME}" || die "cannsim 运行失败"
    # cannsim 可能输出到 output/sim 目录
    if [ ! -f output/output.bin ] && [ -f output/sim/output.bin ]; then
        cp output/sim/output.bin output/output.bin
    fi
else
    "./${OP_NAME}" || die "Kernel 运行失败（exit code $?）"
fi

[ -f output/output.bin ] || die "Kernel 运行后 output.bin 不存在"

echo "=== 精度验证 ==="
python3 ../scripts/verify_result.py output/output.bin output/golden.bin \
    || die "精度验证失败"

echo "=== 完成 ==="
exit 0
