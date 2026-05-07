#!/bin/bash
# cannsim 仿真执行脚本模板
# 用法: bash run_cannsim.sh <executable> <soc_version> [output_dir]

set -e

# 参数检查
if [ $# -lt 2 ]; then
    echo "Usage: bash run_cannsim.sh <executable> <soc_version> [output_dir]"
    echo "Example: bash run_cannsim.sh test_softmax_v2 Ascend950"
    echo "Example: bash run_cannsim.sh test_softmax_v2 Ascend950 ./cannsim_output"
    exit 1
fi

EXECUTABLE=$1
SOC_VERSION=$2
OUTPUT_DIR=${3:-"./cannsim_output"}

# 检查可执行文件是否存在
if [ ! -f "$EXECUTABLE" ]; then
    echo "Error: Executable file '$EXECUTABLE' not found"
    exit 1
fi

# 检查 cannsim 工具是否可用
if ! command -v cannsim &> /dev/null; then
    echo "Error: cannsim not found. Please configure CANN environment:"
    echo "  source ${ASCEND_HOME_PATH:-\$HOME/Ascend/cann}/set_env.sh"
    exit 1
fi

# 检查 CANN 环境变量
if [ -z "$ASCEND_HOME_PATH" ]; then
    echo "Warning: ASCEND_HOME_PATH not set. Loading environment..."
    # 尝试加载默认路径的环境变量
    if [ -f "$HOME/Ascend/cann/set_env.sh" ]; then
        source "$HOME/Ascend/cann/set_env.sh"
    else
        echo "Error: Cannot find CANN set_env.sh. Please set ASCEND_HOME_PATH manually"
        exit 1
    fi
fi

echo "=========================================="
echo "cannsim 仿真配置"
echo "=========================================="
echo "可执行文件: $EXECUTABLE"
echo "目标芯片  : $SOC_VERSION"
echo "输出目录  : $OUTPUT_DIR"
echo "=========================================="

# 执行 cannsim record
echo "Starting cannsim simulation..."
cannsim record "$EXECUTABLE" \
    -s "$SOC_VERSION" \
    -o "$OUTPUT_DIR" \
    -g

# 检查仿真结果
echo ""
echo "=========================================="
echo "仿真完成，检查输出..."
echo "=========================================="

# 查找最新的仿真输出目录
LATEST_OUTPUT=$(ls -td "$OUTPUT_DIR"/cannsim_* 2>/dev/null | head -1)

if [ -z "$LATEST_OUTPUT" ]; then
    echo "Error: No simulation output found"
    exit 1
fi

echo "最新仿真输出: $LATEST_OUTPUT"

# 检查性能报告
REPORT_FILE="$LATEST_OUTPUT/report/trace_core0.json"
if [ -f "$REPORT_FILE" ]; then
    echo "性能报告已生成: $REPORT_FILE"
    echo ""
    echo "查看报告方法："
    echo "  1. Chrome浏览器: google-chrome $REPORT_FILE"
    echo "  2. cannsim report: cannsim report -e $LATEST_OUTPUT"
else
    echo "Warning: Performance report not found"
fi

# 显示仿真日志摘要
LOG_FILE="$LATEST_OUTPUT/cannsim.log"
if [ -f "$LOG_FILE" ]; then
    echo ""
    echo "仿真日志摘要（最后20行）:"
    tail -20 "$LOG_FILE"
fi

echo ""
echo "=========================================="
echo "仿真执行完成"
echo "=========================================="

# 说明：
# 1. 此脚本用于简化 cannsim 执行流程
# 2. 支持的芯片型号：Ascend950, Ascend910B, Ascend910 等
# 3. -g 参数自动生成性能报告
# 4. 输出目录默认为 ./cannsim_output，可自定义