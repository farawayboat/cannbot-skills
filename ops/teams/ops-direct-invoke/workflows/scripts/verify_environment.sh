# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

#!/bin/bash
# verify_environment.sh - 验证 Ascend C 开发环境并保存结果（JSON 格式）
# 使用：bash verify_environment.sh <operator_name> [--target-arch <name>]
# 示例：bash verify_environment.sh softmax0309
# 示例：bash verify_environment.sh my_mxfp8_div --target-arch Ascend950
#
# 输出字段（environment.json 中 NPU 相关部分）：
#   npu_available     **复合位**：硬件位（npu-smi 可用）AND
#                     （target_arch 为空 OR npu_soc_version == target_arch）。
#                     为 false 时，各 Agent 自动跳过运行时测试 / 精度验证 / 性能采集，
#                     仅保留编译；下游无需任何额外公式判定。
#   npu_device_count  NPU 卡数（硬件未就绪时为 0）
#   npu_soc_version   npu-smi -t board 的 Chip Name，如 Ascend950 / Ascend910B4
#   npu_target_arch   init 时透传的目标芯片约束（来自 --target-arch）；空串表示不约束。
#                     仅作"为什么 npu_available=false"的调试信息，不再是运行时判据。
#
# 注意：target_arch 与 bisheng 编译器 --npu-arch=dav-xxxx 代号不同，此处按 npu-smi Chip Name
#       字符串比较（例如 target_arch=Ascend950 匹配 soc_version=Ascend950）。

set -e

OPERATOR_NAME=""
TARGET_ARCH=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --target-arch)
            TARGET_ARCH="$2"
            shift 2
            ;;
        -*)
            echo "未知选项: $1"
            exit 1
            ;;
        *)
            if [ -z "$OPERATOR_NAME" ]; then
                OPERATOR_NAME="$1"
            fi
            shift
            ;;
    esac
done

if [ -z "$OPERATOR_NAME" ]; then
    echo "用法: $0 <operator_name> [--target-arch <name>]"
    echo "示例: $0 softmax0309"
    echo "示例: $0 my_mxfp8_div --target-arch Ascend950"
    exit 1
fi

# 设置保存路径
SAVE_DIR="operators/${OPERATOR_NAME}/docs"
SAVE_FILE="${SAVE_DIR}/environment.json"

# 检查项目是否已初始化
if [ ! -d "$SAVE_DIR" ]; then
    echo "❌ 错误：项目目录不存在"
    echo ""
    echo "请先运行项目初始化："
    echo "  bash workflows/scripts/init_operator_project.sh ${OPERATOR_NAME}"
    exit 1
fi

echo "================================================================"
echo "Ascend C 开发环境验证"
echo "================================================================"
echo ""
echo "算子名称: ${OPERATOR_NAME}"
echo "保存路径: ${SAVE_FILE}"
echo ""

ERRORS=0
WARNINGS=0

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# 用数组收集 JSON 数据
declare -A ENV_DATA

# 辅助函数
error() {
    echo -e "${RED}❌ $1${NC}"
    ERRORS=$((ERRORS + 1))
}

warning() {
    echo -e "${YELLOW}⚠ $1${NC}"
    WARNINGS=$((WARNINGS + 1))
}

success() {
    echo -e "${GREEN}✓ $1${NC}"
}

# JSON 转义函数
json_escape() {
    local str="$1"
    str="${str//\\/\\\\}"  # 反斜杠
    str="${str//\"/\\\"}"  # 双引号
    str="${str//$'\n'/\\n}" # 换行
    str="${str//$'\r'/\\r}" # 回车
    str="${str//$'\t'/\\t}" # 制表符
    echo "$str"
}

# 收集环境信息
collect_env_info() {
    # --- 自动检测/纠正 ASCEND_HOME_PATH ---
    detect_ascend_home() {
        # 优先级 1: 环境变量已设置且目录存在 → 直接使用
        if [ -n "$ASCEND_HOME_PATH" ] && [ -d "$ASCEND_HOME_PATH" ]; then
            return
        fi

        # 优先级 2: 环境变量已设置但目录不存在 → 尝试纠正
        if [ -n "$ASCEND_HOME_PATH" ]; then
            echo "  ⚠ ASCEND_HOME_PATH=$ASCEND_HOME_PATH 目录不存在，尝试自动纠正..."
            local base_parent
            base_parent=$(dirname "$ASCEND_HOME_PATH")
            if [ -d "$base_parent" ]; then
                local corrected
                corrected=$(ls -d "${base_parent}"/cann* 2>/dev/null | head -1)
                if [ -n "$corrected" ]; then
                    export ASCEND_HOME_PATH="$corrected"
                    echo "  ✓ 已纠正为: $ASCEND_HOME_PATH"
                    return
                fi
            fi
        fi

        # 优先级 3: 环境变量为空 → 按优先级自动发现
        if [ -d "$HOME/Ascend/cann" ]; then
            export ASCEND_HOME_PATH="$HOME/Ascend/cann"
            echo "  ✓ 自动发现: ASCEND_HOME_PATH=$ASCEND_HOME_PATH"
        elif ls -d /usr/local/Ascend/cann-* 1>/dev/null 2>&1; then
            export ASCEND_HOME_PATH=$(ls -d /usr/local/Ascend/cann-* | head -1)
            echo "  ✓ 自动发现: ASCEND_HOME_PATH=$ASCEND_HOME_PATH"
        elif [ -d "/usr/local/Ascend/cann" ]; then
            export ASCEND_HOME_PATH="/usr/local/Ascend/cann"
            echo "  ✓ 自动发现: ASCEND_HOME_PATH=$ASCEND_HOME_PATH"
        fi
    }

    detect_ascend_home
    echo ""

    # 1. 检查环境变量
    echo "[1/7] 检查环境变量..."
    echo "────────────────────────────────────────────────────────────────"

    if [ -z "$ASCEND_HOME_PATH" ]; then
        error "ASCEND_HOME_PATH 未设置"
        ENV_DATA[ascend_home_path]=""
        ENV_DATA[ascend_home_path_valid]="false"

        echo ""
        echo "  解决方法："
        echo "  export ASCEND_HOME_PATH=/home/developer/Ascend/cann"
        echo "  或"
        echo "  source /home/developer/Ascend/ascend-toolkit/set_env.sh"
        echo ""
    else
        success "ASCEND_HOME_PATH = $ASCEND_HOME_PATH"
        ENV_DATA[ascend_home_path]="$(json_escape "$ASCEND_HOME_PATH")"
        ENV_DATA[ascend_home_path_valid]="true"
    fi
    
    # 2. 检查 CANN 安装
    echo ""
    echo "[2/7] 检查 CANN 安装..."
    echo "────────────────────────────────────────────────────────────────"
    
    if [ -d "$ASCEND_HOME_PATH" ]; then
        success "CANN 目录存在"
        ENV_DATA[cann_dir_exists]="true"
        
        # 提取版本号
        CANN_VERSION=$(basename "$ASCEND_HOME_PATH" | sed 's/cann-//' | sed 's/-beta//')
        ENV_DATA[cann_version]="$(json_escape "$CANN_VERSION")"
    else
        error "CANN 目录不存在: $ASCEND_HOME_PATH"
        ENV_DATA[cann_dir_exists]="false"
    fi
    
    if [ -d "$ASCEND_HOME_PATH/aarch64-linux" ]; then
        success "aarch64-linux 目录存在"
        ENV_DATA[aarch64_dir_exists]="true"
        ENV_DATA[arch_dir]="aarch64-linux"
    elif [ -d "$ASCEND_HOME_PATH/x86_64-linux" ]; then
        success "x86_64-linux 目录存在"
        ENV_DATA[aarch64_dir_exists]="true"
        ENV_DATA[arch_dir]="x86_64-linux"
    else
        error "架构目录不存在"
        ENV_DATA[aarch64_dir_exists]="false"
    fi
    
    # 3. 检查编译器
    echo ""
    echo "[3/7] 检查 Ascend C 编译器..."
    echo "────────────────────────────────────────────────────────────────"
    
    ARCH_DIR="${ENV_DATA[arch_dir]:-aarch64-linux}"
    COMPILER_PATH="$ASCEND_HOME_PATH/$ARCH_DIR/ccec_compiler/bin/bisheng"
    
    if [ -f "$COMPILER_PATH" ]; then
        success "编译器存在: bisheng"
        ENV_DATA[bisheng_path]="$(json_escape "$COMPILER_PATH")"
        ENV_DATA[bisheng_exists]="true"
        
        if [ -x "$COMPILER_PATH" ]; then
            success "编译器可执行"
            ENV_DATA[bisheng_executable]="true"
        else
            error "编译器不可执行"
            ENV_DATA[bisheng_executable]="false"
        fi
    else
        error "编译器不存在: bisheng"
        ENV_DATA[bisheng_path]=""
        ENV_DATA[bisheng_exists]="false"
    fi
    
    # 4. 检查头文件
    echo ""
    echo "[4/7] 检查头文件..."
    echo "────────────────────────────────────────────────────────────────"
    
    HEADER_PATHS=(
        "$ASCEND_HOME_PATH/$ARCH_DIR/ascendc/include/basic_api/kernel_operator.h"
        "$ASCEND_HOME_PATH/$ARCH_DIR/asc/include/kernel_operator.h"
        "$ASCEND_HOME_PATH/$ARCH_DIR/include/ascendc/basic_api/kernel_operator.h"
        "$ASCEND_HOME_PATH/include/kernel_operator.h"
    )
    
    HEADER_FOUND=false
    HEADER_PATH=""
    
    for path in "${HEADER_PATHS[@]}"; do
        if [ -f "$path" ]; then
            HEADER_PATH="$path"
            HEADER_FOUND=true
            break
        fi
    done
    
    if [ "$HEADER_FOUND" = true ]; then
        success "头文件存在: kernel_operator.h"
        ENV_DATA[kernel_operator_h]="$(json_escape "$HEADER_PATH")"
        ENV_DATA[header_exists]="true"
    else
        error "头文件不存在: kernel_operator.h"
        ENV_DATA[kernel_operator_h]=""
        ENV_DATA[header_exists]="false"
    fi
    
    # 5. 检查库文件
    echo ""
    echo "[5/7] 检查库文件..."
    echo "────────────────────────────────────────────────────────────────"
    
    LIB_REGISTER="$ASCEND_HOME_PATH/lib64/libregister.so"
    LIB_ACL="$ASCEND_HOME_PATH/lib64/libascendcl.so"
    LIBS_OK=true
    
    if [ -f "$LIB_REGISTER" ]; then
        success "libregister.so 存在"
        ENV_DATA[libregister_so]="$(json_escape "$LIB_REGISTER")"
    else
        error "libregister.so 不存在"
        ENV_DATA[libregister_so]=""
        LIBS_OK=false
    fi
    
    if [ -f "$LIB_ACL" ]; then
        success "libascendcl.so 存在"
        ENV_DATA[libascendcl_so]="$(json_escape "$LIB_ACL")"
    else
        error "libascendcl.so 不存在"
        ENV_DATA[libascendcl_so]=""
        LIBS_OK=false
    fi
    
    ENV_DATA[all_libs_exist]="$LIBS_OK"
    
    # 6. 检查 asc-devkit
    echo ""
    echo "[6/7] 检查 asc-devkit..."
    echo "────────────────────────────────────────────────────────────────"
    
    ASC_DEVKIT_PATH="asc-devkit"
    if [ -d "$ASC_DEVKIT_PATH" ]; then
        success "asc-devkit 目录存在"
        ENV_DATA[asc_devkit_path]="$(json_escape "$ASC_DEVKIT_PATH")"
        ENV_DATA[asc_devkit_exists]="true"
        
        # 检查 API 文档
        if [ -d "$ASC_DEVKIT_PATH/docs/api" ]; then
            success "API 文档目录存在"
            ENV_DATA[api_docs_exist]="true"
        else
            warning "API 文档目录不存在"
            ENV_DATA[api_docs_exist]="false"
        fi
        
        # 检查 CMake 配置
        if [ -d "$ASC_DEVKIT_PATH/cmake" ]; then
            success "CMake 配置目录存在"
            ENV_DATA[cmake_config_exists]="true"
        else
            warning "CMake 配置目录不存在"
            ENV_DATA[cmake_config_exists]="false"
        fi
        
        # 统计示例数量
        EXAMPLES_COUNT=$(find "$ASC_DEVKIT_PATH/examples" -type f -name "*.asc" 2>/dev/null | wc -l)
        if [ "$EXAMPLES_COUNT" -gt 0 ]; then
            success "找到 $EXAMPLES_COUNT 个示例"
            ENV_DATA[examples_count]="$EXAMPLES_COUNT"
        else
            warning "未找到示例文件"
            ENV_DATA[examples_count]="0"
        fi
    else
        error "asc-devkit 目录不存在"
        ENV_DATA[asc_devkit_path]=""
        ENV_DATA[asc_devkit_exists]="false"
    fi
    
    # 7. 检查 NPU 设备（可选）
    echo ""
    echo "[7/7] 检查 NPU 设备..."
    echo "────────────────────────────────────────────────────────────────"

    NPU_DEVICE_COUNT=0
    NPU_SOC_VERSION=""
    NPU_HW_OK=false   # 硬件位（仅 npu-smi 通）
    if command -v npu-smi &> /dev/null; then
        if npu-smi info &> /dev/null; then
            NPU_DEVICE_COUNT=$(npu-smi info -l 2>/dev/null | grep "Total Count" | sed 's/.*: //' | tr -d '[:space:]')
            if [ -z "$NPU_DEVICE_COUNT" ] || ! [[ "$NPU_DEVICE_COUNT" =~ ^[0-9]+$ ]]; then
                NPU_DEVICE_COUNT=$(npu-smi info -l 2>/dev/null | grep -c "NPU ID" || echo "0")
            fi

            # 提取 Chip Name（soc_version，如 Ascend950 / Ascend910B4 等；
            # 注意：这与 bisheng 编译器 --npu-arch=dav-xxxx 代号不同）
            NPU_SOC_VERSION=$(npu-smi info -t board -i 0 2>/dev/null \
                | grep -i "Chip Name" | head -1 | sed 's/.*: *//' | tr -d '[:space:]')

            NPU_HW_OK=true
            if [ -n "$NPU_SOC_VERSION" ]; then
                success "NPU 硬件可用，检测到 ${NPU_DEVICE_COUNT} 张卡，soc_version=${NPU_SOC_VERSION}"
            else
                success "NPU 硬件可用，检测到 ${NPU_DEVICE_COUNT} 张卡（未能解析 Chip Name）"
            fi
        else
            warning "NPU 设备不可用（可继续开发，但无法运行测试）"
        fi
    else
        warning "npu-smi 命令不存在（可继续开发，但无法运行测试）"
    fi

    # 复合判定：硬件位 AND (target_arch 空 OR soc_version == target_arch)
    # target_arch 由 init_operator_project.sh 按 --template 选定默认值后透传。
    # clamp 后的结果就是下游唯一的"是否跑运行时"判据。
    NPU_AVAILABLE="false"
    if [ "$NPU_HW_OK" = true ]; then
        if [ -z "$TARGET_ARCH" ]; then
            NPU_AVAILABLE="true"
        elif [ "$NPU_SOC_VERSION" = "$TARGET_ARCH" ]; then
            NPU_AVAILABLE="true"
        else
            warning "npu_available clamp 为 false：soc_version='${NPU_SOC_VERSION}' ≠ target_arch='${TARGET_ARCH}'"
            warning "  → 下游将跳过运行时测试 / 精度验证 / 性能采集，仅保留编译。"
        fi
    fi

    ENV_DATA[npu_available]="$NPU_AVAILABLE"
    ENV_DATA[npu_device_count]="${NPU_DEVICE_COUNT:-0}"
    ENV_DATA[npu_soc_version]="$(json_escape "$NPU_SOC_VERSION")"
    ENV_DATA[npu_target_arch]="$(json_escape "$TARGET_ARCH")"
}

# 生成 JSON 文件
generate_json() {
    cat > "$SAVE_FILE" << EOF
{
  "check_time": "$(date -Iseconds)",
  "operator": "${OPERATOR_NAME}",
  "environment": {
    "ascend_home_path": "${ENV_DATA[ascend_home_path]}",
    "ascend_home_path_valid": ${ENV_DATA[ascend_home_path_valid]},
    "cann_dir_exists": ${ENV_DATA[cann_dir_exists]},
    "cann_version": "${ENV_DATA[cann_version]}",
    "arch_dir": "${ENV_DATA[arch_dir]}",
    "aarch64_dir_exists": ${ENV_DATA[aarch64_dir_exists]},
    "bisheng_path": "${ENV_DATA[bisheng_path]}",
    "bisheng_exists": ${ENV_DATA[bisheng_exists]},
    "bisheng_executable": ${ENV_DATA[bisheng_executable]},
    "kernel_operator_h": "${ENV_DATA[kernel_operator_h]}",
    "header_exists": ${ENV_DATA[header_exists]},
    "libregister_so": "${ENV_DATA[libregister_so]}",
    "libascendcl_so": "${ENV_DATA[libascendcl_so]}",
    "all_libs_exist": ${ENV_DATA[all_libs_exist]},
    "asc_devkit_path": "${ENV_DATA[asc_devkit_path]}",
    "asc_devkit_exists": ${ENV_DATA[asc_devkit_exists]},
    "api_docs_exist": ${ENV_DATA[api_docs_exist]},
    "cmake_config_exists": ${ENV_DATA[cmake_config_exists]},
    "examples_count": ${ENV_DATA[examples_count]},
    "npu_available": ${ENV_DATA[npu_available]},
    "npu_device_count": ${ENV_DATA[npu_device_count]},
    "npu_soc_version": "${ENV_DATA[npu_soc_version]}",
    "npu_target_arch": "${ENV_DATA[npu_target_arch]}"
  },
  "validation": {
    "all_passed": $([ $ERRORS -eq 0 ] && echo "true" || echo "false"),
    "error_count": $ERRORS,
    "warning_count": $WARNINGS
  }
}
EOF
}

# 主流程
collect_env_info
generate_json

# 输出总结
echo ""
echo "================================================================"
echo "验证结果"
echo "================================================================"

if [ $ERRORS -eq 0 ]; then
    echo -e "${GREEN}✓ 环境验证通过！${NC}"
    echo ""
    echo "环境检查结果已保存到："
    echo "  ${SAVE_FILE}"
    echo ""
    echo "后续步骤："
    echo "  1. 开始 Phase 1：需求分析与方案设计"
    echo "  2. 生成设计文档：docs/DESIGN.md"
else
    echo -e "${RED}✗ 环境验证失败${NC}"
    echo ""
    echo "错误数量：$ERRORS"
    echo "警告数量：$WARNINGS"
    echo ""
    echo "请根据上述错误信息修复环境配置后重试。"
    exit 1
fi
