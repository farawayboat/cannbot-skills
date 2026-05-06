---
name: gitcode-foundation
description: GitCode 通用基础参考（内部参考，不直接触发）。提供 GitCode API、Git 操作、URL 解析、Token 配置、日志规范、变更列表展示等共享文档，供其他 GitCode 相关 skill 引用。
license: MIT
disable-model-invocation: true
---

# GitCode Foundation

GitCode 相关 skill 的共享基础文档集合。本 skill 不直接触发，仅供其他 skill 引用。

---

## 速查表

### 环境预检（Step 0，所有 GitCode skill 必经）

按顺序检查：token / git / curl / 代理 / /tmp / 输出目录。任一失败立即 AskUserQuestion 询问（一次只问一个）。

详见 [references/env-check.md](references/env-check.md)

### Token 配置

按优先级获取：1) 用户请求中直接提供 → 2) 环境变量 `GITCODE_TOKEN` → 3) 询问用户

详见 [references/token-config.md](references/token-config.md)

### URL 格式

| 类型 | 格式 |
|------|------|
| PR | `/pull/{n}`, `/pulls/{n}`, `/merge_requests/{n}` |
| Issue | `/issues/{n}` |

详见 [references/url-parsing.md](references/url-parsing.md)

### Git 操作（GitCode 专属约定）

```bash
# 克隆（depth=500 标准 / depth=200 轻量）
git clone --depth=500 https://gitcode.com/{owner}/{repo}.git /tmp/{prefix}_{owner}_{repo}_{timestamp}

# 检出 PR 分支（GitCode 用 merge-requests，不是 GitHub 的 pull）
git fetch origin +refs/merge-requests/{pr_number}/head:pr_{pr_number}
git checkout pr_{pr_number}

# Merge-base（失败时 git fetch --deepen=500 加深历史）
git fetch origin {base_ref}:base_branch
MERGE_BASE=$(git merge-base base_branch pr_{pr_number})

# Diff（merge-base 模式：code-review / pr-desc-issue-gen）
git diff --numstat $MERGE_BASE pr_{pr_number}
git diff --name-status $MERGE_BASE pr_{pr_number}

# Diff（triple-dot 模式：pr-to-design-doc / pr-create）
git diff --numstat "origin/${BASE_BRANCH}...HEAD"
git diff --name-status "origin/${BASE_BRANCH}...HEAD"
```

详见 [references/git-clone-and-checkout.md](references/git-clone-and-checkout.md) / [references/git-diff-and-changes.md](references/git-diff-and-changes.md) / [references/git-log-and-show.md](references/git-log-and-show.md) / [references/git-remote-and-branch.md](references/git-remote-and-branch.md) / [references/git-pitfalls.md](references/git-pitfalls.md)

---

## 参考文档索引

| 文档 | 说明 | 适用 skill |
|------|------|-----------|
| [references/env-check.md](references/env-check.md) | Step 0 环境预检（token / git / 代理 / 临时目录 / 输出目录） | 所有 GitCode skill |
| [references/gitcode-api.md](references/gitcode-api.md) | PR/Issue/仓库 API + 错误处理 + 命令速查 | code-review, pr-desc-issue-gen, pr-compile, issue-fix, pr-create |
| [references/url-parsing.md](references/url-parsing.md) | URL 格式识别与解析（PR/Issue） | code-review, pr-desc-issue-gen, pr-to-design-doc, pr-compile, issue-fix |
| [references/token-config.md](references/token-config.md) | Token 获取优先级 | 所有 GitCode skill |
| [references/logging-conventions.md](references/logging-conventions.md) | 日志命名与记录规范 | 所有 GitCode skill |
| [references/change-table-display.md](references/change-table-display.md) | 变更文件列表展示格式 | code-review, pr-desc-issue-gen, pr-to-design-doc |
| [references/git-clone-and-checkout.md](references/git-clone-and-checkout.md) | 克隆、PR 分支检出、base 分支确定、merge-base | code-review, pr-desc-issue-gen, pr-to-design-doc |
| [references/git-diff-and-changes.md](references/git-diff-and-changes.md) | diff 变更统计（merge-base 模式 + triple-dot 模式） | code-review, pr-desc-issue-gen, pr-to-design-doc, pr-create |
| [references/git-log-and-show.md](references/git-log-and-show.md) | git log 元信息提取、git show 文件读取 | code-review, pr-desc-issue-gen, pr-to-design-doc, pr-create |
| [references/git-remote-and-branch.md](references/git-remote-and-branch.md) | remote 管理、分支查询、push、ls-remote | pr-create |
| [references/git-pitfalls.md](references/git-pitfalls.md) | Git 操作易错点对照表 | 所有使用 git 的 skill |
