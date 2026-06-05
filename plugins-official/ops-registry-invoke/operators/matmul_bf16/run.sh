#!/bin/bash
# ----------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# Build + generate data + run + verify for matmul_bf16 direct-invoke sample.
#
# Usage:
#   bash run.sh                      # 默认 M=K=N=256
#   bash run.sh M K N                # 指定 shape
#   bash run.sh --skip-build ...     # 复用已有编译产物
# ----------------------------------------------------------------------------
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

# [MODIFY N1] 算子二进制名称
OP_NAME="matmul_bf16_custom"

SKIP_BUILD=0
if [ "${1:-}" == "--skip-build" ]; then
    SKIP_BUILD=1
    shift
fi

# 默认形状 256×256×256（迭代一基本功能验证）
M="${1:-256}"
K="${2:-256}"
N="${3:-256}"

# matmul_bf16 仅支持 transA=false, transB=true，固定传参
TRANS_A="false"
TRANS_B="true"

die() { echo "ERROR: $*" >&2; exit 1; }

echo "=== [1/4] 设置 CANN 环境 ==="
if [ -n "${ASCEND_HOME_PATH:-}" ]; then
    source "${ASCEND_HOME_PATH}/set_env.sh" || die "set_env.sh 执行失败"
elif [ -f "/home/y00949561/Ascend/cann/set_env.sh" ]; then
    source /home/y00949561/Ascend/cann/set_env.sh || die "set_env.sh 执行失败"
else
    die "ASCEND_HOME_PATH 未设置且默认 CANN 环境不存在"
fi

echo "=== [1.5] 拉取 tensor_api 依赖 ==="
if [ ! -d "third_party/tensor_api/include/tensor_api" ]; then
    echo "tensor_api 未拉取，正在从 gitcode.com 拉取 ops-tensor..."
    git clone --depth 1 https://gitcode.com/cann/ops-tensor.git /tmp/ops-tensor || die "ops-tensor 拉取失败"
    cp -r /tmp/ops-tensor/include/tensor_api third_party/tensor_api/ || die "tensor_api 复制失败"
    cp -r /tmp/ops-tensor/impl/tensor_api third_party/tensor_api/ || die "tensor_api impl 复制失败"
    rm -rf /tmp/ops-tensor
    echo "tensor_api 拉取完成"
else
    echo "tensor_api 已存在，跳过拉取"
fi

if [ "${SKIP_BUILD}" -eq 1 ]; then
    [ -f "build/${OP_NAME}" ] || die "--skip-build 指定但 build/${OP_NAME} 不存在"
    echo "=== [2/4] 跳过编译（复用已有产物）==="
else
    echo "=== [2/4] 编译 ==="
    mkdir -p build
    cmake -S "${SCRIPT_DIR}" -B "${SCRIPT_DIR}/build" || die "cmake 配置失败"
    cmake --build "${SCRIPT_DIR}/build" --parallel "$(nproc 2>/dev/null || echo 4)" || die "编译失败"
fi

echo "=== [3/4] 生成测试数据 (M=${M} K=${K} N=${N} transB=${TRANS_B}) ==="
cd build
python3 ../scripts/gen_data.py "${M}" "${K}" "${N}" "${TRANS_A}" "${TRANS_B}" || die "gen_data.py 执行失败"

echo "=== [4/4] 运行 Kernel ==="
rm -f output/output.bin
"./${OP_NAME}" "${M}" "${K}" "${N}" "${TRANS_A}" "${TRANS_B}" || die "Kernel 运行失败 (exit $?)"
[ -f output/output.bin ] || die "Kernel 运行后 output/output.bin 不存在"

echo "=== 精度验证 ==="
python3 ../scripts/verify_result.py "${M}" "${N}" || die "精度验证失败"

echo "=== 完成 ==="
exit 0