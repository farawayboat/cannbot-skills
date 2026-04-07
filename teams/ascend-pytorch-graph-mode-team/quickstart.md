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

本仓库提供一个轻量的安装脚本 `install.sh`，用于将本团队资源部署到 Opencode 配置目录：

- 全局（用户）配置：`~/.config/opencode/`
- 项目级配置：`<target_dir>/.opencode/`

脚本会执行以下动作：

- 创建/更新 `opencode.json`（确保包含 superpowers plugin）
- 复制 team 文件 `ascend-pytorch-graph-mode-team.md` 到 `agent/`
- 复制所有 `ascend-pytorch-*` skill 目录到 `skills/`

### 推荐安装（运行示例）

运行脚本时必须指定 `project` 或 `user`，当使用 `project` 时可额外传入一个目标目录（可选）。

```bash
# 在当前工作目录进行项目级安装（默认目标为当前工作目录）
chmod +x teams/ascend-pytorch-graph-mode-team/install.sh
teams/ascend-pytorch-graph-mode-team/install.sh project

# 在指定目录进行项目级安装（将资源安装到 /path/to/your/project/.opencode/）
teams/ascend-pytorch-graph-mode-team/install.sh project /path/to/your/project

# 用户级（全局）安装
teams/ascend-pytorch-graph-mode-team/install.sh user
```

注意：脚本只会按所选模式安装到对应目标（不会同时安装到 project 与 user）。

### 安装内容一览

| 内容 | 项目级路径 | 用户级路径 |
|------|-----------|-----------|
| 配置文件 | `<target_dir>/.opencode/opencode.json` | `~/.config/opencode/opencode.json` |
| Skills 技能模块 | `<target_dir>/.opencode/skills/<skill>/` | `~/.config/opencode/skills/<skill>/` |
| Team 描述文件 | `<target_dir>/.opencode/agent/ascend-pytorch-graph-mode-team.md` | `~/.config/opencode/agent/ascend-pytorch-graph-mode-team.md` |

### 环境校验

执行完安装后，检查目录结构（示例）：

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

用户级安装时，对应目录为：

```
~/.config/opencode/
├── opencode.json
├── agent/
│   └── ascend-pytorch-graph-mode-team.md
└── skills/
    ├── ascend-pytorch-max-autotune/
    └── ascend-pytorch-npugraph-ex/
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
teams/ascend-pytorch-graph-mode-team/install.sh --help
```

### Q: 项目级和用户级安装如何选择？

- **项目级**：适合多项目开发，每个项目可以有不同配置
- **用户级**：适合单一项目，全局生效

### Q: 如何更新技能模块？

重新执行 `teams/ascend-pytorch-graph-mode-team/install.sh`（选择相同 scope）即可，脚本会覆盖旧版本。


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

1. 环境搭建核心两步：克隆仓库 → 运行 `teams/ascend-pytorch-graph-mode-team/install.sh`（选择 `project` 或 `user`）
2. `opencode` 是核心交互指令
3. 助手会根据用户意图自动路由到 npugraph_ex 或 max-autotune 技能
4. 意图不明确时会通过引导问答帮助选择合适的模式
