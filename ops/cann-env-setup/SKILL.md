---
name: cann-env-setup
description: "昇腾 NPU 上 CANN 安装与环境配置指导。触发场景：需安装 CANN、配置开发环境或排查安装问题时。"
---

# CANN开发环境配置

此技能为在昇腾NPU平台上安装CANN（神经网络计算架构）提供全面指导。

## 调用时机

在以下情况下调用此技能：
- 用户询问CANN安装
- 用户需要帮助设置昇腾开发环境
- 用户遇到CANN安装问题
- 用户想了解CANN安装方法

## 安装步骤

### 第1步：检查驱动是否安装

**硬件要求**
- 已安装昇腾NPU设备
- 设备状态正常

**驱动检查命令**
```bash
npu-smi info
```

**检查结果**
- 如果显示NPU设备信息，说明驱动已安装
- 记录驱动版本用于后续CANN版本兼容性检查
- 如果提示"command not found"，需要先安装昇腾驱动

### 第2步：检查CANN安装依赖（离线安装/非conda方式）
如果使用 **conda 在线安装**，conda 会自动管理 Python 环境，可跳过此步。
如果使用离线安装或其他方式，检查 Python 和 pip 是否已安装：
```bash
# 检查Python
if ! command -v python3 &> /dev/null && ! command -v python &> /dev/null; then
    echo "Python not found, please install from env_dependence.md"
fi

# 检查pip
if ! command -v pip3 &> /dev/null && ! command -v pip &> /dev/null; then
    echo "pip not found, please install from env_dependence.md"
fi
```

如果任何依赖缺少，会显示提示信息，请参考 [环境依赖安装指南](./reference/env_dependence.md) 进行安装。

### 第3步：安装CANN

#### 方法一：离线安装

**步骤3.1：检查当前文件夹是否存在安装包**
```bash
# 检查当前文件夹是否存在CANN安装包
if ls Ascend-cann-toolkit_*.run 2>/dev/null | grep -q .; then
    echo "找到CANN Toolkit安装包"
    TOOLKIT_PACKAGE=$(ls Ascend-cann-toolkit_*.run)
else
    echo "未找到CANN Toolkit安装包，请使用在线安装方式"
    # 退出离线安装，建议使用在线安装
    exit 1
fi

# 检查当前文件夹是否存在ops安装包
if ls Ascend-cann-*-ops_*.run 2>/dev/null | grep -q .; then
    echo "找到CANN ops安装包"
    OPS_PACKAGE=$(ls Ascend-cann-*-ops_*.run)
else
    echo "未找到CANN ops安装包，请使用在线安装方式"
    # 退出离线安装，建议使用在线安装
    exit 1
fi
```

**步骤3.2：安装CANN**

**重要：必须先安装Toolkit，再安装ops**

**run格式安装：**
```bash
# 安装 Toolkit (默认路径 /usr/local/Ascend)
bash "$TOOLKIT_PACKAGE" --install --quiet
# 安装 ops
bash "$OPS_PACKAGE" --install --quiet
```

#### 方法二：在线安装（conda方式）

**注意：** conda 方式无需预先安装 Python 和 pip，conda 会自动管理 Python 环境。**推荐使用此方式**，安装前确保 conda 已安装且目录有 755 权限。

**步骤3.1：检查 conda 是否已安装**
```bash
conda --version
```
如果未安装，请先安装 [Miniconda](https://docs.anaconda.com/miniconda/) 或 Anaconda。

**步骤3.2：配置昇腾 conda 官方源**
```bash
conda config --add channels https://repo.huaweicloud.com/ascend/repos/conda/
```

**步骤3.3：创建 Python 3.10 虚拟环境**
```bash
conda create -n cann_env python=3.10
conda activate cann_env
```

**步骤3.4：安装 CANN Toolkit**
```bash
conda install ascend::cann-toolkit
```

**步骤3.5：安装 CANN ops 包（根据芯片类型选择其一）**
| 芯片系列 | 命令 |
|---------|------|
| Atlas A3 训练/推理 | `conda install ascend::cann-a3-ops` |
| Atlas A2 (910B) | `conda install ascend::cann-910b-ops` |
| Atlas 训练 (910) | `conda install ascend::cann-910-ops` |
| Atlas 推理 (310P) | `conda install ascend::cann-310p-ops` |
| Atlas 200I/500 A2 (310B) | `conda install ascend::cann-310b-ops` |

**步骤3.6：配置环境变量**
```bash
source $CONDA_PREFIX/Ascend/ascend-toolkit/set_env.sh
# 写入 .bashrc 永久生效
echo "source $CONDA_PREFIX/Ascend/ascend-toolkit/set_env.sh" >> ~/.bashrc
```

#### 方法三：在线安装（yum方式 - CentOS/RHEL）

**步骤3.1：配置华为官方源**
```bash
sudo curl https://repo.oepkgs.net/ascend/cann/ascend.repo -o /etc/yum.repos.d/ascend.repo && yum makecache
```

**步骤3.2：安装CANN包**
```bash
yum install -y Ascend-cann-toolkit
yum install -y Ascend-cann-{芯片类型}-ops
```

### 第4步：环境变量配置

**临时设置（仅当前终端生效）**
```bash
source /usr/local/Ascend/ascend-toolkit/set_env.sh
```

**永久设置（写入Shell配置文件）**
```bash
echo "source /usr/local/Ascend/ascend-toolkit/set_env.sh" >> ~/.bashrc
```

### 第5步：安装验证

**使用Python验证ACL接口**
```bash
python3 -c "import acl;acl.init();acl.rt.set_device(0)"
```
**验证结果**
- 如果执行成功，说明CANN Python接口正常工作
- 如果执行失败，检查环境变量是否配置正确

### 第6步：安装运行时依赖
```bash
pip3 install attrs cython numpy decorator sympy cffi pyyaml pathlib2 psutil protobuf==3.20.0 scipy requests absl-py --user
pip3 install protobuf==3.20.0
```

## 注意事项

1. **版本兼容性**：确保CANN版本与驱动版本匹配
2. **安装顺序**：必须先安装Toolkit，再安装ops
3. **环境变量**：安装后必须设置环境变量
4. **权限问题**：某些操作可能需要root权限；conda 虚拟环境安装目录及其上级目录需有 **755 权限**
5. **依赖包**：确保所有必要的依赖包已安装

## 故障排查

如果安装过程中遇到问题：
- 检查驱动版本是否与CANN版本兼容
- 检查依赖包是否安装完整
- 查看安装日志获取详细错误信息
- 参考昇腾社区文档或寻求技术支持

## 参考资料

详细参考资料请查看 [reference](./reference/) 目录，包含：
- [环境依赖安装指南](./reference/env_dependence.md)：必需软件安装命令和验证方法
