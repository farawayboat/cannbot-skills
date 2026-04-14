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

### 概要

本仓库提供一个轻量的安装脚本 `install.sh`，用于将本团队资源部署到 **Claude Code** 和/或 **OpenCode** 的配置目录。脚本通过 `--platform` 选项指定目标平台（默认安装到两者）。

| 平台 | 项目级路径 | 用户级路径 |
|------|-----------|------------|
| OpenCode | `<target_dir>/.opencode/` | `~/.config/opencode/` |
| Claude Code | `<target_dir>/.claude/` | `~/.claude/` |

脚本会执行以下动作：

- 复制 team 文件 `ascend-pytorch-graph-mode-team.md` 到对应平台的 agent 目录
- 复制所有 `ascend-pytorch-*` skill 目录到对应平台的 skills 目录
- （仅 OpenCode）创建/更新 `opencode.json`（确保包含 superpowers plugin）
- 根据平台替换 team 文件中的工具占位符（Claude → `AskUserQuestion`，OpenCode → `question`）

### 推荐安装（运行示例）

运行脚本时必须指定 `project` 或 `user`，当使用 `project` 时可额外传入一个目标目录（可选）。可通过 `--platform` 选项指定目标平台。

```bash
# 在当前工作目录进行项目级安装（默认安装到 Claude Code + OpenCode 两个平台）
chmod +x teams/ascend-pytorch-graph-mode-team/install.sh
teams/ascend-pytorch-graph-mode-team/install.sh project

# 在指定目录进行项目级安装
teams/ascend-pytorch-graph-mode-team/install.sh project /path/to/your/project

# 用户级（全局）安装
teams/ascend-pytorch-graph-mode-team/install.sh user

# 仅安装到 Claude Code
teams/ascend-pytorch-graph-mode-team/install.sh --platform claude project

# 仅安装到 OpenCode
teams/ascend-pytorch-graph-mode-team/install.sh --platform opencode project
```

注意：
- `--platform` 可选值为 `claude`、`opencode`、`all`（默认 `all`，同时安装到两个平台）
- 脚本只会按所选 scope 安装到对应目标（不会同时安装到 project 与 user）

### 安装内容一览

**OpenCode 平台**

| 内容 | 项目级路径 | 用户级路径 |
|------|-----------|-----------|
| 配置文件 | `<target_dir>/.opencode/opencode.json` | `~/.config/opencode/opencode.json` |
| Skills 技能模块 | `<target_dir>/.opencode/skills/<skill>/` | `~/.config/opencode/skills/<skill>/` |
| Team 描述文件 | `<target_dir>/.opencode/agent/ascend-pytorch-graph-mode-team.md` | `~/.config/opencode/agent/ascend-pytorch-graph-mode-team.md` |

**Claude Code 平台**

| 内容 | 项目级路径 | 用户级路径 |
|------|-----------|-----------|
| Skills 技能模块 | `<target_dir>/.claude/skills/<skill>/` | `~/.claude/skills/<skill>/` |
| Team 描述文件 | `<target_dir>/.claude/agents/ascend-pytorch-graph-mode-team.md` | `~/.claude/agents/ascend-pytorch-graph-mode-team.md` |

> 注意：Claude Code 无需配置文件（无 `opencode.json` 等价物）。

### 环境校验

执行默认安装（`--platform all`）后，检查目录结构：

**OpenCode 目录结构（项目级）**

```
<target_dir>/
└── .opencode/
    ├── opencode.json
    ├── agent/
    │   └── ascend-pytorch-graph-mode-team.md
    └── skills/
        ├── ascend-pytorch-max-autotune/
        └── ascend-pytorch-npugraph-ex/
```

**Claude Code 目录结构（项目级）**

```
<target_dir>/
└── .claude/
    ├── agents/
    │   └── ascend-pytorch-graph-mode-team.md
    └── skills/
        ├── ascend-pytorch-max-autotune/
        └── ascend-pytorch-npugraph-ex/
```

**用户级安装时**，对应目录分别为：

- OpenCode：`~/.config/opencode/`（结构同上）
- Claude Code：`~/.claude/`（结构同上）

## 二、快速上手

### 启动

在初始化完成的目录下，根据安装的平台执行对应命令：

```bash
# OpenCode
opencode

# Claude Code
claude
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
teams/ascend-pytorch-graph-mode-team/install.sh --help
```

### Q: 项目级和用户级安装如何选择？

- **项目级**：适合多项目开发，每个项目可以有不同配置
- **用户级**：适合单一项目，全局生效

### Q: 如何只安装到一个平台？

```bash
# 仅 Claude Code
teams/ascend-pytorch-graph-mode-team/install.sh --platform claude project

# 仅 OpenCode
teams/ascend-pytorch-graph-mode-team/install.sh --platform opencode user
```

默认 `--platform all` 会同时安装到两个平台。

### Q: 如何更新技能模块？

重新执行 `teams/ascend-pytorch-graph-mode-team/install.sh`（选择相同 scope 和 platform）即可，脚本会覆盖旧版本。


### Q: 两种图模式如何选择？

| 场景 | 推荐模式 |
|------|---------|
| 在线推理、追求最低延迟 | npugraph_ex |
| 需要算子融合、动态 shape | max-autotune |
| 不确定 | max-autotune（默认模式） |

### Q: 使用前需要注意什么？

- 每个进程只支持 1 张 NPU 卡
- 建议先确保模型在 Eager 模式下正确执行
- TorchAir 目前主要专注于推理场景

---

## 总结

1. 环境搭建核心两步：克隆仓库 → 运行 `teams/ascend-pytorch-graph-mode-team/install.sh`（选择 `project` 或 `user`，可选 `--platform`）
2. 默认同时安装到 Claude Code 和 OpenCode 两个平台，使用 `claude` 或 `opencode` 命令启动
3. 助手会根据用户意图自动路由到 npugraph_ex 或 max-autotune 技能
4. 意图不明确时会通过引导问答帮助选择合适的模式
