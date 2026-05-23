#!/bin/bash
# NPU 设备信息查询脚本
# 用途：查询 NPU 设备型号、数量、健康状态
# 优先使用 npu-smi，不可用时回退到 asys

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

WARNINGS=0
USE_ASYS=false
ASYS_CMD=""

_find_asys() {
    if [ -n "$ASCEND_HOME_PATH" ] && [ -x "$ASCEND_HOME_PATH/tools/ascend_system_advisor/asys/asys" ]; then
        echo "$ASCEND_HOME_PATH/tools/ascend_system_advisor/asys/asys"
    elif command -v asys &> /dev/null; then
        which asys
    fi
}

# 通过 -m 映射检查设备是否存在
_detect_npu_via_npu_smi() {
    command -v npu-smi &> /dev/null || return 1
    local output
    output=$(npu-smi info -m 2>/dev/null) || return 1
    echo "$output" | awk 'NR>1 && $1 ~ /^[0-9]+$/ && $2 ~ /^[0-9]+$/ && $3 !~ /^-$/ && $4 !~ /Mcu|MCU|mcu/' | grep -q .
}

_detect_npu_via_asys() {
    ASYS_CMD=$(_find_asys)
    [ -z "$ASYS_CMD" ] && return 1
    "$ASYS_CMD" health 2>/dev/null | grep -q "Device ID:"
}

echo "================================"
echo "NPU 设备信息查询"
echo "================================"
echo ""

# [1/4] 工具是否能执行
echo -e "${BLUE}[1/4] 检查设备检测工具...${NC}"
if _detect_npu_via_npu_smi; then
    npu_smi_version=$(npu-smi -v 2>/dev/null | head -1 || echo "未知")
    echo -e "${GREEN}✓ npu-smi 可用 (版本: $npu_smi_version)${NC}"
elif _detect_npu_via_asys; then
    USE_ASYS=true
    echo -e "${YELLOW}⚠ npu-smi 不可用或未检测到设备，回退到 asys${NC}"
    echo -e "${GREEN}✓ asys 可用 ($ASYS_CMD)${NC}"
else
    echo -e "${RED}✗ npu-smi 和 asys 均不可用或未检测到设备${NC}"
    echo "  可能原因："
    echo "    1. 未安装 CANN"
    echo "    2. 未 source CANN 环境变量"
    echo "    3. 当前环境不支持 NPU（模拟环境）"
    exit 1
fi

echo ""

# [2/4] 芯片型号（从 -m 输出提取，剔除 MCU）
echo -e "${BLUE}[2/4] 芯片型号...${NC}"
if [ "$USE_ASYS" = false ]; then
    chip_name=$(npu-smi info -m 2>/dev/null | awk 'NR>1 && $1 ~ /^[0-9]+$/ && $3 !~ /^-$/ && $4 !~ /Mcu|MCU|mcu/ {print $4, $5; exit}' | sed 's/ $//')
    echo -e "${GREEN}✓ ${chip_name:-未知}${NC}"
else
    chip_name=$("$ASYS_CMD" info -r status 2>/dev/null | grep "Chip Name" | awk -F'|' '{gsub(/^ +| +$/, "", $3); print $3}' || echo "未知")
    echo -e "${GREEN}✓ $chip_name${NC}"
fi

echo ""

# [3/4] 设备数量（从 -m 输出统计，排除 MCU）
echo -e "${BLUE}[3/4] 设备数量...${NC}"
if [ "$USE_ASYS" = false ]; then
    device_count=$(npu-smi info -m 2>/dev/null | awk 'NR>1 && $1 ~ /^[0-9]+$/ && $3 !~ /^-$/ && $4 !~ /Mcu|MCU|mcu/' | wc -l)
    echo -e "${GREEN}✓ 检测到 ${device_count:-0} 个设备${NC}"
else
    device_count=$("$ASYS_CMD" health 2>/dev/null | grep -c "Device ID:" || echo "0")
    echo -e "${GREEN}✓ 检测到 $device_count 个设备${NC}"
fi

echo ""

# [4/4] 可用设备列表（用 -t health 逐设备查，输出干净可控）
echo -e "${BLUE}[4/4] 可用设备列表...${NC}"
if [ "$USE_ASYS" = false ]; then
    found=0
    npu-smi info -m 2>/dev/null | awk 'NR>1 && $1 ~ /^[0-9]+$/ && $3 !~ /^-$/ && $4 !~ /Mcu|MCU|mcu/ {name=$4; if($5!="") name=name" "$5; print $1, $3, name}' \
    | while read -r npu_id logic_id chip_name; do
        health=$(npu-smi info -t health -i "$npu_id" 2>/dev/null | awk -F: '/Health/ && !/Mcu|MCU/ {gsub(/^[ \t]+|[ \t]+$/, "", $2); print $2; exit}')
        if [ "$health" = "OK" ] || [ "$health" = "Warning" ]; then
            echo -e "${GREEN}✓ Device ${logic_id}: ${chip_name} (${health}, 可用)${NC}"
        else
            echo -e "${RED}✗ Device ${logic_id}: ${chip_name} (${health:-未知}, 不可用)${NC}"
        fi
    done
else
    "$ASYS_CMD" health 2>/dev/null | grep "Device ID:" | while IFS= read -r line; do
        devid=$(echo "$line" | awk -F'|' '{gsub(/^ +| +$/, "", $2); print $2}' | sed 's/Device ID:[[:space:]]*//')
        status=$(echo "$line" | awk -F'|' '{gsub(/^ +| +$/, "", $3); print $3}')
        case "$status" in
            Healthy|Warning)
                echo -e "${GREEN}✓ Device $devid: $status (可用)${NC}" ;;
            *)
                echo -e "${RED}✗ Device $devid: $status (不可用)${NC}" ;;
        esac
    done
fi

echo ""
echo "================================"
echo "查询完成"
echo "================================"
