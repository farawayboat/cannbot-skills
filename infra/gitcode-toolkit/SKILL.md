---
name: gitcode-toolkit
description: GitCode 协作通用基础参考（内部参考，不直接触发）。提供 GitCode API、Token 配置、URL 解析、日志规范、变更展示，Git 克隆/分支/diff/log/remote 通用操作，以及 PR 创建工作流（API/模板/head 格式等）等共享文档与确定性脚本。供 gitcode-pr-handler、gitcode-issue-gen、gitcode-issue-handler 等 GitCode 协作类 skill 引用使用，本 skill 自身不响应用户触发。
disable-model-invocation: true
license: CANN-2.0
---

# GitCode Toolkit

GitCode 协作类 skill 的共享基础库。遵循**渐进式披露**原则：本文档为速查索引，详细内容按需在 `references/` 中展开，确定性操作由 `scripts/` 提供。

> **定位**：内部参考，不直接触发。其他 GitCode skill（`gitcode-pr-handler`、`gitcode-issue-gen`、`gitcode-issue-handler`）按需引用。

---

## 速查索引

### 必选流程（MUST）

| 步骤 | 内容 | 详细文档 | 脚本支持 |
|------|------|----------|----------|
| Step 0 | 环境预检（token / git / curl / /tmp / git-author） | [env-check.md](references/env-check.md) | `bash scripts/preflight.sh` |
| Token | 获取优先级：用户消息 → `GITCODE_TOKEN` → 询问 | [token-config.md](references/token-config.md) | — |
| URL | 解析 PR/Issue 链接：`/pull/{n}`, `/issues/{n}`, `/merge_requests/{n}` | [url-parsing.md](references/url-parsing.md) | `python scripts/parse_gitcode_url.py "<url>"` |
| API | PR/Issue/仓库 API + 错误码处理 | [gitcode-api.md](references/gitcode-api.md) | — |

### 建议流程（SHOULD）

| 步骤 | 内容 | 详细文档 | 脚本支持 |
|------|------|----------|----------|
| 克隆+检出 | PR 分支检出、base 分支确定、merge-base | [clone-and-checkout.md](references/clone-and-checkout.md) | — |
| Diff+变更 | 变更统计（merge-base / triple-dot 模式） | [diff-and-changes.md](references/diff-and-changes.md) | — |
| Log+文件 | commit 元信息提取、文件读取 | [log-and-show.md](references/log-and-show.md) | — |
| Remote+分支 | remote 管理、分支查询、推送 | [remote-and-branch.md](references/remote-and-branch.md) | — |
| PR 上下文 | 一键获取 clone + diff + log | — | `python scripts/fetch_pr_context.py --repo <owner/repo> --pr <N>` |

### 可选参考（MAY）

| 内容 | 详细文档 |
|------|----------|
| 变更列表展示格式 | [change-table-display.md](references/change-table-display.md) |
| 日志命名与记录规范 | [logging-conventions.md](references/logging-conventions.md) |
| Git 操作易错点对照 | [pitfalls.md](references/pitfalls.md) |

---

## PR 创建工作流

从 fork 仓库向上游创建 PR 的完整 7 步流程（Step 1~7），详见：

> **[references/pr-creation-workflow.md](references/pr-creation-workflow.md)**

---

## 脚本工具

| 脚本 | 功能 | 用法 |
|------|------|------|
| `scripts/parse_gitcode_url.py` | 确定性 URL 解析，输出 JSON | `python scripts/parse_gitcode_url.py "<url>"` |
| `scripts/preflight.sh` | 环境预检，输出结构化报告 | `bash scripts/preflight.sh [--skip-git-author]` |
| `scripts/fetch_pr_context.py` | 一键获取 PR 上下文（clone+diff+log） | `python scripts/fetch_pr_context.py --repo <owner/repo> --pr <N>` |
| `scripts/trigger_pr_pipeline.sh` | 触发 PR CI 流水线（提交 "compile" 评论） | `bash scripts/trigger_pr_pipeline.sh --repo <owner/repo> --pr <N>` |

---

## 适用平台

本工具集**仅适用于 GitCode 平台**（`gitcode.com`）。不支持 GitHub / GitLab 等平台。

---

## 参考文档索引

| 文档 | 说明 | 适用 skill | 级别 |
|------|------|-----------|:----:|
| [env-check.md](references/env-check.md) | Step 0 环境预检（token / git / 临时目录） | 所有 GitCode skill | **MUST** |
| [gitcode-api.md](references/gitcode-api.md) | PR/Issue/仓库 API + 错误处理 | pr-handler, issue-gen, issue-handler | **MUST** |
| [url-parsing.md](references/url-parsing.md) | URL 格式识别与解析 | pr-handler, issue-gen, issue-handler | **MUST** |
| [token-config.md](references/token-config.md) | Token 获取优先级 | 所有 GitCode skill | **MUST** |
| [pr-creation-workflow.md](references/pr-creation-workflow.md) | PR 创建 7 步完整流程 | issue-handler 等 | SHOULD |
| [clone-and-checkout.md](references/clone-and-checkout.md) | 克隆、浅克隆、PR 分支检出、merge-base | pr-handler, issue-gen, issue-handler | SHOULD |
| [diff-and-changes.md](references/diff-and-changes.md) | diff 变更统计（merge-base / triple-dot 模式） | pr-handler, issue-gen, issue-handler | SHOULD |
| [log-and-show.md](references/log-and-show.md) | git log 元信息提取、git show 文件读取 | pr-handler, issue-gen, issue-handler | SHOULD |
| [remote-and-branch.md](references/remote-and-branch.md) | remote 管理、分支查询、push | issue-handler | SHOULD |
| [logging-conventions.md](references/logging-conventions.md) | 日志命名与记录规范 | 所有 GitCode skill | MAY |
| [change-table-display.md](references/change-table-display.md) | 变更文件列表展示格式 | pr-handler, issue-gen | MAY |
| [pitfalls.md](references/pitfalls.md) | Git 操作易错点对照表 | 所有使用 git 的 skill | MAY |
