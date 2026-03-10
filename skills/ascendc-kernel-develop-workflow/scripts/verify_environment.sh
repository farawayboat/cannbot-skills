#!/bin/bash
# verify_environment.sh - 验证 Ascend C 开发环境
# 使用：bash .opencode/skills/ascendc-kernel-develop-workflow/scripts/verify_environment.sh

set -e

echo "================================================================"
echo "Ascend C 开发环境验证"
echo "================================================================"
echo ""

ERRORS=0
WARNINGS=0

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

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

# 1. 检查环境变量
echo "[1/7] 检查环境变量..."
echo "────────────────────────────────────────────────────────────────"

if [ -z "$ASCEND_HOME_PATH" ]; then
    error "ASCEND_HOME_PATH 未设置"
    echo ""
    echo "  解决方法："
    echo "  export ASCEND_HOME_PATH=/home/developer/Ascend/cann"
    echo "  或"
    echo "  source /home/developer/Ascend/ascend-toolkit/set_env.sh"
    echo ""
    
    # 尝试检测可能的 CANN 路径
    DETECTED_PATH=""
    if [ -d "/home/developer/Ascend/cann" ]; then
        DETECTED_PATH="/home/developer/Ascend/cann"
    elif [ -d "$HOME/Ascend/cann" ]; then
        DETECTED_PATH="$HOME/Ascend/cann"
    elif [ -d "/usr/local/Ascend/cann" ]; then
        DETECTED_PATH="/usr/local/Ascend/cann"
    fi
    
    if [ -n "$DETECTED_PATH" ]; then
        warning "检测到可能的 CANN 路径: $DETECTED_PATH"
        echo "  建议执行: export ASCEND_HOME_PATH=$DETECTED_PATH"
    fi
else
    success "ASCEND_HOME_PATH = $ASCEND_HOME_PATH"
    
    # 检查是否是错误的环境变量名
    if [ -n "$ASCEND_HOME" ]; then
        warning "检测到 ASCEND_HOME（错误的环境变量名）"
        echo "  应该使用: ASCEND_HOME_PATH"
        echo "  当前值: ASCEND_HOME=$ASCEND_HOME"
    fi
fi

echo ""

# 2. 检查 CANN 目录
echo "[2/7] 检查 CANN 安装..."
echo "────────────────────────────────────────────────────────────────"

if [ -z "$ASCEND_HOME_PATH" ]; then
    error "跳过（环境变量未设置）"
else
    if [ ! -d "$ASCEND_HOME_PATH" ]; then
        error "CANN 目录不存在: $ASCEND_HOME_PATH"
    else
        success "CANN 目录存在"
        
        # 检查关键子目录
        if [ -d "$ASCEND_HOME_PATH/aarch64-linux" ]; then
            success "aarch64-linux 目录存在"
        else
            error "aarch64-linux 目录缺失"
        fi
    fi
fi

echo ""

# 3. 检查编译器
echo "[3/7] 检查 Ascend C 编译器..."
echo "────────────────────────────────────────────────────────────────"

if [ -z "$ASCEND_HOME_PATH" ]; then
    error "跳过（环境变量未设置）"
else
    COMPILER="$ASCEND_HOME_PATH/aarch64-linux/ccec_compiler/bin/bisheng"
    
    if [ ! -f "$COMPILER" ]; then
        error "编译器不存在: bisheng"
        echo "  路径: $COMPILER"
        echo ""
        echo "  注意："
        echo "  - 编译器名称是 bisheng（不是 tikcc、bangc）"
        echo "  - 位于 aarch64-linux/ccec_compiler/bin/ 目录"
    else
        success "编译器存在: bisheng"
        
        # 检查编译器版本
        if $COMPILER --version >/dev/null 2>&1; then
            success "编译器可执行"
        else
            warning "编译器存在但可能无法执行"
        fi
    fi
fi

echo ""

# 4. 检查头文件
echo "[4/7] 检查头文件..."
echo "────────────────────────────────────────────────────────────────"

if [ -z "$ASCEND_HOME_PATH" ]; then
    error "跳过（环境变量未设置）"
else
    HEADERS=(
        "$ASCEND_HOME_PATH/include/kernel_operator.h"
        "$ASCEND_HOME_PATH/compiler/tikcpp/tikcfw/kernel_operator.h"
    )
    
    HEADER_FOUND=false
    for HEADER in "${HEADERS[@]}"; do
        if [ -f "$HEADER" ]; then
            success "头文件存在: $(basename $HEADER)"
            HEADER_FOUND=true
            break
        fi
    done
    
    if [ "$HEADER_FOUND" = false ]; then
        error "kernel_operator.h 未找到"
        echo "  检查路径:"
        for HEADER in "${HEADERS[@]}"; do
            echo "    - $HEADER"
        done
    fi
fi

echo ""

# 5. 检查库文件
echo "[5/7] 检查库文件..."
echo "────────────────────────────────────────────────────────────────"

if [ -z "$ASCEND_HOME_PATH" ]; then
    error "跳过（环境变量未设置）"
else
    LIBS=(
        "$ASCEND_HOME_PATH/lib64/libregister.so"
        "$ASCEND_HOME_PATH/lib64/libgraph_base.so"
        "$ASCEND_HOME_PATH/lib64/libgert.so"
    )
    
    ALL_LIBS_EXIST=true
    for LIB in "${LIBS[@]}"; do
        if [ ! -f "$LIB" ]; then
            error "库文件缺失: $(basename $LIB)"
            ALL_LIBS_EXIST=false
        fi
    done
    
    if [ "$ALL_LIBS_EXIST" = true ]; then
        success "所有必需库文件存在"
    fi
fi

echo ""

# 6. 检查 asc-devkit
echo "[6/7] 检查 asc-devkit..."
echo "────────────────────────────────────────────────────────────────"

if [ ! -d "asc-devkit" ]; then
    warning "asc-devkit 目录不存在"
    echo ""
    echo "  解决方法："
    echo "  git clone https://gitcode.com/cann/asc-devkit"
else
    success "asc-devkit 目录存在"
    
    # 检查关键文件
    if [ -d "asc-devkit/docs/api/context" ]; then
        success "API 文档目录存在"
    else
        error "API 文档目录缺失"
    fi
    
    if [ -d "asc-devkit/cmake/asc" ]; then
        success "CMake 配置目录存在"
    else
        error "CMake 配置目录缺失"
    fi
    
    # 检查是否有示例
    if [ -d "asc-devkit/examples" ]; then
        EXAMPLE_COUNT=$(find asc-devkit/examples -name "*.asc" | wc -l)
        success "找到 $EXAMPLE_COUNT 个示例"
    fi
fi

echo ""

# 7. 检查常见错误
echo "[7/7] 检查常见配置错误..."
echo "────────────────────────────────────────────────────────────────"

# 检查是否有错误的 build.sh
if [ -f "build.sh" ]; then
    if grep -q "ASCEND_HOME" build.sh && ! grep -q "ASCEND_HOME_PATH" build.sh; then
        error "build.sh 使用了错误的环境变量名 ASCEND_HOME"
        echo "  应该使用: ASCEND_HOME_PATH"
        echo "  建议：删除 build.sh，使用 cmake && make"
    fi
fi

# 检查 CMakeLists.txt 中的错误
if [ -f "CMakeLists.txt" ]; then
    if grep -q "ASCEND_HOME" CMakeLists.txt && ! grep -q "find_package(ASC" CMakeLists.txt; then
        error "CMakeLists.txt 手动指定了 CANN 路径"
        echo "  应该使用: find_package(ASC REQUIRED)"
    fi
    
    if grep -q "tikcc\|bangc" CMakeLists.txt; then
        error "CMakeLists.txt 引用了错误的编译器（tikcc/bangc）"
        echo "  编译器是: bisheng"
        echo "  应该让 CMake 自动发现，使用: find_package(ASC REQUIRED)"
    fi
fi

echo ""

# 总结
echo "================================================================"
echo "验证结果"
echo "================================================================"

if [ $ERRORS -eq 0 ] && [ $WARNINGS -eq 0 ]; then
    echo -e "${GREEN}✓ 环境验证通过！${NC}"
    echo ""
    echo "后续步骤："
    echo "1. 参考 asc-devkit/examples/ 中的示例"
    echo "2. 使用 find_package(ASC) 配置 CMakeLists.txt"
    echo "3. 使用 cmake && make 构建"
    exit 0
elif [ $ERRORS -eq 0 ]; then
    echo -e "${YELLOW}⚠ 环境验证通过（有警告）${NC}"
    echo "  警告数: $WARNINGS"
    echo ""
    echo "建议修复警告后再继续开发"
    exit 0
else
    echo -e "${RED}❌ 环境验证失败${NC}"
    echo "  错误数: $ERRORS"
    echo "  警告数: $WARNINGS"
    echo ""
    echo "必须修复错误后再继续开发"
    echo ""
    echo "常见解决方法："
    echo "1. 设置环境变量: export ASCEND_HOME_PATH=/path/to/cann"
    echo "2. 检查 CANN 安装: ls \$ASCEND_HOME_PATH/aarch64-linux/ccec_compiler/bin/bisheng"
    echo "3. 参考: .opencode/skills/ascendc-kernel-develop-workflow/references/environment-setup.md"
    exit 1
fi
