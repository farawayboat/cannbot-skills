---
name: git-operations
description: 通用 Git 操作参考（内部参考，不直接触发）。提供克隆、分支检出、merge-base、diff、log、remote 管理等 Git 操作文档，供其他 skill 引用。
license: MIT
disable-model-invocation: true
---

# Git 操作参考

通用 Git 操作文档集合。本 skill 不直接触发，仅供其他 skill 引用。

---

## 命令速查表

### 克隆与检出

```bash
# 标准克隆（depth=500）
git clone --depth=500 https://gitcode.com/{owner}/{repo}.git /tmp/{prefix}_{owner}_{repo}_{timestamp}

# 轻量克隆（depth=200）
git clone --depth=200 "https://gitcode.com/${owner}/${repo}.git" "$WORK_DIR"

# 检出 PR 分支（GitCode）
git fetch origin +refs/merge-requests/{pr_number}/head:pr_{pr_number}
git checkout pr_{pr_number}
```

### Merge-base

```bash
git fetch origin {base_ref}:base_branch
MERGE_BASE=$(git merge-base base_branch pr_{pr_number})

# 失败时加深历史
git fetch --deepen=500
```

### Diff 变更统计

```bash
# merge-base 模式（code-review、pr-desc-issue-gen）
git diff --numstat $MERGE_BASE pr_{pr_number}
git diff --name-status $MERGE_BASE pr_{pr_number}
git diff --diff-filter=A/M/D --name-only $MERGE_BASE pr_{pr_number}

# triple-dot 模式（pr-to-design-doc、pr-create）
git diff --numstat "origin/${BASE_BRANCH}...HEAD"
git diff --name-status "origin/${BASE_BRANCH}...HEAD"
```

### Log 与 Show

```bash
# 最新 commit 标题/作者
git log -1 --pretty=format:"%s"
git log -1 --pretty=format:"%an"

# PR commit 历史
git log --oneline "origin/${BASE_BRANCH}..HEAD"

# 读取文件内容
git show HEAD:path/to/file
git show origin/${BASE_BRANCH}:path/to/file
```

### Remote 与分支

```bash
git remote -v
git remote get-url ${remote}
git ls-remote --heads origin ${branch}
git branch --show-current
git push -u origin ${branch}
```

---

## 参考文档索引

| 文档 | 说明 | 适用 skill |
|------|------|-----------|
| [references/clone-and-checkout.md](references/clone-and-checkout.md) | 克隆、浅克隆、PR 分支检出、base 分支确定、merge-base | code-review, pr-desc-issue-gen, pr-to-design-doc |
| [references/diff-and-changes.md](references/diff-and-changes.md) | diff 变更统计（merge-base 模式 + triple-dot 模式） | code-review, pr-desc-issue-gen, pr-to-design-doc, pr-create |
| [references/log-and-show.md](references/log-and-show.md) | git log 元信息提取、git show 文件读取 | code-review, pr-desc-issue-gen, pr-to-design-doc, pr-create |
| [references/remote-and-branch.md](references/remote-and-branch.md) | remote 管理、分支查询、push、ls-remote | pr-create |
| [references/pitfalls.md](references/pitfalls.md) | Git 操作易错点对照表 | 所有使用 git 的 skill |
