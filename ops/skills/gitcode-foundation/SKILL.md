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

### Git 操作核心命令

详见 [git-operations skill](../git-operations/SKILL.md)

---

## 参考文档索引

| 文档 | 说明 | 适用 skill |
|------|------|-----------|
| [references/env-check.md](references/env-check.md) | Step 0 环境预检（token / git / 代理 / 临时目录 / 输出目录） | 所有 GitCode skill |
| [references/gitcode-api.md](references/gitcode-api.md) | PR/Issue/仓库 API + 错误处理 + 命令速查 | code-review, pr-desc-issue-gen, pr-compile, issue-fix, pr-create |
| [git-operations skill](../git-operations/SKILL.md) | 克隆、分支检出、merge-base、diff、log、remote 操作（独立 skill） | code-review, pr-desc-issue-gen, pr-to-design-doc, pr-create |
| [references/url-parsing.md](references/url-parsing.md) | URL 格式识别与解析（PR/Issue） | code-review, pr-desc-issue-gen, pr-to-design-doc, pr-compile, issue-fix |
| [references/token-config.md](references/token-config.md) | Token 获取优先级 | 所有 GitCode skill |
| [references/logging-conventions.md](references/logging-conventions.md) | 日志命名与记录规范 | 所有 GitCode skill |
| [references/change-table-display.md](references/change-table-display.md) | 变更文件列表展示格式 | code-review, pr-desc-issue-gen, pr-to-design-doc |
