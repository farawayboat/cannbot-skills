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
# init_operator_project.sh - 初始化 catlass 算子项目目录结构
# 使用：bash init_operator_project.sh <operator_name>
# 示例：bash init_operator_project.sh catlass_matmul_add

set -e

OPERATOR_NAME=${1:-""}
if [ -z "$OPERATOR_NAME" ]; then
    echo "用法: $0 <operator_name>"
    echo "示例: $0 catlass_matmul_add"
    exit 1
fi

# catlass 命名校验（强制）
case "$OPERATOR_NAME" in
    *catlass*) ;;
    *)
        echo "❌ 错误：算子名称 '$OPERATOR_NAME' 不含 'catlass' 子串"
        echo ""
        echo "catlass 算子的命名约定（snake_case）必须包含 catlass 子串。"
        echo "示例：catlass_matmul_add、catlass_fused_gemm_bias、catlass_quant_matmul"
        exit 1
        ;;
esac

PROJECT_ROOT="operators/${OPERATOR_NAME}"

echo "================================================================"
echo "Catlass 算子项目初始化"
echo "================================================================"
echo ""
echo "算子名称: ${OPERATOR_NAME}"
echo "项目路径: ${PROJECT_ROOT}"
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
mkdir -p "${PROJECT_ROOT}/op_host"
mkdir -p "${PROJECT_ROOT}/op_kernel"
mkdir -p "${PROJECT_ROOT}/scripts"

echo "✓ docs/      - 文档目录（DESIGN.md / PLAN.md / REVIEW.md / WALKTHROUGH.md / environment.json）"
echo "✓ build/     - 编译输出目录"
echo "✓ test/      - 测试数据目录"
echo "✓ op_host/   - host 侧 ACL 框架与 Tiling"
echo "✓ op_kernel/ - device 侧 catlass 拼装与 kernel 入口"
echo "✓ scripts/   - gen_data.py / golden.py / verify_result.py"
echo ""

echo "[2/3] 创建 README.md..."
echo "────────────────────────────────────────────────────────────────"
cat > "${PROJECT_ROOT}/README.md" << README_EOF
# ${OPERATOR_NAME} 算子（catlass 直调）

## 基本信息

- **算子名称**：${OPERATOR_NAME}
- **创建时间**：$(date '+%Y-%m-%d %H:%M:%S')
- **开发模式**：catlass 直调
- **开发状态**：开发中

## 目录结构

\`\`\`
${OPERATOR_NAME}/
├── docs/                # 设计、计划、环境、审查、串讲文档
├── build/               # 编译输出
├── test/                # 测试数据
├── op_host/
│   ├── ${OPERATOR_NAME}_tiling.h   # TilingData POD（host/kernel 共用）
│   └── ${OPERATOR_NAME}.asc        # main + ACL + Tiling
├── op_kernel/
│   └── ${OPERATOR_NAME}.asc        # catlass 拼装 + kernel 入口
├── scripts/
│   ├── gen_data.py
│   ├── golden.py
│   └── verify_result.py
├── CMakeLists.txt       # 含 catlass 编译选项注入（待创建）
└── run.sh               # 端到端跑脚本（待创建）
\`\`\`

## catlass 关键编译选项（待写入 CMakeLists.txt）

\`\`\`cmake
target_compile_options(<kernel_target> PRIVATE
    \$<\$<COMPILE_LANGUAGE:ASC>:-I\${CMAKE_SOURCE_DIR}/../../catlass/include>
    \$<\$<COMPILE_LANGUAGE:ASC>:-DCATLASS_ARCH=<架构号>>  # 220 / 100
)
# 量化算子追加：BUILD_CATLASS_MODULE=ON
\`\`\`

## 开发进度

- [ ] Step 1: 环境检查 + catlass 命名校验 + catlass 源码就绪
- [ ] Step 2: 设计（含 catlass 选型表）
- [ ] Step 2.5: 设计串讲
- [ ] Step 3: 实现（op_host + op_kernel）
- [ ] Step 4: 审查（catlass C1–C11）
- [ ] Step 5: 修复（如需）
- [ ] Step 6: 性能验收

## 参考资料

- 设计文档：docs/DESIGN.md（待生成）
- 环境检查：docs/environment.json（待生成）
- catlass 源码：./catlass/include、./catlass/examples、./catlass/docs
README_EOF

echo "✓ README.md 已创建"
echo ""

echo "[3/3] 后续步骤..."
echo "────────────────────────────────────────────────────────────────"
echo ""
echo "✅ 项目初始化完成！"
echo ""
echo "下一步操作："
if [ -f "workflows/scripts/verify_environment.sh" ]; then
    echo "  1. 运行环境验证："
    echo "     bash workflows/scripts/verify_environment.sh ${OPERATOR_NAME}"
    echo "  2. 检查 catlass 源码就绪："
    echo "     bash workflows/scripts/verify_catlass_ready.sh"
else
    _script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    echo "  1. 运行环境验证："
    echo "     bash ${_script_dir}/verify_environment.sh ${OPERATOR_NAME}"
    echo "  2. 检查 catlass 源码就绪："
    echo "     bash ${_script_dir}/verify_catlass_ready.sh"
fi
echo ""
echo "  3. 开始设计阶段（Step 2）"
echo ""
echo "================================================================"
