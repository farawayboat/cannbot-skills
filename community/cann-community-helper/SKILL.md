---
name: cann-community-helper
description: >
  Assist CANN (Ascend) community developers with GitCode workflow operations.
  Use this skill whenever the user mentions: CANN / 昇腾 / Ascend community,
  GitCode operations, creating/submitting PRs, reviewing code (检视代码/评审),
  fixing review comments (修复检视意见), fixing codecheck issues (修复codecheck/自动修复扫描),
  creating issues, triggering bot commands
  (/lgtm, /approve, /check-pr, /compile, /merge), managing labels (/kind, /priority,
  /sig, /label), assigning issues (/assign, /unassign), or any GitCode fork-based
  workflow. Also trigger on phrases like "提PR", "创PR", "合入", "打标签", "触发编译",
  "检视意见", "评论PR", "修复codecheck", "自动修复codecheck", "处理codecheck报告".
  This skill is specifically for CANN community conventions — do not use it for
  generic GitHub/GitLab workflows unless they involve CANN community operations.
---

# CANN 社区助手

## 概述

帮助 CANN（昇腾/Ascend）开源社区开发者在 GitCode 平台上完成日常协作流程。社区使用 **Bot 机器人** 管理 PR 和 Issue，所有操作通过评论命令触发。

**核心原则：** CANN 社区的 PR 和 Issue 由 Bot 管理，开发者通过在 PR/Issue 下评论特定命令来驱动流程（打标签、编译、合入等）。不要手动添加标签或直接操作仓库设置。

## ⛔ 铁律

**禁止未经用户确认直接提交代码。**

任何代码修改（包括 CodeCheck 自动修复、检视意见修复等）在提交前必须：

1. **展示修改内容** — 向用户展示完整的 diff 或修改摘要
2. **等待用户检视确认** — 用户明确同意后才可执行提交
3. **禁止自动推送** — 即使修复流程完整，也不能跳过用户确认环节

**例外情况：** 仅当用户明确说"直接提交"、"不用确认"、"立即推送"等授权语句时，方可执行提交操作。

**推送前自动拉取最新代码：**

在执行 `git push origin` 推送代码到个人 fork 前，**自动**从远程目标分支拉取最新代码（无需用户确认）：

1. **自动 rebase** — 默认从 `master` 分支使用 rebase 方式拉取上游最新代码
2. **分支优先级** — 若用户已指定目标分支则使用用户指定的分支，否则默认 `master`
3. **自动执行** — 直接执行，不询问用户：
   ```bash
   git fetch upstream
   git rebase upstream/<目标分支，默认master>
   ```
4. **处理冲突** — 若 rebase 有冲突，告知用户解决冲突后继续
5. **继续推送** — rebase 成功后，自动执行 `git push origin <branch-name>`

此规则适用于所有涉及推送的操作：创建 PR、修复 CodeCheck、修复检视意见等。

**🔴 重要：优先使用 GitCode MCP 工具**

本技能**优先使用 GitCode MCP Server 提供的工具**来完成 GitCode API 操作。GitCode MCP 工具列表：

| MCP 工具 | 用途 |
|---------|------|
| `gitcode_get_repo` | 获取仓库信息 |
| `gitcode_create_pull` | 创建 PR/MR |
| `gitcode_get_pull` | 获取 PR 详情 |
| `gitcode_update_pull` | 更新 PR |
| `gitcode_create_pull_comment` | 在 PR 下评论 |
| `gitcode_list_pull_comments` | 获取 PR 评论列表 |
| `gitcode_list_pull_files` | 获取 PR 修改文件列表 |
| `gitcode_create_issue` | 创建 Issue |
| `gitcode_get_issue` | 获取 Issue 详情 |
| `gitcode_update_issue` | 更新 Issue |
| `gitcode_create_issue_comment` | 在 Issue 下评论 |
| `gitcode_create_fork` | Fork 仓库 |
| `gitcode_list_branches` | 获取分支列表 |

## 平台信息

- **代码托管：** GitCode (gitcode.com) — GitCode MCP 已集成 GitCode API
- **上游仓库：** `https://gitcode.com/cann/<repo-name>`
- **Fork 地址：** `https://gitcode.com/<user>/<repo-name>`
- **认证方式：** GitCode MCP 通过 `GITCODE_TOKEN` 环境变量认证
- **社区组织：** cann（昇腾组织）

## 适用仓库

本 skill 适用于 CANN 组织（https://gitcode.com/cann）下的以下公共仓库：

**核心基础设施：** community, infrastructure, manifest, .gitcode, release-management, cann-agreements

**编译器与运行时：** ge, runtime, driver, metadef, oam-tools, graph-autofusion

**Ascend C 编程体系：** asc-devkit, asc-tools, pyasc, pypto, atvc, atvoss, pto-isa, shmem

**通信库：** hccl, hcomm, hixl, sip

**算子加速库：** ascend-boost-comm, ascend-transformer-boost

**基础算子库：** opbase, ops-blas, ops-math, ops-nn, ops-cv, ops-tensor, ops-rand, ops-fft, ops-solver, ops-sparse, ops-collections, ops-transformer, catlass, catccos, cann-samples

**模型压缩与推理：** amct, triton-inference-server-ge-backend, asnumpy

**示例与学习：** cann-recipes-infer, cann-recipes-train, cann-recipes-harmony-infer, cann-recipes-embodied-intelligence, cann-recipes-spatial-intelligence, cann-learning-hub

**框架适配：** tensorflow, xla-npu, torchtitan-npu

**电力行业 SIG：** elec-ops-inspection, elec-ops-prediction, elec-ops-simulation

**材料化学：** mat-chem-sim-pred

**工具与测试：** cann-bench, cannbot-skills, cann-spack-package, cann-competitions, cmake, cann-infra-mcp, ops-test-kit

> **数据来源**：通过 `gitcode_list_org_repos(org="cann")` 获取，每分钟自动更新。仓库列表可能随时间变化，以 GitCode 页面实际显示为准。

## 依赖

本 skill 依赖以下组件和其他 skill 配合使用：

| 依赖 | 类型 | 用途 | 获取方式 |
|------|------|------|---------|
| `ascendc-code-review` | Skill | PR 代码检视引擎，提供 C++/Python/Kernel 代码安全与规范检查 | 执行 `scripts/install-ascendc-code-review.sh` 安装 |
| GitCode MCP Server | MCP | 提供所有 GitCode API 操作工具（PR、Issue、评论等） | `mcp-servers/gitcode-mcp/server.py`，需配置 `GITCODE_TOKEN` 和 `GITCODE_TOOLSETS` |
| Git Worktree | Git 功能 | 在不影响当前工作区的情况下 checkout PR 源分支进行检视 | Git 内置，无需安装 |

> **注意**：`ascendc-code-review` skill 仅在执行 PR 检视时需要。创建 PR、修复 CodeCheck、管理 Issue 等其他操作不依赖该 skill。

## 工作流程

### 0. 前置准备

在执行任何操作前，先确认以下信息：

1. **当前目录** — 确认用户在本地的哪个仓库目录中工作
2. **Git 远程配置** — 检查 `git remote -v`，确认 `origin`（fork）和 `upstream`（上游社区仓库）的配置
3. **当前分支** — 确认当前所在分支和工作区状态（`git status`）
4. **🔴 GitCode MCP 可用性** — **优先检查 GitCode MCP 工具是否可用**，直接使用 MCP 工具执行操作
5. **目标仓库信息** — 明确用户要操作的目标仓库名称、PR/Issue 编号

### 1. 创建 PR (Pull Request)

CANN 社区使用 fork 工作流。完整流程：

```bash
# 1. 确保本地分支基于上游最新代码
git fetch upstream
git rebase upstream/master
# 或: git merge upstream/master

# 2. 如果需要，先执行本地编译验证
# (CANN 的编译命令视具体仓库而定)

# 3. 推送代码到个人 fork
git push origin <branch-name>
```

**推送前自动从远程目标分支拉取最新代码（默认 rebase master），无需用户确认。**

**🔴 使用 GitCode MCP 创建 PR：**

```
# 使用 MCP 工具创建 PR
gitcode_create_pull(
  owner="cann",
  repo="<repo-name>",
  title="<PR标题>",
  body="<PR描述（使用模板）>",
  head="<源分支>",          # 格式: <username>:<branch-name>
  base="<目标分支>"         # 通常为 master 或 main
)
```

**注意：** GitCode API 中 `head` 参数格式为 `<username>:<branch-name>`，表示从哪个用户的 fork 分支合并。

**PR 创建后的关键步骤：**

**🔴 重要：触发 CI 编译（需用户确认）**
在 CANN 社区仓库中，**必须通过在 PR 下添加 `/compile` 评论来触发 CI 编译流水线**。这是唯一触发编译的方式！

**⚠️ 用户确认流程：**
创建 PR 后，**不要自动触发编译**，需要：
1. **告知用户 PR 创建成功** — 提供 PR 编号和链接
2. **询问用户是否触发编译** — "是否触发 `/compile` 编译流水线？"
3. **等待用户确认** — 用户明确同意后（说"触发"、"编译"、"确认"）才执行
4. **触发编译** — 使用 GitCode MCP 评论 `/compile`

**使用 GitCode MCP 触发编译：**

```
# 用户确认后，使用 MCP 工具评论触发编译
gitcode_create_pull_comment(
  owner="cann",
  repo="<repo-name>",
  number=<PR编号>,
  body="/compile"
)
```

**PR 描述模板**

CANN 社区要求使用特定模板填写 PR 描述。创建 PR 时请使用以下格式：

```markdown
## 描述
<!--在这里详细描述你的改动，包括改动的原因和所采取的方法。-->

## 关联的Issue
<!-- 如果这个PR是为了解决特定的Issue，请在这里提供Issue链接。例如：关联Issue #000-->
<!-- 如果这个PR是为了解决特定的问题单，请在这里描述问题单单号。-->

## 测试
<!--描述进行了哪些测试来验证你的改动。包括但不限于二级冒烟、算子泛化等。-->

## 文档更新
<!--如果这个PR包含文档的更新，请在这里指出。例如：更新了README.md文件。-->

## 类型标签
<!--  [x] 表示选中 -->
- [ ] 🐛 Bug 修复
- [ ] ✨ 新特性
- [ ] ⚡ 性能优化
- [ ] ♻️ 重构
- [ ] 🧪 测试
- [ ] 📦 构建/CI
- [ ] 🔧 配置变更
- [ ] 📝 文档更新
- [ ] ⬆️ 依赖升级
- [ ] 🔒 安全修复
- [ ] 🧹 代码清理
- [ ] ❓ 其他，请描述：
```

**PR 标题规范：**
- 不要以 `[WIP]` 开头，否则 PR 无法合入
- 建议格式：`<type>(<scope>): <description>` 例如 `fix(operator): resolve memory leak in ...`

**PR 描述中关联 Issue：**
- 使用 `Closes #ISSUE_NUMBER` 或 `Fixes #ISSUE_NUMBER` 语法自动关联 Issue
- **⚠️ 重要：不要关联已关闭的 Issue**
  - 关联前需检查 Issue 状态，使用 `gitcode_get_issue` 获取 Issue 详情
  - 若 Issue 的 `state` 为 `closed`，不要在 PR 描述中关联该 Issue
  - 关联已关闭的 Issue 会导致 PR 无法正常合入或产生不必要的关联关系

### 2. 检视代码 (Code Review)

当需要审查 PR 的代码变更时（触发短语如"检视 PR #xxx"、"review PR"、"输出检视意见报告"、"帮我检视这个 PR"等），执行以下统一流程。流程以 `ascendc-code-review` skill 为检视引擎，区别仅在于是否需要创建 worktree 隔离工作区。

**场景判断：**
- **无需 worktree** — 当前工作区已在 PR 源分支上，直接检视
- **需要 worktree** — 当前工作区在无关分支上，需创建 worktree checkout PR 源分支以保护用户当前工作区

**前置条件检查：**

1. **检查 ascendc-code-review skill 安装状态**
   - 检查 `.claude/skills/ascendc-code-review/SKILL.md` 是否存在
   - 若不存在，询问用户是否安装，执行 `scripts/install-ascendc-code-review.sh`

2. **检查 GitCode MCP 工具可用性**
   - 确认 MCP 工具 `gitcode_get_pull`、`gitcode_list_pull_files`、`gitcode_update_pull` 可用
   - 若不可用，提示用户检查 MCP 配置

3. **获取 PR 编号**
   - 从用户输入中提取 PR 编号（如"检视 PR #123"中的 123）
   - 仓库 owner 和 repo 名称从 PR 链接或用户输入中确定

**完整流程：**

**步骤 1：获取 PR 信息**

使用 GitCode MCP 获取 PR 详情：

```
gitcode_get_pull(
  owner="<仓库owner>",      # cann
  repo="<仓库名>",
  number=<PR编号>
)
```

获取信息：
- PR 源分支名称、源仓库 owner（fork 仓库）、目标分支
- PR 修改的文件列表（使用 `gitcode_list_pull_files`）

**步骤 2：准备检视环境**

根据场景判断是否需要创建 worktree：

**当前在 PR 源分支上（无需 worktree）：**
直接在当前目录检视修改的文件。

**当前不在 PR 源分支上（需要 worktree）：**

使用 git worktree 保护用户当前工作区：

```bash
# 记录当前分支
CURRENT_BRANCH=$(git rev-parse --abbrev-ref HEAD)

# 创建 worktree 目录
WORKTREE_PATH=".claude/worktrees/pr-review-${PR_NUMBER}"
mkdir -p "$WORKTREE_PATH"

# 添加 worktree（空目录，无分支）
git worktree add --detach "$WORKTREE_PATH"

# 在 worktree 中 fetch PR 源分支
cd "$WORKTREE_PATH"
git fetch upstream pull/${PR_NUMBER}/head:pr-${PR_NUMBER}-head
git checkout pr-${PR_NUMBER}-head
```

命名规则：
- worktree 目录：`.claude/worktrees/pr-review-{PR号}`
- 临时分支：`pr-{PR号}-head`

**步骤 3：调用 ascendc-code-review skill 检视**

对 PR 修改的文件逐个检视：

- **参数1：代码片段** — 读取修改的文件内容
- **参数2：检视规则描述** — 根据文件类型选择规范：
  | 文件类型 | 规范文档 |
  |---------|---------|
  | `.cpp`, `.h`, `.cc` | cpp-secure.md |
  | Kernel 相关文件 | ascendc-api.md + ascendc-perf.md |
  | `.py` | python-secure.md |

检视方式：
1. 传递修改的文件列表给 `/ascendc-code-review` skill 进行代码检视
2. 汇总所有检视结果
3. 计算风险等级分布（CRITICAL/HIGH/MEDIUM）

**检视要点：**
- 检查代码风格是否符合 CANN 社区规范
- 检查是否有安全检查问题
- 检查是否有内存泄漏风险（CANN 是 C/C++ 项目较多的社区）
- 检查注释和文档是否完整

**步骤 4：生成报告并更新 PR 描述**

检视报告输出到 **PR 描述（body）** 中展示，而非评论。因为 PR 评论区的检视报告容易被页面折叠，导致不可见。

**报告占位标记：** 使用 `<!-- CODE_REVIEW_REPORT -->` 和 `<!-- /CODE_REVIEW_REPORT -->` 包裹检视报告内容。若 PR 描述中已存在标记，覆盖标记之间的内容；否则追加到描述末尾。

**获取当前模型名称：**
- 通过环境变量 `$ANTHROPIC_MODEL` 获取（如 `DeepSeek-V3.2`、`claude-sonnet-4-6` 等）
- 若环境变量为空，使用默认值 "Unknown"

**操作流程：**

```
# 1. 先获取 PR 当前的 body
gitcode_get_pull(
  owner="<仓库owner>",
  repo="<仓库名>",
  number=<PR编号>
)
# 从返回结果中提取 body 字段

# 2. 构建检视报告内容（Markdown 格式，带占位标记）
review_report = "<!-- CODE_REVIEW_REPORT -->
## 🤖 自动代码检视报告

**检视状态：** 完成 ✅

**摘要：**
- 检视文件数：X 个
- 发现风险点：Y 个（CRITICAL: N, HIGH: M, MEDIUM: K）

**详细问题列表：**

| 文件 | 行号 | 风险等级 | 问题类型 | 描述 |
|------|------|---------|---------|------|
| file.cpp | 123 | HIGH | 内存安全 | xxx |
| ... | ... | ... | ... | ... |

---
**检视信息：**
- Agent: Claude Code CLI
- Model: {从 $ANTHROPIC_MODEL 环境变量获取，若为空则填 \"Unknown\"}
- Skill: ascendc-code-review

💡 此报告由 ascendc-code-review skill 自动生成，仅供参考。
<!-- /CODE_REVIEW_REPORT -->"

# 3. 更新 PR body
# 若 body 中已有 "<!-- CODE_REVIEW_REPORT -->" 标记：
#   → 替换标记及其之间的内容为 review_report
# 若 body 中没有该标记：
#   → 将 review_report 追加到 body 末尾

# 4. 使用 gitcode_update_pull 更新 PR 描述
gitcode_update_pull(
  owner="<仓库owner>",
  repo="<仓库名>",
  number=<PR编号>,
  body="<原始PR描述 + 检视报告（已覆盖旧报告或追加新报告）>"
)
```

**步骤 5：清理 worktree（仅当创建了 worktree 时）**

```bash
# 切换回原分支目录
cd "${PROJECT_ROOT}"

# 删除临时分支
git branch -D pr-${PR_NUMBER}-head

# 删除 worktree
git worktree remove "$WORKTREE_PATH"

# 清理目录
rm -rf "$WORKTREE_PATH"
```

**提交检视意见（直接评论）：**

如果只需要在 PR 上评论检视意见（不生成完整报告），使用：

```
gitcode_create_pull_comment(
  owner="<仓库owner>",
  repo="<仓库名>",
  number=<PR编号>,
  body="<检视意见>"
)
```

**检视通过：** 如果代码没有问题，评论 `/lgtm` 打上 `lgtm` 标签。
**注意：** 只有仓库所属 SIG 组的 committer 评论 `/lgtm` 才有效。
**注意：** 评论时间必须晚于 PR 的最新 commit 时间，否则评论无效。

### 3. 修复 CodeCheck 问题

当用户请求自动修复 PR 的 CodeCheck 问题时（触发短语如"修复 codecheck"、"自动修复 PR codecheck"），执行以下流程：

#### 前置条件检查

1. **检查 GitCode MCP 工具可用性**
   - 确认 MCP 工具 `gitcode_list_pull_comments` 可用
   - 若不可用，提示用户检查 MCP 配置，终止流程

2. **确认 PR 编号**
   - 从用户输入中提取 PR 编号（如"修复 codecheck PR #123"中的 123）

3. **确认本地分支**
   - 确认当前已 checkout PR 源分支
   - 若未 checkout，提示用户先执行 checkout

4. **确认 CodeCheck 扫描已完成**
   - PR 评论中应存在包含 CodeCheck 链接的机器人评论
   - 若不存在，提示用户先触发 `/compile`，等待扫描完成

#### 完整流程（5 步）

**步骤 1：获取 PR 信息**

从用户输入中提取：
- PR 编号
- 仓库 owner（通常为 `cann`）
- 仓库名（repo-name）

确认本地已 checkout PR 源分支。

**步骤 2：获取机器人评论**

使用 GitCode MCP 获取 PR 评论列表：

```
gitcode_list_pull_comments(
  owner="<仓库owner>",
  repo="<仓库名>",
  number=<PR编号>
)
```

**🔴 重要：工具集配置说明**

获取评论的工具需要 `extended` 或 `all` 工具集：
- 如果 `GITCODE_TOOLSETS=core`，`gitcode_list_pull_comments` 不可用
- 推荐配置 `GITCODE_TOOLSETS=all` 或 `GITCODE_TOOLSETS=extended`
- 或单独添加：`GITCODE_TOOLSETS=core,gitcode_list_pull_comments`

**评论类型说明：**

PR 有两种评论类型：
| 工具 | 评论类型 | 说明 |
|------|---------|------|
| `gitcode_list_pull_comments` | 代码评审评论 | 行级评论，包含 `path`（文件路径）和 `position`（行号） |
| `gitcode_list_issue_comments` | Issue 评论 | PR 整体评论，无文件位置信息 |

**获取 CodeCheck 评论：** CodeCheck 扫描结果通过机器人评论发布，属于代码评审评论（`pull_comments`），使用 `gitcode_list_pull_comments` 获取。

筛选逻辑：
1. 找到包含 `openlibing.com/apps/entryCheckDashCode` 的评论
2. 取**最新的**一条（流水线完成后旧评论无效）
3. 机器人用户名通常是 `branch_keeper`

评论 URL 格式：
```
https://www.openlibing.com/apps/entryCheckDashCode/MR_<taskId>/<uuid>?projectId=<pid>&codeHostingPlatformFlag=gitcode
```

**步骤 3：解析 URL 并调用 CodeCheck API**

从评论 URL 提取关键参数：

| 参数 | 来源 | 示例 |
|------|------|------|
| `taskId` | URL 路径 `MR_<taskId>` | `MR_d1a3b8bd05d24c9d96598b5bd82037cc` |
| `uuid` | URL 路径 `<uuid>` | `27a4de730518d9c9128537d7c03a699a` |
| `projectId` | URL 查询参数 | `300033` |

正则解析示例：
```bash
# 从 URL 提取参数
URL="https://www.openlibing.com/apps/entryCheckDashCode/MR_d1a3b8bd05d24c9d96598b5bd82037cc/27a4de730518d9c9128537d7c03a699a?projectId=300033&codeHostingPlatformFlag=gitcode"

# 提取 taskId
TASK_ID=$(echo "$URL" | sed -n 's/.*\/MR_\([^\/]*\)\/.*/\1/p')

# 提取 uuid
UUID=$(echo "$URL" | sed -n 's/.*\/MR_[^\/]*\/\([^?]*\)?.*/\1/p')

# 提取 projectId
PROJECT_ID=$(echo "$URL" | sed -n 's/.*projectId=\([0-9]*\).*/\1/p')
```

调用 CodeCheck API（模拟浏览器 headers）：

```bash
curl -X POST "https://www.openlibing.com/gateway/openlibing-codecheck/ci-portal/v1/event/codecheck/task?uuid=${UUID}&taskId=MR_${TASK_ID}" \
  -H "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json" \
  -d '{
    "pageNum": 1,
    "pageSize": 50,
    "date": "",
    "defectLevel": "",
    "ruleType": "",
    "filePath": "",
    "fileName": "",
    "defectStatus": "0",
    "checkType": "",
    "trigger": "",
    "defectCheckerName": "",
    "isDelay": "",
    "flag": "1",
    "projectName": "CANN",
    "projectId": "${PROJECT_ID}",
    "repoUrl": "https://gitcode.com/cann/${REPO_NAME}.git",
    "repoName": "${REPO_NAME}",
    "branchName": "master"
  }'
```

**步骤 4：分析并修复问题**

**问题数据结构（API 返回）：**
- `defectLevel` — 问题严重程度（用于排序）
- `filePath` / `fileName` — 问题所在文件
- `ruleType` — 规则类型
- `defectCheckerName` — 检查器名称
- `line` / `column` — 问题位置
- `message` / `description` — 问题描述
- `fixSuggestion` — **修复建议（重要，优先利用）**

**处理流程：**

```
1. 按 defectLevel 排序问题（高风险优先）
2. 对每个问题：
   a. 读取问题所在文件内容
   b. 利用 API 返回的修复建议（fixSuggestion）
   c. 根据建议生成修复代码
   d. 应用修复（使用 Edit 工具修改文件）
3. 汇总所有修复内容
```

**步骤 5：用户确认并提交**

**展示修复内容：**

执行 `git diff` 展示所有修改，输出修复摘要：
- 修复问题数：X 个（高风险：Y，中风险：Z，低风险：W）
- 修改文件数：N 个
- 修改详情：列出每个问题的修复内容

**用户确认流程：**

遵循 SKILL.md 铁律：**禁止未经用户确认直接提交代码**

```
展示 diff → 用户检视 → 用户确认（说"提交"/"推送"/"确认"） → 执行提交
```

**⛔ 停止！等待用户确认后才可执行提交。**

仅当用户明确说"提交"、"推送"、"确认"、"直接提交"等确认语句后执行：

```bash
# 提交修复
git add <修改的文件列表>
git commit -m "fix: resolve codecheck issues

- 修复 X 个 CodeCheck 扫描问题
- 问题类型：内存泄漏、空指针检查、代码风格等
- 涉及文件：file1.cpp, file2.h, ..."
```

**提交后，推送前，自动拉取：**

执行 `git push origin` 前，自动从远程目标分支拉取最新代码（无需用户确认）：

```bash
# 拉取远程目标分支最新代码
git fetch upstream
git rebase upstream/<用户指定的分支，默认master>

# 推送到 fork
git push origin <当前分支>
```

**提交后：**

使用 GitCode MCP 在 PR 下评论通知修复完成：

```
gitcode_create_pull_comment(
  owner="<仓库owner>",
  repo="<仓库名>",
  number=<PR编号>,
  body="已修复 CodeCheck 扫描问题，请重新触发 /compile 验证"
)
```

### 4. 修复检视意见

当收到 Review 意见后：

```bash
# 1. 在本地分支上修改代码
git checkout <feature-branch>

# 2. 修改代码，解决 Review 中提出的问题

# ⛔ 停止！展示修改内容给用户检视
git diff  # 展示修改内容

# 3. 等待用户确认后才提交修改
# 仅当用户明确说"提交"、"推送"等确认语句后执行：
git add <changed-files>
git commit -m "fix review comments: <具体修改内容>"

# 推送前自动拉取最新代码（无需用户确认），然后推送：
git fetch upstream
git rebase upstream/<用户指定的分支，默认master>

git push origin <feature-branch>
```

推送后，PR 会自动更新。可以在 PR 下评论 `已修复，请重新检视` 或直接 @reviewer 通知。

**⛔ 铁律：** 修复检视意见时，同样需要用户确认才能提交代码。不能跳过用户检视环节。推送前会自动从远程目标分支拉取最新代码（无需用户确认）。

### 5. 触发 Bot 命令

CANN 社区的 Bot 通过 PR/Issue 下的评论命令驱动。**只需在 PR/Issue 下评论对应命令即可。**

#### 常用命令速查

**🔴 最常用命令：触发 CI 编译**

| 命令 | 作用 | 说明 |
|------|------|------|
| `/compile` | **触发 CodeArts 编译流水线** | **这是 CANN 社区触发 CI 编译的唯一方式！创建 PR 后必须评论 `/compile` 来触发编译验证。** |

**其他常用命令：**

| 命令 | 作用 | 适用范围 | 谁可以用 |
|------|------|---------|---------|
| `/check-cla` | 重新检查 CLA 状态 | PR | 所有开发者 |
| `/lgtm` | 代码评审通过 (添加 lgtm 标签) | PR | SIG committer |
| `/lgtm cancel` | 取消评审通过 | PR | SIG committer |
| `/approve` | 同意合并 (添加 approved 标签) | PR | SIG committer |
| `/approve cancel` | 取消同意合并 | PR | SIG committer |
| `/check-pr` | 检查标签并合并 PR | PR | 所有人 |
| `/merge` | branch_keeper 同意合并 | PR | branch_keeper |
| `/kind <name>` | 添加分类标签 (如 `/kind bug`) | PR/Issue | 管理员直接加，其他人可评论触发 |
| `/remove-kind <name>` | 移除分类标签 | PR/Issue | 所有人 |
| `/priority <name>` | 添加优先级标签 | PR/Issue | 管理员直接加，其他人可评论触发 |
| `/remove-priority <name>` | 移除优先级标签 | PR/Issue | 所有人 |
| `/sig <name>` | 添加 SIG 标签 | PR/Issue | 管理员直接加，其他人可评论触发 |
| `/remove-sig <name>` | 移除 SIG 标签 | PR/Issue | 所有人 |
| `/assign @user` | 指派 Issue 负责人 | Issue | 所有人 |
| `/unassign @user` | 取消指派 | Issue | 所有人 |
| `/label add <name>` | 添加指定标签 | PR/Issue | 所有人 |
| `/label remove <name>` | 移除指定标签 | PR/Issue | 所有人 |

**⚠️ 标签命令限制：**

以下命令需要仓库存在对应标签才能生效，否则 Bot 会返回错误：

| 命令 | 需要的标签 | 错误示例 |
|------|-----------|---------|
| `/kind bug` | `kind/bug` | "repository doesn't have the label(s) kind/bug" |
| `/kind feature` | `kind/feature` | 同上 |
| `/priority high` | `priority/high` | 同上 |

**建议**：创建 Issue/PR 后，仅使用 `/assign` 命令分配负责人。分类和优先级标签由仓库管理员根据流程添加，开发者不要主动触发 `/kind`、`/priority` 等命令。

**使用 GitCode MCP 评论命令：**

```
# 在 PR 下评论触发命令
gitcode_create_pull_comment(
  owner="cann",
  repo="<repo-name>",
  number=<PR编号>,
  body="/lgtm"              # 或 /approve, /compile 等
)

# 在 Issue 下评论触发命令（仅使用安全命令）
gitcode_create_issue_comment(
  owner="cann",
  repo="<repo-name>",
  number=<Issue编号>,
  body="/assign @<你的用户名>"   # 分配给自己
  # ❌ 不要使用 /kind bug，仓库可能没有对应标签
)
```

### 6. 创建 Issue

**🔴 重要：使用 CANN 社区 Issue 模板**

CANN 社区要求使用特定模板创建 Issue，请根据 Issue 类型选择对应模板：

**🔴 关键校验：Issue 与 PR 关系**

**核心原则：Issue 描述需求/问题，PR 实现需求/修复问题。**

创建 Issue 并关联 PR 前，必须理解 Issue 与 PR 的正确关系：

**关系定义：**

| 关系类型 | Issue 作用 | PR 作用 | 关联方式 |
|---------|-----------|---------|---------|
| **需求实现** | 描述需求背景、价值、设计方案 | 实现需求描述的功能 | `Closes #XXX` |
| **缺陷修复** | 描述缺陷现象、重现步骤、预期结果 | 修复缺陷 | `Fixes #XXX` |
| **检视发现的问题** | 描述检视发现的代码问题 | 修复检视发现的问题 | 仅当 PR 要修复时才关联 |

**⚠️ 常见错误：为 PR 创建不匹配的 Issue**

**错误场景 1：PR 是重构，Issue 却描述检视发现的 bug**

```
❌ 错误做法：
PR #4769：refactor(common): merge tiling_base into op_host (Phase 2)
   → 代码修改：移动文件、更新 include 路径
   
Issue #2156：[Bug-Report]: 空指针解引用风险
   → 内容：检视发现的空指针问题
   
问题：Issue 描述的是检视发现的历史遗留 bug，PR 的修改是文件移动，两者不匹配！
```

**正确做法：**

```
✅ 正确做法：
PR #4769：refactor(common): merge tiling_base into op_host (Phase 2)
   → 代码修改：移动文件、更新 include 路径
   
Issue #2156：[Requirement]: common 目录重构 - tiling_base 合入 op_host (Phase 2)
   → 内容：描述重构需求背景、价值、设计方案
   
关联：PR 描述中写 "Closes #2156"，表示 PR 实现了 Issue 描述的需求
```

**错误场景 2：检视发现的历史遗留问题**

```
❌ 错误做法：检视 PR 发现历史遗留的代码问题，创建 Issue 并关联到当前 PR

问题：该问题在 PR 修改前就存在，不是 PR 引入的，不应关联到当前 PR
```

**正确做法：**

```
✅ 正确做法：
1. 检视发现历史遗留问题 → 直接忽略"
```

**校验维度：**

| 维度 | 校验内容 | 不匹配示例 |
|------|---------|-----------|
| **类型匹配** | Issue 类型与 PR 类型一致 | Issue 是 Bug Report，PR 是 Refactor |
| **目的匹配** | Issue 描述的内容是 PR 要实现/修复的 | Issue 描述空指针问题，PR 代码修改是文件移动 |
| **范围匹配** | PR 修改的文件覆盖 Issue 涉及的文件 | Issue 涉及 A 文件，PR 只修改了 B 文件 |
| **因果匹配** | Issue 是 PR 修改的原因，而非结果 | Issue 是检视发现的问题（PR 的结果），不是 PR 修改的原因 |

**典型匹配场景：**

| 场景 | Issue 类型 | PR 类型 | Issue 内容 | PR 代码修改 | 关联方式 | 是否匹配 |
|------|-----------|---------|-----------|------------|---------|---------|
| 功能需求 | `[Requirement]` | Feature | 需要支持新算子 | 添加新算子实现 | `Closes #XXX` | ✅ 匹配 |
| 重构需求 | `[Requirement]` | Refactor | 需要整理目录结构 | 移动文件到新目录 | `Closes #XXX` | ✅ 匹配 |
| PR 引入 bug | `[Bug-Report]` | Bug Fix | 本次 PR 引入的空指针问题 | 添加判空检查 | `Fixes #XXX` | ✅ 匹配 |
| 发现历史问题 | `[Bug-Report]` | Refactor | 历史遗留的空指针问题 | 文件移动/重命名 | **不关联** | ❌ **不匹配** |
| 检视发现问题 | `[Bug-Report]` | Bug Fix | 检视发现的代码问题 | 修复检视发现的问题 | `Fixes #XXX` | ✅ 匹配 |

**创建 Issue 并关联 PR 的检查清单：**

1. ✅ 确认 Issue 类型与 PR 类型匹配（Requirement ↔ Feature/Refactor，Bug-Report ↔ Bug-Fix）
2. ✅ 确认 Issue 内容是 PR 修改的**原因**（需求/问题），而非**结果**（检视发现的问题）
3. ✅ 确认 PR 代码修改能解决 Issue 描述的需求/问题
4. ✅ 若 Issue 是检视发现的历史遗留问题，**不要关联到当前 PR**
5. ✅ 若要关联，在 PR 描述中使用 `Closes #XXX` 或 `Fixes #XXX`

**为已存在的 PR 创建关联 Issue 的正确流程：**

```
用户请求："为 PR #4769 创建一个 Issue 并关联"

正确流程：
1. 分析 PR #4769 的代码修改内容
2. 确定 PR 的修改目的（重构？新功能？bug修复？）
3. 创建 Issue，内容描述 PR 要实现的需求/解决的问题
4. 更新 PR 描述，添加 `Closes #XXX` 关联

示例：
PR #4769 修改内容：移动 tiling_base 目录文件到 op_host
   → PR 目的：重构，整理目录结构
   → Issue 内容：[Requirement] common 目录重构需求
   → 关联：Closes #2156
```

**检视 PR 发现问题的处理流程：**

```
检视 PR #4769 发现空指针解引用风险

判断：
1. 该问题是本次 PR 引入的吗？
   → 否，是历史遗留问题
   
处理：
1. 在 PR 下评论检视结果，说明是历史遗留问题
2. 可单独创建 Issue 记录该问题，注明"历史遗留，非本次 PR 引入"
3. **不要在当前 PR 中关联该 Issue**
4. 后续单独创建 PR 修复该问题
```

#### 需求建议模板

```
标题：[Requirement|需求建议]: {简短描述}

内容：
Background（背景信息）
{请描述新需求的功能是什么，解决了什么问题}

Benefit / Necessity（价值/作用）
{请描述该需求的价值，应用场景等}

Design（设计方案）
{请描述/解释设计的总体思路（可以使用伪代码）}
```

#### 缺陷反馈模板

```
标题：[Bug-Report|缺陷反馈]: {简短描述}

内容：
Describe the current behavior / 问题描述 (Mandatory / 必填)
{提供尽可能多的信息描述产生了什么问题}

Environment / 环境信息 (Mandatory / 必填)
{请提供昇腾硬件型号与软件环境信息}

Steps to reproduce the issue / 重现步骤 (Mandatory / 必填)
{提供尽可能多的信息描述如何重现该缺陷}

Describe the expected behavior / 预期结果 (Mandatory / 必填)
{描述期望的行为应该是什么样子的}

Related log / screenshot / 日志 / 截图 (Mandatory / 必填)
{提供尽可能多的日志/结果信息}

Special notes for this issue / 备注 (Optional / 选填)
{补充其他您认为需要提供的信息}
```

#### 文档反馈模板

```
标题：[Documentation|文档反馈]: {简短描述}

内容：
Document Link（文档链接）
{请给出有问题的文档链接}

Issues Section（问题文档片段）
{请给出问题文档片段或截图}

Existing Issues（存在的问题）
{请描述下存在的问题}
```

#### API 创建示例

**🔴 重要：创建 Issue 时的标签注意事项**

1. **不要传递 labels 参数** — GitCode API 对 labels 参数有严格校验，传递不存在或无权限的标签会导致 **403 权限错误**

2. **不要评论 `/kind` 等标签命令** — 仓库可能没有对应的标签，Bot 会返回错误：
   ```
   Because of the repository doesn't have the label(s) kind/bug, it cannot be added.
   ```
   - `/kind bug` 需要仓库存在 `kind/bug` 标签
   - `/priority high` 需要仓库存在 `priority/high` 标签
   - **必须**：创建 Issue 后使用 `/assign` 命令将 Issue 分配给自己

**正确做法（必须执行 /assign）：**

创建 Issue 后，**必须**立即使用 `/assign` 将 Issue 分配给自己：

```
# 步骤 1：创建 Issue（不传递 labels）
gitcode_create_issue(
  owner="cann",
  repo="<repo-name>",
  title="[Requirement|需求建议]: 支持 new operator XYZ",
  body="## Background（背景信息）
需要支持新的算子 XYZ，用于解决模型推理中的性能瓶颈问题。

## Benefit / Necessity（价值/作用）
该算子可提升推理性能 30%，适用于图像处理场景。

## Design（设计方案）
参考 PyTorch 实现，在 CANN 中添加对应的 TBE 算子实现..."
  # 不要传递 labels 参数！
)

# 步骤 2：🔴 必须执行 — 将 Issue 分配给自己
gitcode_create_issue_comment(
  owner="cann",
  repo="<repo-name>",
  number=<返回的Issue编号>,
  body="/assign @<你的用户名>"
)
```

**为已有 PR 创建关联 Issue 的完整流程：**

当需要为**已存在的 PR** 创建 Issue 并关联时，需要额外执行步骤 3 — 更新 PR 描述：

```
# 步骤 1：创建 Issue（不传递 labels）
gitcode_create_issue(
  owner="cann",
  repo="<repo-name>",
  title="[Requirement|需求建议]: {简短描述}",
  body="## Background（背景信息）
..."
  # 不要传递 labels 参数！
)

# 步骤 2：将 Issue 分配给自己
gitcode_create_issue_comment(
  owner="cann",
  repo="<repo-name>",
  number=<返回的Issue编号>,
  body="/assign @<你的用户名>"
)

# 步骤 3：🔴 更新 PR 描述，关联 Issue
# GitCode 通过解析 PR body 中的 Closes #XXX / Fixes #XXX 语法来建立关联
# 需要先获取 PR 当前的 body，修改"关联的Issue"部分，然后更新
gitcode_update_pull(
  owner="cann",
  repo="<repo-name>",
  number=<PR编号>,
  body="<PR原始描述，将'关联的Issue'部分改为'Closes #XXX 或 Fixes #XXX'>"
)
```

**关联机制说明：** GitCode/Bot 自动解析 PR 描述中的 `Closes #XXX` 或 `Fixes #XXX` 文本来建立 Issue-PR 关联，无需额外的关联 API。PR 合入后关联的 Issue 会自动关闭。

- 重构/功能类 PR → Issue 用 `[Requirement]` → PR 描述中使用 `Closes #XXX`
- Bug 修复类 PR → Issue 用 `[Bug-Report]` → PR 描述中使用 `Fixes #XXX`

### 7. PR 合入问题排查

当 PR 满足标签条件但未合入时，Bot 会评论提示信息。常见问题：

| Bot 提示 | 原因 | 解决方法 |
|----------|------|---------|
| "Do not meet the condition of Fast-forward Merge" | PR 不满足 fast-forward 条件 | 基于目标分支 rebase 代码 |
| "You do not have permissions to push into target branch" | 机器人无合入权限 | 联系管理员授权 |
| "Failed to squash" | 代码冲突 | 拉取最新目标分支解决冲突 |
| "update-ref error 128" | 并发合入冲突 | 等 1 分钟后重试 `/check-pr` |
| "work in process" | PR 标题以 [WIP] 开头 | 删除 [WIP] |
| "CodeReview discussion not resolved" | 有未解决的评审意见 | 解决所有评审意见 |
| "labels are not ready" | 标签不是机器人添加的（无效） | 移除手动标签，重新评论触发 Bot |

### 8. 关闭 PR

当需要关闭 PR 时（触发短语如"关闭 PR #xxx"、"close PR"、"关掉这个 PR"），使用 GitCode MCP 完成：

**步骤 1：获取 PR 当前状态**

```
gitcode_get_pull(
  owner="cann",
  repo="<仓库名>",
  number=<PR编号>
)
```

确认 PR 当前 `state` 为 `"open"`。若已关闭则无需操作。

**步骤 2：关闭 PR**

```
gitcode_update_pull(
  owner="cann",
  repo="<仓库名>",
  number=<PR编号>,
  state="closed"
)
```

**注意：** 使用 `state="closed"` 参数，不是 `state_event="close"`。

**步骤 3：验证关闭**

重新调用 `gitcode_get_pull` 确认 `state` 为 `"closed"`，响应中包含 `closed_at` 时间戳即表示关闭成功。

## 实用操作指南

### 一键创建 PR 流程

使用 GitCode MCP 工具快速从当前分支创建 PR 到 upstream：

**步骤：**
1. 确认本地修改已提交
2. **自动从远程目标分支拉取最新代码** — 默认从 master 分支使用 rebase 方式
3. 自动执行 `git fetch upstream && git rebase upstream/<分支>`，然后推送代码到个人 fork：`git push origin <branch-name>`
4. 调用 `gitcode_create_pull` 创建 PR
5. **询问用户是否触发编译** — 等待用户确认
6. 用户确认后，调用 `gitcode_create_pull_comment` 评论 `/compile` 触发编译

```
# MCP 工具调用示例 - 创建 PR
gitcode_create_pull(
  owner="cann",
  repo="<repo-name>",
  title="fix(operator): resolve memory leak",
  body="<使用PR模板填写>",
  head="<username>:<源分支>",
  base="master"
)

# ⚠️ 停止！告知用户 PR 创建成功，询问是否触发编译
# 等待用户确认（说"触发"、"编译"、"确认"）后才执行：

# 触发编译（用户确认后）
gitcode_create_pull_comment(
  owner="cann",
  repo="<repo-name>",
  number=<返回的PR编号>,
  body="/compile"
)
```

## 安全注意事项

1. **GitCode Token** 通过 `GITCODE_TOKEN` 环境变量配置，不要明文写在命令历史或脚本中
2. **不要在 PR 标题写 [WIP]** — 会导致无法合入
3. **评论时间必须在 PR 最新 commit 之后** — 检查系统时间是否准确
4. **不要手动添加 lgtm/approved 等关键标签** — 必须通过 Bot 命令添加，否则标签无效
5. **确认权限** — `/lgtm` 需要 SIG committer 权限，`/approve` 需要 SIG committer 权限，`/merge` 需要 branch_keeper 权限

## 触发短语

用户说出以下内容时激活本 skill（不限于此列表）：

**PR 相关：**
- "创建 PR" / "提 PR" / "提交 PR" / "发起 PR" / "创 PR" / "new PR"
- "关闭 PR" / "close PR" / "关掉这个 PR"
- "把代码推到 fork" / "push 到远程"
- "合入 PR" / "合并 PR" / "check-pr" / "/check-pr"

**检视相关：**
- "review" / "检视" / "评审" / "审查代码"
- "帮我看看 PR #xxx 的代码" / "帮我检视 PR #xxx 的代码"
- "自动检视 PR" / "检视 PR 代码" / "review PR" / "检视这个 PR"
- "自动代码检视"
- "lgtm" / "/lgtm"

**修复意见：**
- "修复检视意见" / "修改意见" / "fix review"
- "改完了" / "已修复"

**Issue 相关：**
- "创建 issue" / "提 issue" / "new issue"
- "关联 issue" / "link issue"

**Bot 命令：**
- "/compile" / "/approve" / "/check-pr" / "/merge"
- "/kind" / "/priority" / "/sig"
- "打标签" / "加标签"
- "/assign" / "/unassign"

**问题排查：**
- "PR 合入不了" / "PR 无法合入" / "合并失败"
- "标签没有打上" / "标签无效"
- "编译失败" / "流水线失败"

**CodeCheck 修复相关：**
- "修复 codecheck" / "自动修复 codecheck" / "codecheck 修复"
- "修复 PR 的 codecheck 问题"
- "自动修复扫描问题"
- "处理 codecheck 报告"