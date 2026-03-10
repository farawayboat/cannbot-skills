# AscendC Agent 快速开始

本指南帮助你快速上手 AscendC Agent，开始华为昇腾 AI 处理器算子开发。

---

## 前置要求

- 已安装 [OpenCode IDE](https://opencode.ait/api)
- 已获取智谱 AI API Key

---

## 快速开始步骤

### 步骤一：克隆项目

```bash
git clone https://gitcode.com/cann-dev/ascendc-agent -b master
cd ascendc-agent/examples/kernel-develop-agents/
```

### 步骤二：配置技能系统

```bash
mkdir .opencode
cp -r ../../skills .opencode
```

### 步骤三：启动 OpenCode

```bash
opencode
```

### 步骤四：连接 AI 服务

1. 在 OpenCode 中执行 `/connect` 命令
2. 选择 **zhipu AI Coding Plan**
3. 输入 API Key
4. 选择模型

### 步骤五：开始开发

在 OpenCode 对话框中输入：

```
请开发 sinh 算子
```

---

## 项目结构

```
ascendc-agent/
├── skills/           # 技能库（开发指导、文档查询）
├── agents/           # Agent 定义
├── examples/         # 示例项目
├── scripts/          # 开发工具脚本
├── docs/             # 项目规范文档
├── CLAUDE.md         # Claude Code 项目指导
└── quickstart.md     # 本文件
```

---

## 下一步

- 查看 [examples/kernel-develop-agents/AGENTS.md](examples/kernel-develop-agents/AGENTS.md) 了解详细的项目配置
- 阅读 [skills/ascendc-kernel-develop-workflow/SKILL.md](skills/ascendc-kernel-develop-workflow/SKILL.md) 了解开发流程
