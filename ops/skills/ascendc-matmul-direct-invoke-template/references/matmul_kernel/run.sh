#!/bin/bash
# ============================================================
# run.sh — 一键编译运行
# [MODIFY] OP_NAME — 修改为你的算子名称
# ============================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# [MODIFY] 算子名称（影响二进制文件名）
OP_NAME="matmul_swat"

die() { echo "ERROR: $*" >&2; exit 1; }

# ---- [1/4] 环境设置 ----
echo "================================================================"
echo "[1/4] CANN 环境设置"
echo "================================================================"
if [ -n "${ASCEND_HOME_PATH:-}" ]; then
    source "$ASCEND_HOME_PATH/set_env.sh" 2>/dev/null || true
    echo "ASCEND_HOME_PATH=$ASCEND_HOME_PATH"
else
    die "ASCEND_HOME_PATH 未设置，请先 source set_env.sh"
fi

# ---- [2/4] 编译 ----
if [ "${1:-}" != "--skip-build" ]; then
    echo ""
    echo "================================================================"
    echo "[2/4] 编译"
    echo "================================================================"
    mkdir -p build
    cd build
    cmake ..
    make -j4
    cd ..
    echo "编译完成: build/${OP_NAME}"
else
    echo "[2/4] 跳过编译 (--skip-build)"
fi

# ---- [3/4] 生成测试数据 ----
echo ""
echo "================================================================"
echo "[3/4] 生成测试数据"
echo "================================================================"
cd scripts
TORCH_DEVICE_BACKEND_AUTOLOAD=0 python3 gen_data.py 128 128 128
cd ..

# 复制数据到 build 目录
cp -r scripts/input scripts/output build/ 2>/dev/null || true
cp scripts/verify_result.py build/ 2>/dev/null || true

# ---- [4/4] 运行提示 ----
echo ""
echo "================================================================"
echo "[4/4] 运行验证"
echo "================================================================"
echo ""
echo "使用 cannsim 仿真验证（小 Shape M=K=N=128）："
echo ""
echo "  cd build"
echo "  # NN 模式 (transA=0, transB=0)"
echo "  cannsim record ./${OP_NAME} -s Ascend950 -u \"128 128 128 0 0\""
echo ""
echo "  # NT 模式 (transA=0, transB=1)"
echo "  cannsim record ./${OP_NAME} -s Ascend950 -u \"128 128 128 0 1\""
echo ""
echo "  # 精度验证"
echo "  python3 verify_result.py"
echo ""
echo "================================================================"
