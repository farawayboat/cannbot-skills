# 仓库管理简化脚本使用指南

## 📋 概述

`scripts/sync-public-dependencies.py` 是一个增强版的仓库管理脚本（Python 实现，零外部依赖），用于自动从远程 Git 仓库拉取最新的开源仓内容，清理私仓中与开源仓重复的内容，自动补全 Teams 的 agents 依赖声明，并同步 Team 依赖的开源内容。

### ✨ 核心特性

- **自动拉取**：首次 `git clone`，后续自动 `git pull` 拉取最新代码
- **零外部依赖**：纯 Python 标准库实现，无需安装 jq、awk 等工具
- **缓存机制**：缓存在 `scripts/.public-repo-cache/` 目录
- **灵活覆盖**：支持手动指定本地路径跳过 Git 拉取
- **自动补全 agents 声明**：根据映射表自动为 Teams 补全缺失的 `agents:` 依赖声明
- **白名单保护**：通过 `scripts/private-protect.list` 保护私仓特有内容不被开源仓覆盖
- **预览模式**：`--dry-run` 支持预览操作而不实际修改文件

## 🎯 核心功能

### 1. 清理模式 (`--clean`)
- 自动扫描私仓和开源仓的 skills/agents/teams 目录
- 找出重复内容（同名）
- 白名单中的重复项保留，非白名单的重复项删除
- 显示处理结果（保留/删除清单）

### 2. 同步模式 (`--sync` 或默认)
- **自动拉取**：首次克隆远程仓库，后续自动 git pull 更新
- **自动补全 agents 声明**：根据映射表为缺少 `agents:` 声明的 Team 自动插入
- 扫描所有 teams 的 AGENTS.md
- 提取依赖的 skills/agents/teams
- 从开源仓同步缺失的依赖
- 检测更新：白名单项跳过覆盖，非白名单项自动覆盖
- 同步私仓特有 agent 的 skills 依赖

### 3. 完整模式 (`--all`)
- **自动拉取**：确保使用最新的开源仓代码
- 先执行清理模式（白名单项保留，非白名单项删除）
- 再自动补全 agents 声明
- 最后执行同步模式（白名单项跳过覆盖，非白名单项同步更新）

## 📖 使用方式

### 基本用法

```bash
# 查看帮助信息
python3 scripts/sync-public-dependencies.py --help

# 清理重复内容
python3 scripts/sync-public-dependencies.py --clean

# 同步依赖（自动补全 agents 声明 + 同步）
python3 scripts/sync-public-dependencies.py --sync
python3 scripts/sync-public-dependencies.py  # 默认就是 --sync

# 完整流程：清理 + 补全 agents + 同步
python3 scripts/sync-public-dependencies.py --all

# 预览模式（不实际修改文件）
python3 scripts/sync-public-dependencies.py --dry-run
python3 scripts/sync-public-dependencies.py --dry-run --all
```

### 高级用法

```bash
# 只处理指定 team
python3 scripts/sync-public-dependencies.py --sync --team ops-direct-invoke

# 指定开源仓 Git 地址（默认: https://gitcode.com/cann/skills.git）
PUBLIC_REPO_URL=https://your-git/repo.git python3 scripts/sync-public-dependencies.py --all

# 使用本地路径（跳过 Git 拉取）
PUBLIC_REPO=/path/to/local/repo python3 scripts/sync-public-dependencies.py --all

# 自定义缓存路径
PUBLIC_REPO_CACHE=/custom/cache/path python3 scripts/sync-public-dependencies.py --all
```

## 🔧 参数说明

| 参数 | 说明 |
|------|------|
| `--clean` | 清理模式：删除私仓中与开源仓重复的内容 |
| `--sync` | 同步模式：自动补全 agents 声明 + 同步 Team 依赖的开源内容（默认） |
| `--all` | 完整模式：先清理重复，再补全 agents 声明，最后同步依赖 |
| `--team <name>` | 只处理指定 team |
| `--dry-run` | 预览模式，不实际修改文件 |
| `--help` | 显示帮助信息 |

## 📊 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `PUBLIC_REPO_URL` | `https://gitcode.com/cann/skills.git` | 开源仓 Git 地址 |
| `PUBLIC_REPO_CACHE` | `scripts/.public-repo-cache` | 本地缓存路径（相对于脚本目录） |
| `PUBLIC_REPO` | 使用缓存路径 | 手动指定开源仓本地路径（设置后跳过 Git 拉取） |
| `PRIVATE_REPO` | `.` | 私仓路径（默认当前目录） |
| `PRIVATE_PROTECT_LIST` | `scripts/private-protect.list` | 白名单文件路径（不存在时保护全部私仓内容） |

### 环境变量优先级

1. `PUBLIC_REPO` 如果手动指定，则直接使用该路径，**跳过 Git 拉取**
2. 否则使用 `PUBLIC_REPO_CACHE` 作为本地缓存
3. 首次运行自动 `git clone`，后续运行自动 `git pull`

## 📝 输出说明

所有操作信息直接在终端输出，无需查看日志文件。

### 输出格式
- `[时间戳] [状态] 内容`

### 输出状态
- `[DELETED]`: 已删除重复内容
- `[PROTECTED]`: 白名单保护，已跳过
- `[SYNCED]`: 已同步依赖

### 输出示例
```
[2026-04-06 16:16:03] [DELETED] skill/ascendc-code-review
[2026-04-06 16:16:03] [SYNCED] skill/ascendc-code-review: /path/to/cache/skills/ascendc-code-review → ./skills/ascendc-code-review
[2026-04-06 16:16:03] [SYNCED] skill/ascendc-docs-search: /path/to/cache/skills/ascendc-docs-search → ./skills/ascendc-docs-search
```

### Git 拉取输出
首次运行时会显示克隆信息，后续运行显示拉取更新信息：
```
=========================================
检查/拉取开源仓...
仓库地址: https://gitcode.com/cann/skills.git
缓存路径: /path/to/scripts/.public-repo-cache
=========================================
首次使用，正在克隆开源仓...
✅ 开源仓克隆完成
```
或
```
=========================================
检查/拉取开源仓...
=========================================
发现本地缓存，正在拉取最新代码...
✅ 开源仓缓存已更新
```

## 🎨 输出说明

### 颜色标记
- 🟦 **蓝色**: 信息提示
- 🟩 **绿色**: 成功操作
- 🟨 **黄色**: 警告/更新
- 🟩 **红色**: 错误

### 状态标记
- ✅ 成功同步/更新/删除
- ✓ 已存在且无更新
- ⚠️ 有更新并自动覆盖（非白名单项）
- 🔒 白名单保护，跳过操作
- ❌ 开源仓不存在

## 📋 使用场景

### 场景 1: 初始化新仓库
```bash
# 完整流程：自动拉取 + 清理 + 同步
python3 scripts/sync-public-dependencies.py --all
```

### 场景 2: 定期更新依赖
```bash
# 自动 git pull + 补全 agents 声明 + 同步依赖
python3 scripts/sync-public-dependencies.py --sync
```

### 场景 3: 清理重复内容
```bash
# 清理重复内容（直接删除，无需确认）
python3 scripts/sync-public-dependencies.py --clean
```

### 场景 4: 更新单个 Team
```bash
# 只同步 ops-registry-invoke 的依赖
python3 scripts/sync-public-dependencies.py --sync --team ops-registry-invoke
```

### 场景 5: 预览变更（不修改文件）
```bash
# 预览模式：查看将补全哪些 agents 声明、同步哪些依赖
python3 scripts/sync-public-dependencies.py --dry-run
```

### 场景 6: 使用其他 Git 仓库
```bash
# 指定不同的远程仓库
PUBLIC_REPO_URL=https://your-git/repo.git python3 scripts/sync-public-dependencies.py --all
```

### 场景 7: 离线/本地模式
```bash
# 使用本地路径，跳过 Git 拉取
PUBLIC_REPO=/path/to/local/repo python3 scripts/sync-public-dependencies.py --all
```

## ⚙️ 依赖要求

### 必需工具
- `python3` (3.6+)
- `git` - 版本控制工具（用于自动拉取远程仓库）

> **无需安装额外工具**：脚本使用 Python 标准库实现，不依赖 jq、awk、sha256sum 等外部命令。

## 🔍 验证结果

### 检查 Skills 数量
```bash
ls -1 skills/ | wc -l
```

### 检查依赖是否同步
```bash
# 检查特定 skill 是否存在
ls -1 skills/ | grep ascendc-docs-search

# 查看所有同步的 skills
ls -1 skills/
```

### 查看同步输出
```bash
# 执行同步命令时直接查看输出
python3 scripts/sync-public-dependencies.py --sync

# 仅查看同步摘要（脚本末尾自动显示）
python3 scripts/sync-public-dependencies.py --sync 2>&1 | tail -20
```

## 🚨 注意事项

1. **备份重要**: 执行清理前建议备份重要内容
2. **网络连接**: 首次运行需要网络连接以克隆远程仓库
3. **Git 依赖**: 脚本需要 git 工具进行远程仓库拉取
4. **缓存目录**: 缓存在 `scripts/.public-repo-cache/` 目录，不要手动删除
5. **权限问题**: 确保对私仓有写权限
6. **Team 配置**: Team 的 AGENTS.md 必须正确声明依赖
7. **手动覆盖**: 设置 `PUBLIC_REPO` 环境变量可跳过 Git 拉取
8. **agents 映射表**: 脚本内硬编码了 `team_agents` 映射表，新增 Team/Agent 需更新脚本
9. **预览优先**: 建议先用 `--dry-run` 预览变更，确认无误后再正式执行
10. **白名单维护**: 新增私仓特有内容时，需手动添加到 `scripts/private-protect.list`，否则清理/同步时可能被覆盖或删除

## 🐛 常见问题

### Q1: 提示 "python3: command not found"
**A**: 安装 Python 3：
```bash
# Ubuntu/Debian
sudo apt-get install python3

# CentOS/RHEL
sudo yum install python3

# macOS
brew install python3
```

### Q2: 提示 "克隆开源仓失败"
**A**: 检查网络连接和 Git 地址：
```bash
# 测试网络
git ls-remote https://gitcode.com/cann/skills.git

# 指定正确的 Git 地址
PUBLIC_REPO_URL=https://correct-git/repo.git python3 scripts/sync-public-dependencies.py --sync
```

### Q3: 提示 "开源仓路径不存在"
**A**: 如果手动指定了 PUBLIC_REPO，检查路径是否正确：
```bash
# 使用绝对路径
PUBLIC_REPO=/absolute/path/to/public python3 scripts/sync-public-dependencies.py --sync
```

### Q4: 如何清除缓存重新克隆？
**A**: 删除缓存目录后重新运行：
```bash
rm -rf scripts/.public-repo-cache
python3 scripts/sync-public-dependencies.py --sync
```

### Q5: 同步后某些依赖仍然缺失
**A**: 检查 Team 的 AGENTS.md 是否正确声明依赖：
```yaml
---
skills:
  - ascendc-docs-search
  - ascendc-precision-debug
agents:
  - ascendc-ops-architect
---
```

### Q6: 如何查看历史同步记录？
**A**: 所有同步信息直接在终端输出，如需保存可重定向输出：
```bash
python3 scripts/sync-public-dependencies.py --sync 2>&1 | tee sync-output.log
```

### Q7: 如何保护私仓特有内容不被覆盖？
**A**: 将需要保护的项添加到白名单文件 `scripts/private-protect.list`：
```bash
# 添加保护的 skill
echo "skill:my-private-skill" >> scripts/private-protect.list

# 添加保护的 agent
echo "agent:my-private-agent" >> scripts/private-protect.list
```
白名单中列出的项在清理时不会被删除，在同步时不会被开源仓覆盖。

### Q8: 白名单文件被删除了会怎样？
**A**: 白名单文件不存在时，脚本会**保护全部私仓内容**（等同于所有项都在白名单中）。这是安全兜底机制，不会因文件丢失而导致私仓内容被意外删除。

### Q9: 如何临时禁用白名单保护？
**A**: 创建一个空的白名单文件即可禁用保护（所有项都不在白名单中，等同于无保护）：
```bash
# 方法1：指向空文件
PRIVATE_PROTECT_LIST=/dev/null python3 scripts/sync-public-dependencies.py --all

# 方法2：创建临时空文件
touch /tmp/empty-whitelist && PRIVATE_PROTECT_LIST=/tmp/empty-whitelist python3 scripts/sync-public-dependencies.py --all
```

## 🔄 Git 缓存管理

### 缓存位置
- 默认路径：`scripts/.public-repo-cache/`
- 可通过 `PUBLIC_REPO_CACHE` 环境变量修改

### 缓存操作
```bash
# 查看缓存状态
cd scripts/.public-repo-cache && git status

# 手动拉取更新
cd scripts/.public-repo-cache && git pull

# 清除缓存（下次运行会自动重新克隆）
rm -rf scripts/.public-repo-cache
```

### 缓存更新机制
- **首次运行**：`git clone` 完整仓库
- **后续运行**：`git pull --rebase` 拉取最新代码
- **失败处理**：如果 pull 失败，继续使用本地缓存

## 🤖 Teams Agents 依赖自动补全

脚本内置 `team_agents` 映射表，在同步前自动检查每个 Team 的 AGENTS.md 是否缺少 `agents:` 声明，如缺少则自动插入。

### 映射表

| Team | Agents |
|------|--------|
| `ascendc-review-team` | `ascendc-ops-reviewer` |
| `ops-registry-invoke` | `ascendc-ops-architect`, `ascendc-ops-developer`, `ascendc-ops-reviewer`, `ascendc-ops-tester` |
| `ops-direct-invoke` | `ascendc-kernel-architect`, `ascendc-kernel-developer`, `ascendc-kernel-reviewer` |

### 插入规则

- 仅在 AGENTS.md 中**不存在** `agents:` 段时才插入
- `agents:` 段插入到 `skills:` 段之后
- 已存在 `agents:` 声明的 Team 会被跳过
- `--dry-run` 模式下只输出预览信息，不修改文件

### 新增 Team/Agent

如需为新 Team 添加 agents 映射，编辑 `scripts/sync-public-dependencies.py` 中的 `TEAM_AGENTS` 字典：

```python
TEAM_AGENTS = {
    "ascendc-review-team": ["ascendc-ops-reviewer"],
    "ops-registry-invoke": [
        "ascendc-ops-architect",
        "ascendc-ops-developer",
        "ascendc-ops-reviewer",
        "ascendc-ops-tester",
    ],
    "ops-direct-invoke": [
        "ascendc-kernel-architect",
        "ascendc-kernel-developer",
        "ascendc-kernel-reviewer",
    ],
    # 新增映射示例：
    # "new-team": ["new-agent-1", "new-agent-2"],
}
```

## 🤖 Agent Skills 自动同步

### 同步范围
脚本会自动同步以下 agent 的 skills 依赖：
1. **从开源仓同步的 agent**：同步时自动同步其 skills
2. **私仓特有的 agent**：即使 agent 本身不同步，也会同步其 skills

### 解析逻辑
- 优先从私仓读取 `agents/{agent_name}/AGENT.md` 或 `agents/{agent_name}/{agent_name}.md`
- 如果私仓不存在，再从开源仓读取
- 提取 `skills:` 字段中的所有 skill 名称

### 同步策略
| Skill 来源 | 处理方式 |
|-----------|---------|
| 开源仓存在 | 从开源仓同步到私仓 |
| 私仓特有 | 跳过（已在私仓中） |
| 两边都不存在 | 跳过并记录日志 |

### 示例
`ascendc-ops-developer`（私仓特有 agent）依赖 7 个 skills：
- ✅ `ascendc-tiling-design` - 从开源仓同步
- ✅ `ascendc-ut-develop` - 从开源仓同步
- ✅ `ascendc-runtime-debug` - 从开源仓同步
- ✅ `ascendc-precision-debug` - 从开源仓同步
- ⏭️ `ascendc-performance-analysis` - 私仓特有，跳过
- ⏭️ `ascendc-direct-invoke-template` - 私仓特有，跳过
- ⏭️ `ascendc-registry-invoke-template` - 私仓特有，跳过

## 🛡️ 白名单保护机制

脚本通过白名单文件保护私仓特有内容，防止被开源仓覆盖或删除。

### 白名单文件

- **路径**：`scripts/private-protect.list`（与脚本同目录）
- **可通过环境变量覆盖**：`PRIVATE_PROTECT_LIST=/path/to/your.list`
- **默认行为**：白名单文件不存在时，**保护全部私仓内容**

### 文件格式

```
# 注释行（以 # 开头）
# 格式：type:name（每行一条）

# Skills
skill:ascendc-docs-search
skill:ascendc-docs-gen

# Agents
agent:ascendc-ops-architect

# Teams
team:ops-direct-invoke
```

也支持不带前缀的简写格式（纯名称，匹配所有类型）：
```
ascendc-docs-search
```

### 保护范围

| 模式 | 白名单项 | 非白名单项 | 白名单文件不存在时 |
|------|---------|-----------|-----------------|
| `--clean` | 🔒 保留 | ✅ 删除 | 🔒 全部保留 |
| `--sync` | 🔒 跳过覆盖 | ⚠️ 自动覆盖 | 🔒 全部跳过覆盖 |
| `--all` | 🔒 保留+跳过 | ✅ 删除+覆盖 | 🔒 全部保护 |

### 当前白名单内容

```
# Skills
skill:ascendc-docs-search
skill:ascendc-docs-gen
skill:ascendc-performance-analysis
skill:ascendc-direct-invoke-template
skill:ascendc-registry-invoke-template
skill:cann-simulator
skill:session-archive

# Agents
agent:ascendc-ops-architect
agent:ascendc-ops-developer
agent:ascendc-ops-tester

# Teams
team:ops-direct-invoke
team:ops-registry-invoke
team:ascendc-review-team
```

### 管理白名单

新增私仓特有内容时，需要手动将其添加到白名单：

```bash
# 编辑白名单文件
vim scripts/private-protect.list

# 添加新保护的项（格式：type:name）
echo "skill:new-private-skill" >> scripts/private-protect.list
echo "agent:new-private-agent" >> scripts/private-protect.list
```

## 🚀 Team 安装脚本

每个 Team 目录下提供独立的 `install.sh` 安装脚本，自动解析并安装该 Team 的所有依赖（含 agent 传递依赖的 skills）：

```bash
# 安装 ops-direct-invoke 团队依赖
cd teams/ops-direct-invoke && bash install.sh

# 安装 ops-registry-invoke 团队依赖
cd teams/ops-registry-invoke && bash install.sh

# 安装 ascendc-review-team 团队依赖
cd teams/ascendc-review-team && bash install.sh

# 指定全局安装 + Claude Code
bash install.sh global claude
```
