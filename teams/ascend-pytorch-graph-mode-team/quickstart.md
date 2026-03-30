# PyTorch NPU 图模式（TorchAir）快速入门指南

## 概述

本助手帮助用户使用 PyTorch 昇腾 NPU 图模式（torch.compile + TorchAir），涵盖两种图执行模式：

| 对比维度 | npugraph_ex 模式 | max-autotune 模式 |
|---------|------------------|-------------------|
| 原理 | Capture & Replay，任务下沉 Device | FX → Ascend IR → GE 编译执行 |
| 适用场景 | 在线推理、低延迟 | 推理、算子融合/图优化 |
| 动态 shape | 不支持 | 支持（分档执行） |
| 成熟度 | 试验特性 | beta 特性（默认模式） |

## 一、环境搭建

### 操作步骤

#### 方式一：项目级安装（推荐）

在项目目录下安装，配置仅对当前项目生效。

```bash
# 1. 克隆 CANN Skills 仓库
git clone https://gitcode.com/cann/skills.git

# 2. 进入图模式助手目录
cd skills/teams/ascend-pytorch-graph-mode-team

# 3. 执行初始化脚本（项目级），当前默认按照 opencode 格式进行安装
# 可选传入 `namespace` 参数，默认使用当前脚本目录名作为 namespace
bash init.sh project
# 或指定命名空间（示例）
bash init.sh project ascend-pytorch-graph-node-team
```

#### 方式二：用户级安装

在用户目录下安装，配置对所有项目生效。

```bash
# 1. 克隆 CANN Skills 仓库
git clone https://gitcode.com/cann/skills.git

# 2. 进入图模式助手目录
cd skills/teams/ascend-pytorch-graph-mode-team

# 3. 执行初始化脚本（用户级），当前默认按照 opencode 格式进行安装
# 可选传入 `namespace` 参数，默认使用当前脚本目录名作为 namespace
bash init.sh user
# 或指定命名空间（示例）
bash init.sh user ascend-pytorch-graph-node-team
```

### 安装内容


| 内容 | 项目级路径 | 用户级路径 |
|------|-----------|-----------|
| Skills 技能模块 | `.opencode/skills/` | `~/.config/opencode/skills/` |
| AGENTS.md | `.opencode/AGENTS.md` | `~/.config/opencode/AGENTS.md` |
init.sh 脚本会完成以下操作（安装到 namespace 子目录以避免冲突）：

| 内容 | 项目级路径 | 用户级路径 |
|------|-----------|-----------|
| Skills 技能模块 | `.opencode/skills/<namespace>/` | `~/.config/opencode/skills/<namespace>/` |
| AGENTS.md | `.opencode/<namespace>/AGENTS.md` | `~/.config/opencode/<namespace>/AGENTS.md` |

### 环境校验

执行完上述步骤后，检查目录结构是否符合以下规范：

**项目级安装（示例，namespace = "ascend-pytorch-graph-node-team"）**：
```
skills/teams/ascend-pytorch-graph-mode-team/
├── .opencode/
│   ├── skills/
│   │   └── ascend-pytorch-graph-node-team/
│   │       ├── ascend-pytorch-npugraph-ex/
│   │       └── ascend-pytorch-max-autotune/
│   └── ascend-pytorch-graph-node-team/
│       └── AGENTS.md
├── init.sh
├── quickstart.md
└── AGENTS.md
```

## 二、快速上手

### 启动

在初始化完成的目录下执行：

```bash
opencode
```

### 交互示例

在交互界面中输入图模式相关问题，助手会自动路由到对应技能：

```
帮我用 npugraph_ex 模式优化推理，模型是 ResNet50
```

```
我想用 torch.compile 加速推理，不确定选哪种模式
```

```
自定义算子如何入图？
```

### 交互模式

- **快速模式**：意图明确时（已指定模式、贴了报错信息）→ 直接路由到对应技能
- **引导模式**：意图模糊时（"怎么用图模式"）→ 逐步引导选择

## 三、可用技能

| Skill | 用途 | 触发时机 |
|-------|------|---------|
| `ascend-pytorch-npugraph-ex` | npugraph_ex（aclgraph）模式 | 用户指定 npugraph_ex / 低延迟推理 / Capture & Replay |
| `ascend-pytorch-max-autotune` | max-autotune（Ascend IR）模式 | 用户指定 max-autotune / GE 优化 / Converter 开发 |

## 四、常见问题

### Q: 如何查看帮助信息？

```bash
bash init.sh --help
```

### Q: 项目级和用户级安装如何选择？

- **项目级**：适合多项目开发，每个项目可以有不同配置
- **用户级**：适合单一项目，全局生效

### Q: 如何更新技能模块？

重新执行 init.sh 即可，脚本会自动覆盖旧版本。

### Q: 安装后如何保证 opencode 能发现技能？

脚本会把内容安装到 `.opencode/<namespace>/skills/...`，同时为兼容性在 `.opencode/skills/` 下创建指向各 skill 的符号链接，并在 `.opencode/AGENTS.md` 创建到命名空间 AGENTS.md 的符号链接，确保现有 opencode 扫描逻辑可正常工作。

### Q: 两种图模式如何选择？

| 场景 | 推荐模式 |
|------|---------|
| 在线推理、追求最低延迟 | npugraph_ex |
| 需要算子融合、动态 shape | max-autotune |
| 不确定 | max-autotune（默认模式） |

### Q: 使用前需要注意什么？

- 脚本中必须先 `import torch_npu`，再 `import torchair`
- 每个进程只支持 1 张 NPU 卡
- 建议先确保模型在 Eager 模式下正确执行
- TorchAir 目前主要专注于推理场景

---

## 总结

1. 环境搭建核心两步：克隆仓库 → 执行 init.sh
2. `opencode` 是核心交互指令
3. 助手会根据用户意图自动路由到 npugraph_ex 或 max-autotune 技能
4. 意图不明确时会通过引导问答帮助选择合适的模式
