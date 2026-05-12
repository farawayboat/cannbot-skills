# GitCode MCP Server

为 Claude 和其他 AI 助手提供的 GitCode API MCP 服务，支持仓库、Issue、Pull Request、分支等 152 个工具操作。

> 本 MCP Server 配套的 `cann-community-helper` Skill 位于 `community/cann-community-helper/`，提供 CANN 社区 PR/Issue/Bot 工作流指导。

## 系统架构

```
┌───────────┐
│  开发人员   │
└─────┬─────┘
      │ 自然语言指令
      ▼
┌───────────┐     ┌──────────────────────────────┐
│ Claude    │◄────│ cann-community-helper         │
│ Code      │     │ Skill（工作流规范）            │
└─────┬─────┘     └──────────────────────────────┘
      │ MCP 工具调用
      ▼
┌───────────┐
│ gitcode-  │
│ mcp 服务   │  152 个工具操作 GitCode API
└─────┬─────┘
      │ HTTP 请求
      ▼
┌───────────┐
│ GitCode   │
│ 平台 API  │  仓库 / Issue / PR / ...
└───────────┘
```

## 功能特性

- **152 个工具** 覆盖 GitCode API v5 和 v8
- **3 个工具集等级** 控制上下文占用：
  - `core`（22 个工具，约 2K tokens）— 核心开发流程
  - `extended`（106 个工具，约 10K tokens）— 完整 CRUD 操作
  - `all`（152 个工具，约 15K tokens）— 所有可用接口
- Bearer Token 认证
- 异步 HTTP 连接池

**功能概览：**

- 仓库管理 — 查看仓库、读取文件、创建分支、搜索仓库
- Issue 管理 — 查看/创建 Issue、添加标签、搜索 Issue、关联 Issue
- Pull Request 流程 — 查看/创建/评论/合入 PR
- CANN 社区 Bot 命令 — `/compile`、`/lgtm`、`/approve` 等
- CodeCheck 自动修复 — 解析和修复 CodeCheck 扫描问题
- 组织与成员 — 查看组织信息、成员和仓库
- 标签与里程碑 — 管理标签和里程碑

## 快速开始

### 前置条件

- Python 3.10+
- GitCode 个人访问令牌（[在此获取](https://gitcode.com/setting/token-classic)）

### 安装

```bash
# 进入 MCP Server 目录
cd cannbot-skills/mcp-servers/gitcode-mcp

# 创建虚拟环境
python -m venv .venv
source .venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

### 配置 Claude Code

添加到 `~/.claude.json`：

```json
{
  "mcpServers": {
    "gitcode": {
      "type": "stdio",
      "command": "/path/to/cannbot-skills/mcp-servers/gitcode-mcp/.venv/bin/python",
      "args": ["/path/to/cannbot-skills/mcp-servers/gitcode-mcp/server.py"],
      "env": {
        "GITCODE_TOKEN": "your-token-here",
        "GITCODE_TOOLSETS": "all"
      }
    }
  }
}
```

### 配置 OpenCode

添加到项目目录的 `.opencode.json`：

```json
{
  "mcpServers": {
    "gitcode": {
      "command": "/path/to/cannbot-skills/mcp-servers/gitcode-mcp/.venv/bin/python",
      "args": ["/path/to/cannbot-skills/mcp-servers/gitcode-mcp/server.py"],
      "env": {
        "GITCODE_TOKEN": "your-token-here",
        "GITCODE_TOOLSETS": "all"
      }
    }
  }
}
```

## 工具集说明

| 等级 | 工具数 | 约 Tokens | 说明 |
|------|--------|-----------|------|
| `core` | 22 | ~2K | 仓库、文件、分支、提交、Issue、PR、搜索 |
| `extended` | 106 | ~10K | + 标签、里程碑、Tag、Release、Webhook、组织、成员 |
| `all` | 152 | ~15K | + 企业、保护分支/Tag、PR 评审者/测试者 |

完整的工具清单请见 [`docs/tools-reference.md`](docs/tools-reference.md)。

## 环境变量

| 变量 | 必需 | 默认值 | 说明 |
|------|------|--------|------|
| `GITCODE_TOKEN` | 是 | — | GitCode 个人访问令牌 |
| `GITCODE_TOOLSETS` | 否 | `all` | 工具集等级：`core`、`extended`、`all` 或逗号分隔组合 |

也可以在 `mcp-servers/gitcode-mcp/` 目录下创建 `.env` 文件配置这些变量。

## 相关 Skill

本 MCP Server 配套的 `cann-community-helper` Skill 位于仓库 `community/cann-community-helper/`，提供：

- **创建 PR** — 使用模板创建 PR，触发 `/compile` 进行 CI 编译
- **代码检视** — 检视 PR 代码，提交 `/lgtm` 评论
- **自动检视** — 集成 ascendc-code-review 进行自动化代码检视
- **CodeCheck 修复** — 解析并自动修复 CodeCheck 扫描问题
- **Bot 命令** — 触发 `/compile`、`/lgtm`、`/approve`、`/check-pr`、`/merge` 等
- **创建 Issue** — 使用 CANN 社区模板创建 Issue
- **PR 合入排查** — 诊断并解决 PR 合入失败问题

查看完整的 Skill 文档：[community/cann-community-helper/SKILL.md](../../community/cann-community-helper/SKILL.md)
