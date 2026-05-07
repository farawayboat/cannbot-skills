#!/bin/bash
# CANN 包下载和安装脚本（带进度显示）
# 用法: bash install_cann.sh [install_path] [download_dir]

set -e

# 使用环境变量或默认值
INSTALL_PATH=${1:-"${HOME}/Ascend"}
DOWNLOAD_DIR=${2:-"${HOME}/tools/pkg"}
CANN_VERSION="9.0.0"

# CANN 软件包下载基础路径
BASE_URL="https://ascend.devcloud.huaweicloud.com/artifactory/cann-run-mirror/software/master"

echo "=========================================="
echo "CANN 包安装配置"
echo "=========================================="
echo "版本    : $CANN_VERSION"
echo "安装路径: $INSTALL_PATH"
echo "下载路径: $DOWNLOAD_DIR"
echo "基础URL : $BASE_URL"
echo "=========================================="

# 自动查找最新时间戳目录
echo ""
echo "[Step 1/4] 正在查找最新的软件包目录..."

# 使用 curl 获取目录列表并解析最新的时间戳目录
LATEST_DIR=$(curl -s "$BASE_URL/" | grep -oP 'href="\K[0-9]+' | sort -rn | head -1)

if [ -z "$LATEST_DIR" ]; then
    echo "Error: 无法获取最新目录列表"
    echo "请手动访问: $BASE_URL/"
    echo "并查看最新的时间戳目录"
    exit 1
fi

echo "✅ 找到最新目录: $LATEST_DIR"
FULL_URL="${BASE_URL}/${LATEST_DIR}"
echo "完整下载路径: $FULL_URL"

# 创建下载目录
mkdir -p "$DOWNLOAD_DIR"
cd "$DOWNLOAD_DIR"

# ==========================================
# Step 2: 下载软件包
# ==========================================
echo ""
echo "=========================================="
echo "[Step 2/4] 下载软件包"
echo "=========================================="

TOOLKIT_PKG="Ascend-cann-toolkit_${CANN_VERSION}_linux-x86_64.run"
OPS_950_PKG="Ascend-cann-950-ops_${CANN_VERSION}_linux-x86_64.run"

# 下载 toolkit 包
if [ ! -f "$TOOLKIT_PKG" ]; then
    echo ""
    echo "[2.1/2] 开始下载 Toolkit 包 (~1.8GB)..."
    echo "下载进度："
    wget --progress=bar:force "${FULL_URL}/${TOOLKIT_PKG}" 2>&1 | grep -oP '\d+%|\[.*\]' || wget -c "${FULL_URL}/${TOOLKIT_PKG}"
    echo "✅ Toolkit 包下载完成"
else
    echo "✅ Toolkit 包已存在: $TOOLKIT_PKG"
fi

# 下载 950 ops 包
if [ ! -f "$OPS_950_PKG" ]; then
    echo ""
    echo "[2.2/2] 开始下载 Ops 包 (~700MB)..."
    echo "下载进度："
    wget --progress=bar:force "${FULL_URL}/${OPS_950_PKG}" 2>&1 | grep -oP '\d+%|\[.*\]' || wget -c "${FULL_URL}/${OPS_950_PKG}"
    echo "✅ Ops 包下载完成"
else
    echo "✅ Ops 包已存在: $OPS_950_PKG"
fi

# 添加执行权限
chmod +x "$TOOLKIT_PKG" "$OPS_950_PKG"

# ==========================================
# Step 3: 安装 Toolkit
# ==========================================
echo ""
echo "=========================================="
echo "[Step 3/4] 安装 CANN Toolkit"
echo "=========================================="
echo ""
echo "即将安装以下子包（共 24 个）："
echo "  01. cann-ge-executor        (图引擎执行器)"
echo "  02. cann-ge-compiler        (图编译器)"
echo "  03. cann-npu-runtime        (NPU 运行时)"
echo "  04. cann-asc-devkit         (Ascend C 开发套件)"
echo "  05. cann-metadef            (元定义)"
echo "  06. cann-opbase             (算子基础库)"
echo "  07. cann-oam-tools          (运维工具)"
echo "  08. cann-asc-tools          (Ascend 工具)"
echo "  09. cann-aoe               (自动优化引擎)"
echo "  10. cann-ncs               (网络编译服务)"
echo "  11. cann-graph-autofusion   (自动融合)"
echo "  12. cann-bisheng-compiler   (毕昇编译器)"
echo "  13. cann-tbe-tik            (TBE TIK)"
echo "  14. cann-dflow-executor     (数据流执行器)"
echo "  15. cann-acl-extend         (ACL 扩展)"
echo "  16. cann-hcomm              (集合通信)"
echo "  17. cann-pto-isa            (PTO ISA)"
echo "  18. cann-simulator          (仿真器) ⭐"
echo "  19. cann-pto-as             (PTO AS)"
echo "  ..."
echo ""
echo "⏳ 开始安装 Toolkit（预计耗时 1-2 分钟）..."
echo ""

# 安装 toolkit 包
echo "y" | "./$TOOLKIT_PKG" --install --install-path="$INSTALL_PATH" 2>&1 | while IFS= read -r line; do
    # 显示关键安装日志
    if [[ "$line" =~ "install.*start" ]] || [[ "$line" =~ "install.*success" ]]; then
        echo "  $line"
    fi
done

echo ""
echo "✅ Toolkit 安装完成"

# ==========================================
# Step 4: 安装 Ops 包
# ==========================================
echo ""
echo "=========================================="
echo "[Step 4/4] 安装 CANN Ops 包"
echo "=========================================="
echo ""
echo "即将安装 Ascend950 Ops 包（包含预编译算子）"
echo "⏳ 开始安装 Ops 包（预计耗时 10-30 秒）..."
echo ""

# 安装 950 ops 包
"./$OPS_950_PKG" --install --install-path="$INSTALL_PATH" --quiet 2>&1 | while IFS= read -r line; do
    if [[ "$line" =~ "install.*start" ]] || [[ "$line" =~ "install.*success" ]]; then
        echo "  $line"
    fi
done

echo ""
echo "✅ Ops 包安装完成"

# ==========================================
# 验证安装
# ==========================================
echo ""
echo "=========================================="
echo "安装验证"
echo "=========================================="

CANN_HOME="$INSTALL_PATH/cann-${CANN_VERSION}"

# 检查 toolkit
echo ""
echo "[验证 1/3] Toolkit 安装信息："
if [ -f "$CANN_HOME/x86_64-linux/ascend_toolkit_install.info" ]; then
    cat "$CANN_HOME/x86_64-linux/ascend_toolkit_install.info"
    echo "✅ Toolkit 信息文件存在"
else
    echo "⚠️ Toolkit 信息文件不存在"
fi

# 检查 ops 包
echo ""
echo "[验证 2/3] Ops 包安装信息："
if [ -f "$CANN_HOME/x86_64-linux/ascend_ops_install.info" ]; then
    cat "$CANN_HOME/x86_64-linux/ascend_ops_install.info"
    echo "✅ Ops 信息文件存在"
else
    echo "⚠️ Ops 信息文件不存在（Ascend950 ops 可能已内置在 toolkit 中）"
fi

# 检查 cannsim
echo ""
echo "[验证 3/3] cannsim 工具检查："
if [ -f "$CANN_HOME/bin/cannsim" ]; then
    echo "✅ cannsim 已安装: $CANN_HOME/bin/cannsim"
    ls -lh "$CANN_HOME/bin/cannsim"
else
    echo "⚠️ cannsim 未找到"
fi

# 检查仿真器库
if [ -d "$CANN_HOME/tools/simulator" ]; then
    echo "✅ 仿真器库目录存在: $CANN_HOME/tools/simulator"
    ls "$CANN_HOME/tools/simulator" | head -5
fi

# ==========================================
# 配置环境变量提示
# ==========================================
echo ""
echo "=========================================="
echo "环境配置指南"
echo "=========================================="
echo ""
echo "请执行以下命令配置环境："
echo ""
echo "  source $INSTALL_PATH/cann/set_env.sh"
echo ""
echo "或添加到 ~/.bashrc（推荐）："
echo ""
echo "  echo 'export ASCEND_HOME_PATH=$INSTALL_PATH/cann-${CANN_VERSION}' >> ~/.bashrc"
echo "  echo 'source \$ASCEND_HOME_PATH/set_env.sh' >> ~/.bashrc"
echo ""

echo "=========================================="
echo "✅ CANN 包安装完成"
echo "=========================================="
echo ""
echo "安装摘要："
echo "  • 版本: $CANN_VERSION"
echo "  • 芯片: Ascend950"
echo "  • 路径: $INSTALL_PATH/cann-${CANN_VERSION}"
echo "  • 工具: cannsim, bisheng, msprof"
echo ""