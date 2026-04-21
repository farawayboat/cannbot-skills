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
# init_operator_project.sh - 初始化算子项目目录结构
#
# 使用：bash init_operator_project.sh <operator_name> [--template matmul|default] [--target-arch <name>]
# 示例：bash init_operator_project.sh softmax0309
# 示例：bash init_operator_project.sh my_mxfp8_eltwise --template matmul
# 示例：bash init_operator_project.sh my_vec --target-arch Ascend910B4
#
# 参数说明：
#   --template matmul   → mxfp8 + eltwise 融合分支（references/matmul_fusion_kernel/），
#                         target_arch 默认 Ascend950（mxfp8 仅该芯片支持）。
#   --template default  → Vector / Reduce / LayerNorm 等通用分支，target_arch 默认空（不约束）。
#   --target-arch <name>  显式指定目标芯片约束（npu-smi Chip Name 格式，如 Ascend950 /
#                         Ascend910B4）；覆盖上述模板默认值。若与当前机器 soc_version 不符，
#                         后续 verify_environment.sh 会把 npu.available 写为 false，各 Agent
#                         自动跳过运行时测试/精度验证/性能采集，编译仍必做。
#
# init 收尾会自动串行调用：
#   bash workflows/scripts/verify_environment.sh <operator_name> [--target-arch <name>]
# 由 verify_env 一次性写定 environment.json，下游流程只需读 npu.available 即可。

set -e

OPERATOR_NAME=""
TEMPLATE="default"
TARGET_ARCH=""
TARGET_ARCH_EXPLICIT=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        --template)
            TEMPLATE="$2"
            shift 2
            ;;
        --target-arch)
            TARGET_ARCH="$2"
            TARGET_ARCH_EXPLICIT=true
            shift 2
            ;;
        --mode)
            # 向后兼容：旧脚本曾有 --mode 参数；
            # matmul 模板现在只支持融合路径，此参数被忽略。
            echo "⚠️  --mode 参数已废弃：matmul 模板现在仅支持融合算子。"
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
    echo "用法: $0 <operator_name> [--template matmul|default] [--target-arch <name>]"
    echo "示例: $0 softmax0309"
    echo "示例: $0 my_mxfp8_div --template matmul"
    exit 1
fi

if [[ "$TEMPLATE" != "matmul" && "$TEMPLATE" != "default" ]]; then
    echo "错误：--template 必须是 matmul 或 default"
    exit 1
fi

# 模板级默认 target_arch（仅在用户未显式指定时生效）
if [ "$TARGET_ARCH_EXPLICIT" = false ]; then
    case "$TEMPLATE" in
        matmul)  TARGET_ARCH="Ascend950" ;;  # mxfp8 仅该芯片支持
        default) TARGET_ARCH="" ;;           # Vector 默认不约束
    esac
fi

# 设置项目根目录
PROJECT_ROOT="operators/${OPERATOR_NAME}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_BASE="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "================================================================"
echo "算子项目初始化"
echo "================================================================"
echo ""
echo "算子名称: ${OPERATOR_NAME}"
echo "项目路径: ${PROJECT_ROOT}"
echo "模板类型: ${TEMPLATE}"
if [ "$TEMPLATE" = "matmul" ]; then
    echo "模板范围: mxfp8 + eltwise 融合算子（仅融合路径）"
fi
if [ -n "$TARGET_ARCH" ]; then
    echo "目标架构: ${TARGET_ARCH}（将透传给 verify_environment.sh，用于 npu.available 复合判定）"
else
    echo "目标架构: 未声明（不做架构匹配约束）"
fi
echo ""

if [ -d "$PROJECT_ROOT" ]; then
    echo "⚠️  警告：项目目录已存在"
    if [ -t 0 ]; then
        read -p "是否继续？（y/n）" -n 1 -r
        echo
        if [[ ! $REPLY =~ ^[Yy]$ ]]; then
            echo "已取消"
            exit 0
        fi
    else
        echo "  非交互模式，自动继续..."
    fi
fi

echo "[1/3] 创建目录结构..."
echo "────────────────────────────────────────────────────────────────"
mkdir -p "${PROJECT_ROOT}/docs"
mkdir -p "${PROJECT_ROOT}/build"
mkdir -p "${PROJECT_ROOT}/test"

echo "✓ docs/      - 文档目录"
echo "✓ build/     - 编译输出目录"
echo "✓ test/      - 测试数据目录"
echo ""

if [ "$TEMPLATE" = "matmul" ]; then
    echo "[2/3] 复制 matmul 融合参考工程..."
    echo "────────────────────────────────────────────────────────────────"

    MATMUL_REF="${PROJECT_BASE}/.opencode/skills/ascendc-direct-invoke-template/references/matmul_fusion_kernel"

    if [ ! -d "$MATMUL_REF" ]; then
        echo "错误：matmul 参考工程不存在: $MATMUL_REF"
        exit 1
    fi

    # 扁平目录结构（无 base/ fused/ 分层），一次性复制整个工程即可
    cp -rT "$MATMUL_REF" "$PROJECT_ROOT"
    echo "✓ 已复制 matmul_fusion_kernel/ → $PROJECT_ROOT"
    echo "  （含 src/ include/{kernel,block,epilogue,tile,tiling,policy,utils}"
    echo "   + common/ + scripts/ + third_party/tensor_api/ + CMakeLists.txt + run.sh）"

    # 可选：把 target 名从样板 matmul_fused_swat 改成算子名
    if [ -f "$PROJECT_ROOT/CMakeLists.txt" ]; then
        sed -i "s/matmul_fused_swat/${OPERATOR_NAME}/g" "$PROJECT_ROOT/CMakeLists.txt"
    fi
    if [ -f "$PROJECT_ROOT/run.sh" ]; then
        sed -i "s/matmul_fused_swat/${OPERATOR_NAME}/g" "$PROJECT_ROOT/run.sh"
    fi

    echo ""
    echo "[3/3] 创建 README.md..."
else
    echo "[2/3] 创建 README.md..."
fi

echo "────────────────────────────────────────────────────────────────"

if [ "$TEMPLATE" = "matmul" ]; then
    cat > "${PROJECT_ROOT}/README.md" << README_EOF
# ${OPERATOR_NAME} 算子

## 基本信息

- **算子名称**：${OPERATOR_NAME}
- **创建时间**：$(date '+%Y-%m-%d %H:%M:%S')
- **开发状态**：开发中
- **模板类型**：matmul（mxfp8 + eltwise 融合）

## 目录结构

\`\`\`
${OPERATOR_NAME}/
├── docs/           # 设计、计划、环境、审查、串讲文档
├── build/          # 编译输出
├── test/           # 测试数据
├── src/            # Host Launcher（matmul_fused_swat.cpp）
├── include/        # Kernel/Block/Tile/Tiling/Epilogue 头文件
├── common/         # 共享工具代码（hardware_constants.h 等）
├── scripts/        # gen_data.py / verify_result.py
├── third_party/    # Tensor API
├── CMakeLists.txt  # 构建脚本（仅 fused target）
└── run.sh          # 一键编译运行脚本
\`\`\`

## 开发进度

- [ ] Phase 0: 环境准备
- [ ] Phase 1: 需求分析与方案设计
- [ ] Phase 2: 算子实现（重点：Epilogue 替换）
- [ ] Phase 3: 全面测试
- [ ] Phase 4-6: 问题处理、总结、文档

## 参考资料

- 设计文档：docs/DESIGN.md（待生成）
- 环境检查：docs/environment.json（待生成）
- MatMul 融合深度指南：skills/ascendc-direct-invoke-template/references/matmul_fusion_guide.md
- 参考工程（扁平）：   skills/ascendc-direct-invoke-template/references/matmul_fusion_kernel/
- Epilogue 替换样例：  include/epilogue/div_epilogue.h 内 [SAMPLE-alt: Mul/Add/Relu/Cast/Div+Relu] 注释
README_EOF
else
    cat > "${PROJECT_ROOT}/README.md" << README_EOF
# ${OPERATOR_NAME} 算子

## 基本信息

- **算子名称**：${OPERATOR_NAME}
- **创建时间**：$(date '+%Y-%m-%d %H:%M:%S')
- **开发状态**：开发中

## 目录结构

\`\`\`
${OPERATOR_NAME}/
├── docs/           # 设计、计划、环境、审查、串讲文档
├── build/          # 编译输出
├── test/           # 测试数据
├── ${OPERATOR_NAME}.asc  # Kernel 实现（待创建）
├── CMakeLists.txt  # 构建脚本（待创建）
├── gen_data.py  # Golden 数据生成（待创建）
└── run.sh          # 运行脚本（待创建）
\`\`\`

## 开发进度

- [ ] Phase 0: 环境准备
- [ ] Phase 1: 需求分析与方案设计
- [ ] Phase 2: 算子实现
- [ ] Phase 3: 全面测试
- [ ] Phase 4-6: 问题处理、总结、文档

## 参考资料

- 设计文档：docs/DESIGN.md（待生成）
- 环境检查：docs/environment.json（待生成）
README_EOF
fi

echo "✓ README.md 已创建"
echo ""
echo "[3/3] 运行环境验证（自动串行调用）..."
echo "────────────────────────────────────────────────────────────────"

VERIFY_SCRIPT="$SCRIPT_DIR/verify_environment.sh"
if [ ! -f "$VERIFY_SCRIPT" ]; then
    echo "❌ 错误：未找到 verify_environment.sh ($VERIFY_SCRIPT)"
    exit 1
fi

VERIFY_ARGS=("$OPERATOR_NAME")
if [ -n "$TARGET_ARCH" ]; then
    VERIFY_ARGS+=(--target-arch "$TARGET_ARCH")
fi

# 允许 verify_env 以非零码返回而不终止本脚本（环境错误会让 verify_env 自己报出来并 exit 1）
set +e
bash "$VERIFY_SCRIPT" "${VERIFY_ARGS[@]}"
VERIFY_RC=$?
set -e

echo ""
echo "================================================================"
if [ $VERIFY_RC -eq 0 ]; then
    echo "✅ 项目初始化完成！environment.json 已生成。"
    echo ""
    echo "下一步：开始设计阶段（Phase 1，Architect Subagent 接管）"
else
    echo "⚠ 项目初始化完成，但环境验证失败（exit=$VERIFY_RC）"
    echo "  请根据上方错误信息修复环境后重跑："
    echo "    bash workflows/scripts/verify_environment.sh ${OPERATOR_NAME}${TARGET_ARCH:+ --target-arch $TARGET_ARCH}"
    exit $VERIFY_RC
fi
echo "================================================================"
