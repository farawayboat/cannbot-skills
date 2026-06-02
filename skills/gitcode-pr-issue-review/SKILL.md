---
name: gitcode-pr-issue-review
description: GitCode 平台 Issue→PR→代码检视的完整联动技能。核心场景：为某个分支在 gitcode.com 上创建 Issue、提交 PR（自动关联 Issue）、然后进行代码检视并将检视结果保存为本地 md 文件。也支持单独使用任一环节：(1) 创建 Issue（支持 Bug-Report、Requirement、Documentation、Question 四种模板）；(2) 创建 PR（自动分析 git diff 生成描述，遵循仓库 PR 模板格式，自动关联 Issue）；(3) 对 PR 进行通用代码检视，生成结构化 Markdown 检视报告保存到本地。触发关键词：创建PR、提交issue、检视代码、review、代码检视、bug反馈、需求建议、缺陷反馈、merge request、提PR、关联issue。当用户提到 GitCode 相关的 PR/Issue 操作，或要求检视代码变更时，务必使用此技能。
---

# GitCode Issue→PR→检视 联动技能

GitCode (gitcode.com) 平台的项目协作工具。最常见的使用场景是：为某个分支创建 Issue → 提交 PR 并自动关联 Issue → 对 PR 进行代码检视并将检视结果保存为 md 文件。三个环节可以联动执行，也可以单独使用。

## 工作流程总览

```
用户请求
    │
    ├─ "为这个分支提个PR" → 完整联动流程
    │   ┌─ 创建 Issue（选择模板、收集信息）
    │   ├─ 创建 PR（分析 diff、关联 Issue）
    │   └─ 代码检视（生成 md 报告保存到本地）
    │
    ├─ 单独提到"创建Issue" → Issue 创建流程
    ├─ 单独提到"创建PR" → PR 创建流程（可选关联已有 Issue）
    ├─ 单独提到"检视/review" → PR 检视流程
    │
    └─ 模糊请求 → 询问用户具体意图
```

## 完整联动流程（Issue → PR → 检视）

当用户说"为这个分支提个PR"或类似意图时，执行以下联动流程：

### Step 1: 创建 Issue

1. 询问用户要创建哪种类型的 Issue（Bug-Report / Requirement / Documentation / Question）
2. 根据模板引导用户填写必填字段
3. 用 `scripts/gitcode_api.sh create_issue` 创建 Issue
4. 记录返回的 Issue 编号

### Step 2: 创建 PR 并关联 Issue

1. 推送分支到远程
2. 分析 `git diff` 生成 PR 描述
3. **PR 描述的"关联的Issue"章节填入刚创建的 Issue 编号**（如 `关联Issue #2863`）
4. 用 `scripts/gitcode_api.sh create_pr` 创建 PR
5. 记录返回的 PR 编号

### Step 3: 代码检视并保存 md 报告

1. 用 `scripts/gitcode_api.sh get_pr_diff` 获取 PR diff
2. 对代码变更进行检视
3. 生成检视报告，保存为 `review_report_<pr编号>.md` 到当前仓库根目录

---

## 场景一：创建 Issue

### 步骤

1. **确定目标仓库**：默认为 `cann/ops-transformer`（upstream 仓库），用户可指定其他仓库
2. **选择 Issue 模板**：询问用户要创建哪种类型的 Issue
   - Bug-Report（缺陷反馈）
   - Requirement（需求建议）
   - Documentation（文档反馈）
   - Question（问题咨询）
3. **收集必要信息**：根据所选模板，逐一引导用户填写必填字段。各模板的字段要求详见 [issue_templates.md](references/issue_templates.md)
4. **调用 API 创建**：使用 `scripts/gitcode_api.sh create_issue` 创建 Issue
5. **返回结果**：向用户展示创建成功的 Issue 编号和链接

### 命令

```bash
bash scripts/gitcode_api.sh create_issue \
  --repo "cann/ops-transformer" \
  --title "[Bug-Report|缺陷反馈]: 具体标题" \
  --body "Issue 正文内容" \
  --labels "bug-report"
```

### 注意事项

- Issue 标题必须包含模板前缀，如 `[Bug-Report|缺陷反馈]:`、`[Requirement|需求建议]:` 等
- labels 参数对应模板：bug-report / requirement / documentation / question
- 如果用户描述的信息不够完整，主动追问必填字段，不要跳过

---

## 场景二：创建 PR（可关联 Issue）

### 步骤

1. **确认分支状态**：用 `git status` 和 `git log` 了解当前分支的变更情况
2. **推送分支**：如果分支还未推送到远程，先用 `git push -u origin <branch>` 推送
3. **分析变更内容**：用 `git diff upstream/master...HEAD`（或用户指定的 base）获取变更摘要
4. **确认关联 Issue**：询问用户是否有需要关联的 Issue 编号。如果刚创建了 Issue（联动流程），直接使用该编号
5. **生成 PR 描述**：按仓库 PR 模板格式生成描述。模板格式详见 [pr_template.md](references/pr_template.md)
6. **调用 API 创建 PR**：使用 `scripts/gitcode_api.sh create_pr`

### 命令

```bash
bash scripts/gitcode_api.sh create_pr \
  --repo "cann/ops-transformer" \
  --title "PR 标题" \
  --body "PR 描述正文" \
  --head "feature-branch" \
  --base "master"
```

### PR 描述生成规则

PR 描述必须遵循仓库的 `.gitcode/PULL_REQUEST_TEMPLATE.zh-CN.md` 格式，包含以下章节：

- **描述**：变更的原因和实现方法
- **关联的Issue**：填入关联的 Issue 编号（如 `关联Issue #2863`），无则填"无"
- **测试**：进行了哪些测试验证
- **文档更新**：是否包含文档更新
- **类型标签**：勾选对应的类型

根据 git diff 的实际内容自动填充这些章节，不要留空模板。

---

## 场景三：PR 代码检视

### 步骤

1. **获取 PR diff**：用户提供 PR 编号，或指定要检视的分支
   - 有 PR 编号时：`bash scripts/gitcode_api.sh get_pr_diff --repo <repo> --pr <number>`
   - 无 PR 编号时：用 `git diff` 获取当前分支变更
2. **分析代码变更**：逐文件阅读 diff，识别以下类别的检视点：
   - **代码质量**：逻辑错误、边界条件、异常处理、资源泄漏
   - **安全风险**：敏感信息暴露、输入校验缺失、权限问题
   - **风格规范**：命名规范、注释质量、代码结构
   - **性能隐患**：不必要的计算、N+1 问题、内存使用
   - **可维护性**：过度耦合、缺少文档、硬编码
3. **生成检视报告**：按模板格式输出 Markdown 报告，保存到本地工作目录
   - 报告模板详见 [review_report_template.md](references/review_report_template.md)

### 检视报告保存位置

报告保存为 `review_report_<pr_number或分支名>.md`，放在当前仓库根目录下。

### 检视原则

- 只针对 diff 中的变更代码做检视，不检视未修改的代码
- 每个问题给出具体的文件路径和行号定位
- 区分严重程度：🔴 Critical（必须修复）、🟡 Warning（建议修复）、🟢 Suggestion（可选改进）
- 避免泛泛而谈，每个检视项都要有具体的代码引用和改进建议
- 不要为了凑数量而提出无意义的问题
- **除了检视代码本身，也要检视 PR 元数据**：标签是否准确、描述是否完整、关联 Issue 是否正确、PR 标题是否规范
- 检视深度很重要 — 仔细分析每个变更的影响范围和潜在风险，不能只做表面扫描

---

## API 脚本使用

所有 GitCode API 交互通过 `scripts/gitcode_api.sh` 完成，该脚本封装了认证和请求细节。

支持的命令：

| 命令 | 说明 | 主要参数 |
|------|------|----------|
| `create_issue` | 创建 Issue | --repo, --title, --body, --labels |
| `create_pr` | 创建 PR | --repo, --title, --body, --head, --base |
| `get_pr_diff` | 获取 PR diff | --repo, --pr |
| `get_pr_info` | 获取 PR 详情 | --repo, --pr |
| `list_issues` | 列出 Issues | --repo, --state, --labels |
| `list_prs` | 列出 PRs | --repo, --state |

详细用法见脚本内的帮助信息：`bash scripts/gitcode_api.sh --help`

---

## 默认仓库

默认操作 `cann/ops-transformer` 仓库。用户可通过 `--repo` 参数指定其他仓库，格式为 `<owner>/<repo>`。

当前仓库的 remote 配置：
- `origin` → `https://gitcode.com/ChenYiran/ops-transformer.git`（个人 fork）
- `upstream` → `https://gitcode.com/cann/ops-transformer.git`（上游仓库）

创建 Issue 和 PR 时默认使用 upstream 仓库路径 `cann/ops-transformer`。

---

## 常见问题

- **API 认证失败**：检查 `~/.git-credentials` 中是否有 gitcode.com 的凭据，或设置 `GITCODE_TOKEN` 环境变量
- **PR 创建失败**：确保分支已推送到远程（`git push -u origin <branch>`）
- **diff 获取失败**：确认 PR 编号正确，或改用本地 `git diff` 方式
- **Issue 标题格式**：标题必须带模板前缀，否则可能被仓库自动化流程拒绝