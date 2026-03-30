本文档汇总了 6 款主流 Code Agent 安装 cann/skills 的方式，涵盖 **脚本安装** 与 **手动安装** 两种安装方式，以及 **项目级** 与 **全局级** 两种安装范围。

***

## 目录

* Skill 目录结构说明

* 各 Agent Skill 目录速查表

* 1\. Claude Code (CLI)

* 2\. OpenCode (CLI)

* 3\. CodeBuddy (IDE)

* 4\. TRAE CN (IDE)

* 5\. Lingma 通义灵码 (IDE)

* 6\. CodeArts Agent 码道 (IDE / VSCode 插件)

***

## Skill 目录结构说明

每个 Skill 是一个**以技能名称命名的文件夹**，其中必须包含 `SKILL.md` 文件，可选包含脚本、引用文档等：

```plaintext
<skill-name>/
├── SKILL.md          # 必须：技能描述与指令（含 YAML frontmatter）
├── scripts/          # 可选：可执行脚本
├── references/       # 可选：参考文档
└── assets/           # 可选：模板与资源文件
```

`SKILL.md` 文件头部必须包含 YAML frontmatter：

```yaml
---
name: skill-name
description: 技能描述，说明何时触发此技能
---

# 技能正文内容...
```

***

## 各 Agent Skill 目录速查表

| **Agent**         | **项目级路径**                                                                                                     | **全局级路径**                                                                                                             |
| ----------------- | ------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| Claude Code       | `.claude/skills/<name>/SKILL.md`                                                                              | `~/.claude/skills/<name>/SKILL.md`                                                                                    |
| OpenCode          | `.opencode/skills/<name>/SKILL.md` 或 `.claude/skills/<name>/SKILL.md` 或<br />`.agents/skills/<name>/SKILL.md` | `~/.config/opencode/skills/<name>/SKILL.md` 或 `~/.claude/skills/<name>/SKILL.md` 或 `~/.agents/skills/<name>/SKILL.md` |
| CodeBuddy         | `.codebuddy/skills/<name>/SKILL.md`                                                                           | `~/.codebuddy/skills/<name>/SKILL.md`                                                                                 |
| TRAE CN           | `.trae/skills/<name>/SKILL.md`                                                                                | `~/.trae-cn/skills/<name>/SKILL.md`                                                                                   |
| Lingma 通义灵码       | `.lingma/skills/<name>/SKILL.md` 或 `.agents/skills/<name>/SKILL.md`                                           | `~/.lingma/skills/<name>/SKILL.md` 或 `~/.agents/skills/<name>/SKILL.md`                                               |
| CodeArts Agent 码道 | `.codeartsdoer/skills/<name>/SKILL.md`                                                                        | `~/.codeartsdoer/skills/<name>/SKILL.md`                                                                              |

***

## 1. Claude Code (CLI)

Claude Code 是 Anthropic 官方 CLI，Skill 项目目录为 `.claude/skills/`，全局目录为 `~/.claude/skills/`。

### 方式一：脚本安装（推荐）

适用于 Ascend C 算子直调开发场景，自动安装 Skills、配置文件及 asc-devkit 工具包。

```bash
# 1. 克隆 CANN Skills 仓库
git clone https://gitcode.com/cann/skills.git

# 2. 进入算子直调示例目录
cd skills/teams/ascendc-kernel-dev-team

# 3. 执行初始化脚本
bash init.sh project claude    # 项目级
bash init.sh global claude     # 全局级
```

### 方式二：手动安装

仅安装 Skills 和 Agents，适用于自定义配置场景。

```bash
# 1. 克隆 CANN Skills 仓库
git clone https://gitcode.com/cann/skills.git
cd skills

# 2. 创建软链接
mkdir -p .claude && ln -s ../skills .claude/skills && ln -s ../agents .claude/agents
```

重启 Claude Code，即可通过 `/skills` 命令查看已加载的 Skills。

***

## 2. OpenCode (CLI)

OpenCode 是开源 CLI Agent，对 Skill 目录兼容性最广，Skill 项目目录同时支持 `.opencode/skills/`、`.claude/skills/` 和 `.agents/skills/` 三种，全局目录同样支持 `~/.opencode/skills/`、`~/.claude/skills/` 和 `~/.agents/skills/` 三种。

### 方式一：脚本安装（推荐）

适用于 Ascend C 算子直调开发场景，自动安装 Skills、配置文件及 asc-devkit 工具包。

```bash
# 1. 克隆 CANN Skills 仓库
git clone https://gitcode.com/cann/skills.git

# 2. 进入算子直调示例目录
cd skills/teams/ascendc-kernel-dev-team

# 3. 执行初始化脚本
bash init.sh project opencode    # 项目级
bash init.sh global opencode     # 全局级
```

### 方式二：手动安装

仅安装 Skills 和 Agents，适用于自定义配置场景。

```bash
# 1. 克隆 CANN Skills 仓库
git clone https://gitcode.com/cann/skills.git
cd skills

# 2. 创建软链接
mkdir -p .opencode && ln -s ../skills .opencode/skills && ln -s ../agents .opencode/agents
```

重启 opencode，即可通过 `/skills` 命令查看已加载的 Skills。

***

## 3. CodeBuddy (IDE)

CodeBuddy 是腾讯云出品的 AI 代码助手，Skill 项目目录为 `.codebuddy/skills/`，全局目录为 `~/.codebuddy/skills/`。

### 仅支持手动安装

```bash
# 1. 克隆 CANN Skills 仓库
git clone https://gitcode.com/cann/skills.git
cd skills

# 2. 创建软链接
mkdir -p .codebuddy && ln -s ../skills .codebuddy/skills && ln -s ../agents .codebuddy/agents
```

***

## 4. TRAE CN (IDE)

TRAE CN是字节跳动出品的 AI IDE，Skill 项目目录为 `.trae/skills/`，全局目录为 `~/.trae-cn/skills/`。仅支持安装 Skills。

### 仅支持手动安装

```bash
# 1. 克隆 CANN Skills 仓库
git clone https://gitcode.com/cann/skills.git
cd skills

# 2. 创建软链接
mkdir -p .trae && ln -s ../skills .trae/skills
```

***

## 5. Lingma 通义灵码 (IDE)

Lingma（通义灵码）是阿里云出品的 AI 代码助手，Skill 项目目录同时支持 `.lingma/skills/` 和 `.agents/skills/` 两种，全局目录同样支持 `~/.lingma/skills/` 和 `~/.agents/skills/` 两种。

### 仅支持手动安装

```bash
# 1. 克隆 CANN Skills 仓库
git clone https://gitcode.com/cann/skills.git
cd skills

# 2. 创建软链接
mkdir -p .lingma && ln -s ../skills .lingma/skills && ln -s ../agents .lingma/agents
```

***

## 6. CodeArts Agent 码道 (IDE / VSCode 插件)

CodeArts Agent 码道 是华为云出品的代码智能体，Skill 项目目录为 `.codeartsdoer/skills/`。全局目录为 `~/.codeartsdoer/skills/`。仅支持安装 Skills。

### 仅支持手动安装

```bash
# 1. 克隆 CANN Skills 仓库
git clone https://gitcode.com/cann/skills.git
cd skills

# 2. 创建软链接
mkdir -p .codeartsdoer && ln -s ../skills .codeartsdoer/skills
```