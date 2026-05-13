---
name: gitcode-auto
description: GitCode 平台 PR 全生命周期管理及检视意见处理。触发场景：用户提到"PR"、"pull request"、"合并请求"、"检视"、"review"、"评论"或 GitCode 仓库协作相关操作。包括：列出/创建 PR、查看合并状态、获取关联 issue、提交/获取/回复/编辑/删除评论、查看文件变更、获取修改历史、读取文件内容，以及分析检视意见（判断哪些需要修改、哪些可以拒绝并给出理由）。
---

# GitCode Auto Skill

本 skill 帮助 Claude 通过 GitCode OpenAPI 完成仓库协作类操作（PR、Issue、Commit 等）。
本文件只包含**所有资源通用**的基础信息与资源路由；具体端点和工作流按需加载 `references/` 下对应的资源文档。

## 基础信息

- **Base URL**: `https://api.gitcode.com/api/v5`（备选：`https://gitcode.com/api/v5`）
- **认证方式**: 以下两种方式均可：
  - `access_token` query 参数（仅 `gitcode.com` 域名支持）
  - `PRIVATE-TOKEN` HTTP Header（两个域名均支持）
- **内容类型**: `application/json`（POST/PATCH 请求）
- **官方文档**: https://docs.gitcode.com/docs/apis/

> **Token 获取优先级**（依次尝试，取第一个可用值）：
> 1. 环境变量 `GITCODE_TOKEN`
> 2. 系统提示中显式声明的 token（如 `GITCODE_TOKEN=xxx`）
> 3. 用户在对话中提供的 token
>
> **操作规则**：
> - 若环境变量或系统提示中已有 token，直接使用，**不要向用户索取**，也**不要在回复中展示 token 值**
> - 若三处均无，才向用户请求提供 `access_token`
> - owner 和 repo 从用户请求或上下文中获取（如 URL `gitcode.com/:owner/:repo`）

---

## Token 解析（所有示例通用）

所有示例调用均假设已通过以下方式解析出 `token` 和公共 `headers`，**无需在每个接口中重复写**：

```python
import os

# 优先从环境变量读取，其次使用用户提供的值
token = os.environ.get("GITCODE_TOKEN") or user_provided_token

# 所有请求必须通过 PRIVATE-TOKEN Header 认证
headers = {
    "PRIVATE-TOKEN": token,
    "Accept": "application/json",
}
```

---

## 通用参数

| 参数 | 说明 |
|------|------|
| `owner` | 仓库所属用户名或组织名 |
| `repo` | 仓库名称 |
| `PRIVATE-TOKEN` | 个人访问令牌，通过 HTTP Header 传递 |

资源专属参数（如 PR 的 `number` / `discussions_id`，Issue 的 `state`，Commit 的 `sha`）见各资源文档。

---

## 资源路由（按需加载）

按用户请求识别资源类型，再 Read 对应 `references/` 文件以获取**端点、工作流与该资源的注意事项**。这样可避免一次性把全部内容加载进上下文。

| 资源类型 | 触发关键词 | 参考文档 | 状态 |
|---------|-----------|---------|------|
| Pull Request | PR / pull request / 合并请求 / 检视 / review / PR 评论 / merge | [references/pulls.md](references/pulls.md) | 已完成 |
| Issue | issue / 工单 / bug 跟踪 / 标签管理 / 关闭 issue | [references/issues.md](references/issues.md) | 占位骨架（端点待补） |
| Commit | commit / 提交 / 历史 / diff 对比 / compare | [references/commits.md](references/commits.md) | 占位骨架（端点待补） |

**使用流程**：

1. 收到用户请求时，先用关键词匹配资源类型
2. 用 Read 工具加载对应 `references/` 文件
3. 按该文件中的 API 列表与工作流执行任务
4. 跨资源任务（例如"PR 关联到某个 Issue"）按主资源选定主文档，必要时再加载第二份

新增资源类型时，新建 `references/<resource>.md` 并在本表追加一行即可。

---

## 错误处理（所有资源通用）

| HTTP 状态码 | 含义 |
|-------------|------|
| 200 | 请求成功（返回数据） |
| 201 | 创建成功 |
| 204 | 操作成功（无响应体） |
| 400 | 请求参数错误 |
| 401 | 认证失败（token 无效或缺失） |
| 403 | 权限不足 |
| 404 | 资源不存在 |
| 409 | 冲突（如 PR 已存在） |
| 422 | 请求体格式错误 |
| 500 | 服务器内部错误 |

遇到 `401`：提示用户检查 access_token 是否正确且未过期。
遇到 `403`：提示用户检查是否有该仓库的操作权限。
遇到 `404`：确认 owner、repo、资源编号等参数是否正确。

---

## 通用注意事项

1. **Token 安全**: 优先通过环境变量 `GITCODE_TOKEN` 提供 token，避免硬编码或在对话中明文传递；不要在日志或回复中展示 token 值
2. **认证方式**: 推荐使用 `PRIVATE-TOKEN` HTTP Header（两个域名均支持）；也可使用 `access_token` query 参数（仅 `gitcode.com` 域名支持，`api.gitcode.com` 不支持）
3. **分页处理**: 列表接口默认每页 20 条（最大 100），数据量大时应循环翻页
4. **文件内容接口**: 路径不含 `/api/v5`，直接使用 `https://gitcode.com`，注意区分

资源专属注意事项（行内评论、discussion / comment ID 区分等）见各资源文档。
