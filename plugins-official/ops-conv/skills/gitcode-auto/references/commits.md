# Commits API

> 本文件由 SKILL.md 在用户任务涉及 commit（提交 / 历史 / diff 对比）时按需加载。
>
> **状态：占位骨架**。端点细节待从官方文档补全：https://docs.gitcode.com/docs/apis/
>
> 通用部分（Base URL、Token、`headers` 构造、错误码、分页）见 SKILL.md，下面的示例假定 `headers` 已构造完成。

---

## Commit 专属参数

<!-- TODO: 补全 commit 相关参数 -->

| 参数 | 说明 |
|------|------|
| `sha` | commit SHA |
| `ref` | <!-- TODO: 分支名 / tag / SHA 兼容字段 --> |
| `base` / `head` | <!-- TODO: diff 比较两端 --> |

---

## API 一览

### 1. 获取 commit 列表

<!-- TODO: 补全端点、查询参数（sha / path / author / since / until 等）、示例调用
形如：
```
GET /api/v5/repos/:owner/:repo/commits
```
-->

### 2. 获取单个 commit

<!-- TODO: 含 diff / files 子结构；区分获取 metadata 与获取 patch 是否同一端点 -->

### 3. 比较两个 commit / 分支

<!-- TODO: 形如 GET /api/v5/repos/:owner/:repo/compare/:base...:head
返回 diff、提交列表、文件变更
-->

### 4. commit 评论

<!-- TODO:
- 4.1 获取 commit 评论列表
- 4.2 创建 commit 评论（含行内）
- 4.3 编辑 / 删除 commit 评论

注意确认评论 endpoint 是 /repos/:owner/:repo/commits/:sha/comments 还是其它路径。
-->

### 5. （可选）获取 commit 状态 / check

<!-- TODO: 如 GitCode 提供 commit status / CI check API，则列在此处 -->

---

## 标准工作流程

<!-- TODO: 列举常见任务流，例如：
- 流程 C-A：定位回归 commit（列表 → 二分 → 拉取 diff）
- 流程 C-B：分支间差异审查（compare base...head → 逐文件读 diff → 标注重点）
- 流程 C-C：commit 上挂留言（list → comment）
-->

---

## 注意事项

<!-- TODO:
- 大 PR / 大 commit 时是否需要分页拉 diff？
- raw 文件接口（SKILL.md 中 PR 部分提到的 /raw/ 路径）是否同样适用于按 SHA 取文件？
- commit message 中 #数字 是否自动关联 issue / PR？
-->
