---
name: gitcode
description: >
  Interact with GitCode platform via REST API v5. Use when the user wants to
  create/manage pull requests, push code, get PR reviews, manage issues,
  branches, repos, labels, tags, or any GitCode operation. Triggers on keywords
  like "gitcode", "PR", "pull request", "评审", "合并", "推送", "issue",
  "分支", "仓库", "GitCode".
---

# GitCode CLI

## Prerequisites

- `GITCODE_TOKEN` environment variable must be set
- Get token from: https://gitcode.com/-/profile/personal_access_tokens
- Script location: `bash skills/gitcode/scripts/gitcode.sh <resource> <action> [options]`
- Auto-detects owner/repo from git remote when in a GitCode repo directory

## Command Quick Reference

| Resource | Actions | Key Options |
|----------|---------|-------------|
| pr | list, create, get, update, merge, comments, comment, files, reviewers, labels | --number, --title, --head, --base, --state, --body, --method, --assignees |
| repo | get, list, create, fork, contents, tree | --name, --private, --path, --ref |
| branch | list, get, create, delete | --name, --ref |
| issue | list, create, get, update, comments, comment | --number, --title, --body, --state |
| commit | list, get | --sha |
| tag | list, create, delete | --name, --message, --target |
| label | list, create, delete | --name, --color |
| user | me, get | --username |
| org | list, repos | --org |
| search | repos, issues | --keyword |

Common options: `--owner`, `--repo` (auto-detected), `--page`, `--per-page`, `--raw`

## Common Workflows

### Workflow 1: Push code and create PR

```bash
# Push branch
git push origin feat-branch

# Create PR
bash skills/gitcode/scripts/gitcode.sh pr create \
  --title "feat: add new feature" \
  --head feat-branch \
  --base master \
  --body "Description here"
```

### Workflow 2: Get PR review comments and reply

```bash
# List PR comments
bash skills/gitcode/scripts/gitcode.sh pr comments --number 42

# Reply to feedback
bash skills/gitcode/scripts/gitcode.sh pr comment --number 42 --body "Fixed in latest commit"
```

### Workflow 3: Fork repo and create cross-repo PR

```bash
# Fork a repo
bash skills/gitcode/scripts/gitcode.sh repo fork --owner upstream-org --repo project

# After pushing changes to your fork...
bash skills/gitcode/scripts/gitcode.sh pr create \
  --owner upstream-org \
  --repo project \
  --title "feat: contribution" \
  --head your-username:feat-branch \
  --base master
```

## Reference

For detailed API endpoint documentation, see `references/api_reference.md`.
