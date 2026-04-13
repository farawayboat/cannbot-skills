# 环境配置指南

从零搭建 Ascend C 算子开发 Agent 的运行环境。

环境搭建分为两种场景：

- **编译态**：仅编译算子，不上板运行。安装前置依赖 + CANN Toolkit 即可。
- **运行态**：编译 + 上板运行。额外需要安装 NPU 驱动固件和 CANN OPS 包。

## 前提条件

### 基础依赖

| 依赖 | 版本要求 | 说明 |
|------|---------|------|
| 操作系统 | Linux（AArch64 或 x86_64） | |
| Python | >= 3.7（建议 <= 3.10） | |
| gcc | >= 7.3.0 | |
| cmake | >= 3.16.0 | |
| git | 2.x | |
| make | | |
| dos2unix | | |
| gawk | | |
| pigz | >= 2.4（可选） | 安装后可提升打包速度 |

上述依赖可通过 ops-math 仓库的 `install_deps.sh` 一键安装（见 Step 2）。

### NPU 驱动与固件（运行态依赖）

运行算子时必须安装驱动与固件。若仅编译算子，可跳过。

1. 从[下载页面](https://www.hiascend.com/hardware/firmware-drivers/community)获取与硬件匹配的安装包：
   - `Ascend-hdk-<chip_type>-npu-driver_<version>_linux-<arch>.run`
   - `Ascend-hdk-<chip_type>-npu-firmware_<version>.run`

2. 安装指导详见《[CANN 软件安装指南](https://www.hiascend.com/document/redirect/CannCommunityInstSoftware)》中"安装 NPU 驱动和固件"章节。

## Step 1：安装 CANN

CANN（Compute Architecture for Neural Networks）是昇腾 NPU 的编译工具链和运行时。算子编译、仿真、测试都依赖它。

### 1. 下载软件包

从[下载页面](https://ascend.devcloud.huaweicloud.com/artifactory/cann-run-mirror/software/master/)获取：

- `Ascend-cann-toolkit_${cann_version}_linux-${arch}.run`（必选）
- `Ascend-cann-${soc_name}-ops_${cann_version}_linux-${arch}.run`（运行态依赖，仅编译可不装）

其中 `${arch}` 为 `aarch64` 或 `x86_64`。

### 2. 安装 Toolkit

```bash
chmod +x Ascend-cann-toolkit_${cann_version}_linux-${arch}.run
./Ascend-cann-toolkit_${cann_version}_linux-${arch}.run --install --force --install-path=${install_path}
```

- `${install_path}`：指定安装路径，默认安装在 `/usr/local/Ascend`

### 3. 安装 OPS 包（运行态依赖）

```bash
chmod +x Ascend-cann-${soc_name}-ops_${cann_version}_linux-${arch}.run
./Ascend-cann-${soc_name}-ops_${cann_version}_linux-${arch}.run --install --install-path=${install_path}
```

- `${soc_name}`：NPU 型号（如 `910b`、`950`）
- `${install_path}`：需与 Toolkit 安装在相同路径

### 环境变量配置

```bash
# 默认路径安装（root 用户，推荐直接 source toolkit 根目录下的 set_env.sh）
source /usr/local/Ascend/ascend-toolkit/latest/set_env.sh

# 默认路径安装（非 root 用户，示例）
source $HOME/Ascend/cann-9.0.0/cann-9.0.0/set_env.sh

# 指定路径安装
source ${install_path}/ascend-toolkit/latest/set_env.sh
```

推荐把 `ASCEND_HOME_PATH` 设为真正的 toolkit 根目录，而不是外层包装目录。判断标准是：
- `$ASCEND_HOME_PATH/include` 应该存在
- `which ccec` 应该能命中工具链

建议将上述 source 命令添加到 `~/.bashrc` 或 `~/.zshrc` 中。

### 验证安装

```bash
# 检查 CANN 版本
cat $ASCEND_HOME_PATH/../version.info 2>/dev/null || cat /usr/local/Ascend/ascend-toolkit/latest/opp/version.info

# 检查编译器
which ccec

# 检查 NPU 设备（运行态）
npu-smi info
```

## Step 2：获取算子源码仓库

算子代码存放在 4 个独立仓库中，需要 clone 到同一工作目录下。

```bash
# 创建工作目录
mkdir -p ~/workspace && cd ~/workspace

# Clone 4 个算子仓库
git clone https://gitcode.com/cann/ops-math.git
git clone https://gitcode.com/cann/ops-nn.git
git clone https://gitcode.com/cann/ops-cv.git
git clone https://gitcode.com/cann/ops-transformer.git

# 安装编译依赖（通过 ops-math 提供的脚本）
cd ops-math
bash install_deps.sh
pip3 install -r requirements.txt
cd ..
```

> **版本配套**：ops-* 仓库的 master 分支对应最新 CANN 版本。如需特定版本配套，请参考 [release 仓库](https://gitcode.com/cann/release-management) 选择对应标签。

> **自定义仓库**：如果你要在自己的私有仓库上开发算子，可以在 Step 3 的配置阶段添加自定义仓库，或后续在 `config.yaml` 中手动配置 `custom_repos` 字段。

## Step 3：配置本项目

```bash
cd ~/workspace

# Clone 本项目
git clone https://gitcode.com/cann/skills.git
cd skills

# 安装 Python 依赖
pip install -r teams/ascendc-fusion-ops-team/references/setup/requirements.txt

# 交互式配置（自动检测 CANN 路径和算子仓库）
bash teams/ascendc-fusion-ops-team/references/setup/configure.sh
```

`configure.sh` 会：
1. 询问工作空间根目录（包含 ops-* 仓库的父目录）
2. 自动检测 CANN 安装路径（优先使用 `$ASCEND_HOME_PATH`，并优先使用 toolkit 根目录）
3. 检测 4 个算子仓库是否存在
4. 可选：配置自定义算子仓库（git URL + 分支）
5. 生成 `config.yaml` 配置文件

也可以手动配置：

```bash
cp teams/ascendc-fusion-ops-team/references/setup/config.example.yaml config.yaml
# 编辑 config.yaml，填入实际路径
```

### config.yaml 示例

```yaml
workspace_root: /home/yourname/workspace

repos:
  ops_math: ops-math
  ops_nn: ops-nn
  ops_cv: ops-cv
  ops_transformer: ops-transformer

cann:
  home: /home/yourname/Ascend/ascend-toolkit/latest
  benchmark: ""

tools:
  opstest: ""
  opencode_bin: ""

context:
  length: 1000000   # 模型上下文长度（token），> 200k 设计内联，<= 200k 委托 designer Agent

direct_invoke:
  output_dir: ""    # 直调模式输出目录，为空时交互询问

# 自定义算子仓库（可选）
# custom_repos:
#   my_ops:
#     path: my-private-ops
#     url: https://gitcode.com/user/my-ops.git
#     branch: dev
```

## Step 4：验证环境

启动 Codex（推荐）或 Claude Code，Agent 会自动检测环境配置。也可以手动验证：

```bash
cd ~/workspace/skills/teams/ascendc-fusion-ops-team
codex

# 兼容旧入口
claude
```

```bash
# 验证配置加载
python3 -c "from scripts.fusion_ops.config import cfg; print('project_root:', cfg.project_root); print('cann_home:', cfg.cann_home)"

# 验证算子仓库可达
ls ../ops-math/ ../ops-nn/ ../ops-cv/ ../ops-transformer/

# 运行测试套件
python3 -m pytest tests/ -q
```

最终目录结构：

```
~/workspace/
├── skills/                              # 本项目
│   ├── agents/                       # Agent 定义
│   ├── skills/                       # Skill 模块
│   ├── teams/ascendc-fusion-ops-team/
│   │   ├── AGENTS.md                 # Codex 系统指令
│   │   ├── CLAUDE.md                 # MasterAgent 系统指令
│   │   ├── AGENT.md                  # Headless 模式指令（自动生成）
│   │   ├── README.md                 # 用户文档
│   │   └── references/
│   │       ├── guidelines/           # 设计指南、模板
│   │       ├── workflows/            # 工作流定义
│   │       ├── setup/                # 环境配置（本文件所在目录）
│   │       └── operator_catalog.json # 算子目录
│   ├── docs/knowledge/               # 知识库
│   │   ├── notes/                    # 519 篇原子笔记
│   │   │   ├── api/                  # API 参考卡片（407 篇）
│   │   │   ├── knowledge_cards/      # 技术模式卡片
│   │   │   ├── operator_cards/       # 算子实现方案
│   │   │   ├── pitfalls/             # 已知陷阱
│   │   │   ├── hardware/             # 硬件规格
│   │   │   ├── conventions/          # 编码规范
│   │   │   └── guides/               # 编程指南
│   │   └── knowledge_index.json      # 知识检索索引
│   ├── scripts/fusion_ops/           # 工具脚本
│   ├── config.yaml                   # 环境配置（Step 3 生成）
│   └── output/                       # Agent 中间产物
├── ops-math/                         # 数学算子
├── ops-nn/                           # 神经网络算子
├── ops-cv/                           # 计算机视觉算子
└── ops-transformer/                  # Transformer 算子
```

## 常见问题

### CANN 路径找不到

```
⚠ 路径不存在，请确认 CANN 已安装
```

- 确认 CANN Toolkit 已安装
- 确认环境变量已加载：`echo $ASCEND_HOME_PATH`
- 如果安装在非默认路径，在 `config.yaml` 中手动指定 `cann.home`

### 算子仓库找不到

```
✗ ops-math (未找到)
```

- 确认仓库已 clone 到 `config.yaml` 中 `workspace_root` 指定的目录下
- 仓库目录名应为 `ops-math`（不是 `ops_math`）

### 编译器 ccec 找不到

```bash
source /usr/local/Ascend/ascend-toolkit/latest/set_env.sh
which ccec
```

如仍找不到，按下面顺序检查：
- `echo $ASCEND_HOME_PATH` 是否指向真正的 toolkit 根目录
- `ls $ASCEND_HOME_PATH/include` 是否存在
- `find $ASCEND_HOME_PATH -name ccec` 是否能找到 `aarch64-linux/bin/ccec` 或 `tools/bisheng_compiler/bin/ccec`
- 若 shell 启动时还在 source 旧路径（如 `/home/xxx/Ascend/cann/set_env.sh`），先删除旧配置再重新加载

### x86 平台注意事项

x86_64 环境与 AArch64 的区别仅在于安装包后缀：
- 下载时选择 `linux-x86_64` 版本的 `.run` 包
- 其余配置步骤完全相同
