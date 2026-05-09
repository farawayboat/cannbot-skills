---
name: gitcode-auto
description: GitCode 平台 PR 全生命周期管理及检视意见处理。触发场景：用户提到"PR"、"pull request"、"合并请求"、"检视"、"review"、"评论"或 GitCode 仓库协作相关操作。包括：列出/创建 PR、查看合并状态、获取关联 issue、提交/获取/回复/编辑/删除评论、查看文件变更、获取修改历史、读取文件内容，以及分析检视意见（判断哪些需要修改、哪些可以拒绝并给出理由）。
---

# GitCode Auto Skill

本 skill 帮助 Claude 通过 GitCode OpenAPI 完成 Pull Request 的全生命周期管理，并基于项目惯例智能分析检视意见。

## 基础信息

- **Base URL**: `https://api.gitcode.com/api/v5`（备选：`https://gitcode.com/api/v5`）
- **认证方式**: 以下两种方式均可：
  - `access_token` query 参数（仅 `gitcode.com` 域名支持）
  - `PRIVATE-TOKEN` HTTP Header（两个域名均支持）
- **内容类型**: `application/json`（POST/PATCH 请求）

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

## 核心参数说明

| 参数 | 说明 |
|------|------|
| `owner` | 仓库所属用户名或组织名 |
| `repo` | 仓库名称 |
| `number` | PR 编号 |
| `PRIVATE-TOKEN` | 个人访问令牌，通过 HTTP Header 传递 |

---

## API 一览

### 1. 获取项目 PR 列表

```
GET /api/v5/repos/:owner/:repo/pulls
```

**查询参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| state | string | 否 | PR 状态：`open`（默认）、`closed`、`merged`、`all` |
| head | string | 否 | 源分支，格式 `user:branch` 或 `branch` |
| base | string | 否 | 目标分支 |
| sort | string | 否 | 排序字段：`created`、`updated`、`popularity`、`long-running` |
| direction | string | 否 | 排序方向：`asc`、`desc` |
| milestone_number | integer | 否 | 里程碑编号 |
| labels | string | 否 | 标签，逗号分隔 |
| page | integer | 否 | 页码，默认 1 |
| per_page | integer | 否 | 每页数量，默认 20，最大 100 |

**示例调用**:
```python
import requests

resp = requests.get(
    f"https://api.gitcode.com/api/v5/repos/{owner}/{repo}/pulls",
    headers=headers,
    params={"state": "open"},
)
prs = resp.json()
```

---

### 2. 创建 PR

```
POST /api/v5/repos/:owner/:repo/pulls
```

**请求体（JSON）**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| title | string | **是** | PR 标题 |
| head | string | **是** | 源分支（`branch` 或 `user:branch`） |
| base | string | **是** | 目标分支 |
| body | string | 否 | PR 描述 |
| milestone_number | integer | 否 | 里程碑编号 |
| labels | string | 否 | 标签，逗号分隔 |
| issue | string | 否 | 关联 issue，格式 `#数字` |
| assignees | string | 否 | 指定负责人，逗号分隔的用户名 |
| testers | string | 否 | 指定测试人员，逗号分隔 |
| draft | boolean | 否 | 是否为草稿 PR |
| prune_source_branch | boolean | 否 | 合并后是否删除源分支 |
| squash | boolean | 否 | 是否 squash 合并 |

**示例调用**:
```python
import requests

resp = requests.post(
    f"https://api.gitcode.com/api/v5/repos/{owner}/{repo}/pulls",
    headers=headers,
    json={
        "title": "feat: 新功能",
        "head": "feature-branch",
        "base": "main",
        "body": "## 变更说明\n...",
    },
)
pr = resp.json()
```

---

### 3. 判断 PR 是否已合并

```
GET /api/v5/repos/:owner/:repo/pulls/:number/merge
```

**说明**: 若 PR 已合并，返回 HTTP `204`；若未合并，返回 HTTP `404`。

**示例调用**:
```python
import requests

resp = requests.get(
    f"https://api.gitcode.com/api/v5/repos/{owner}/{repo}/pulls/{number}/merge",
    headers=headers,
)
is_merged = resp.status_code == 204
```

---

### 4. 获取 PR 关联的 Issue

```
GET /api/v5/repos/:owner/:repo/pulls/:number/issues
```

**查询参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| page | integer | 否 | 页码 |
| per_page | integer | 否 | 每页数量 |

**示例调用**:
```python
import requests

resp = requests.get(
    f"https://api.gitcode.com/api/v5/repos/{owner}/{repo}/pulls/{number}/issues",
    headers=headers,
)
issues = resp.json()
```

---

### 5. 提交 PR 评论

```
POST /api/v5/repos/:owner/:repo/pulls/:number/comments
```

**请求体（JSON）**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| body | string | **是** | 评论内容（Markdown 格式） |
| commit_id | string | 否 | 关联的 commit SHA |
| path | string | 否 | 文件路径（行内评论） |
| position | integer | 否 | diff 中的行号（行内评论） |

**示例调用**:
```python
import requests

resp = requests.post(
    f"https://api.gitcode.com/api/v5/repos/{owner}/{repo}/pulls/{number}/comments",
    headers=headers,
    json={
        "body": "这段逻辑需要优化，建议考虑边界情况。",
    },
)
comment = resp.json()
```

---

### 6. 获取 PR 所有评论

```
GET /api/v5/repos/:owner/:repo/pulls/:number/comments
```

**查询参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| page | integer | 否 | 页码 |
| per_page | integer | 否 | 每页数量 |

**关键返回字段**:

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | integer | 评论 ID（用于 [API 11] 编辑、[API 12] 删除） |
| `discussion_id` | string | Discussion ID（用于 [API 7] 回复） |
| `comment_type` | string | `diff_comment` 为行内检视意见，`pr_comment` 为普通 PR 评论 |
| `resolved` | boolean | **是否已解决**。`true` 表示已被作者标记解决，处理时应跳过 |
| `reply` | array | 该 discussion 下的回复列表；含机器人 "changed this line on [commit]" 表示已通过后续提交修复 |
| `body` | string | 评论正文 |
| `user` | object | 评论作者 `{id, login, name, ...}` |
| `diff_position` | object | 行内评论位置 `{start_new_line, end_new_line}` |

**示例调用**:
```python
import requests

resp = requests.get(
    f"https://api.gitcode.com/api/v5/repos/{owner}/{repo}/pulls/{number}/comments",
    headers=headers,
)
comments = resp.json()

# 仅保留未解决的检视意见
pending = [c for c in comments
           if c.get("comment_type") == "diff_comment"
           and not c.get("resolved")]
```

---

### 7. 回复 PR 评论（Discussion 回复）

```
POST /api/v5/repos/:owner/:repo/pulls/:number/discussions/:discussions_id/comments
```

**请求体（JSON）**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| body | string | **是** | 回复内容 |

**示例调用**:
```python
import requests

resp = requests.post(
    f"https://api.gitcode.com/api/v5/repos/{owner}/{repo}/pulls/{number}/discussions/{discussions_id}/comments",
    headers=headers,
    json={
        "body": "已修复，请重新 review。",
    },
)
reply = resp.json()
```

---

### 8. 获取 PR 修改历史

```
GET /api/v5/repos/:owner/:repo/pulls/:number/modify-history
```

**查询参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| page | integer | 否 | 页码 |
| per_page | integer | 否 | 每页数量 |

**示例调用**:
```python
import requests

resp = requests.get(
    f"https://api.gitcode.com/api/v5/repos/{owner}/{repo}/pulls/{number}/modify-history",
    headers=headers,
)
history = resp.json()
```

---

### 9. 获取 PR 文件变更信息

```
GET /api/v5/repos/:owner/:repo/pulls/:number/files.json
```

**查询参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| page | integer | 否 | 页码 |
| per_page | integer | 否 | 每页数量 |

**返回字段说明**:
- `filename`: 文件路径
- `status`: 变更类型（`added`、`removed`、`modified`、`renamed`）
- `additions`: 新增行数
- `deletions`: 删除行数
- `changes`: 总变更行数
- `patch`: diff 内容

**示例调用**:
```python
import requests

resp = requests.get(
    f"https://api.gitcode.com/api/v5/repos/{owner}/{repo}/pulls/{number}/files.json",
    headers=headers,
)
files = resp.json()
```

---

### 10. 获取文件内容（原始内容）

```
GET /:owner/:repo/raw/:head/:sha/:name
```

> 注意：此接口路径不含 `/api/v5` 前缀，直接使用 `https://gitcode.com`。

**路径参数**:

| 参数 | 说明 |
|------|------|
| owner | 仓库所有者 |
| repo | 仓库名称 |
| head | 分支名或 `HEAD` |
| sha | commit SHA 或分支名 |
| name | 文件路径 |

**示例调用**:
```python
import requests

resp = requests.get(
    f"https://gitcode.com/{owner}/{repo}/raw/{head}/{sha}/{file_path}",
    headers=headers,
)
content = resp.text  # 返回文件原始内容
```

---

### 11. 编辑评论

```
PATCH /api/v5/repos/:owner/:repo/pulls/comments/:id
```

**请求体（JSON）**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| body | string | **是** | 更新后的评论内容 |

**示例调用**:
```python
import requests

resp = requests.patch(
    f"https://api.gitcode.com/api/v5/repos/{owner}/{repo}/pulls/comments/{comment_id}",
    headers=headers,
    json={
        "body": "更新后的评论内容。",
    },
)
updated = resp.json()
```

---

### 12. 删除评论

```
DELETE /api/v5/repos/:owner/:repo/pulls/comments/:id
```

**说明**: 成功删除返回 HTTP `204`，无响应体。

**示例调用**:
```python
import requests

resp = requests.delete(
    f"https://api.gitcode.com/api/v5/repos/{owner}/{repo}/pulls/comments/{comment_id}",
    headers=headers,
)
success = resp.status_code == 204
```

---

## 标准工作流程

### 流程 A：Code Review 辅助

1. 调用 **[API 9]** 获取 PR 文件变更列表
2. 对每个变更文件，调用 **[API 10]** 获取文件原始内容
3. 分析代码，生成 review 意见
4. 调用 **[API 5]** 在对应位置提交评论

### 流程 B：PR 状态检查

1. 调用 **[API 1]** 获取仓库 PR 列表
2. 对目标 PR 调用 **[API 3]** 判断是否已合并
3. 调用 **[API 4]** 查看关联 issue
4. 调用 **[API 8]** 获取修改历史

### 流程 C：评论管理

1. 调用 **[API 6]** 获取现有评论列表
2. 根据需要调用 **[API 7]** 回复指定 discussion
3. 调用 **[API 11]** 编辑已有评论，或 **[API 12]** 删除评论

---

## 错误处理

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
遇到 `404`：确认 owner、repo、PR number 等参数是否正确。

---

## 注意事项

1. **Token 安全**: 优先通过环境变量 `GITCODE_TOKEN` 提供 token，避免硬编码或在对话中明文传递；不要在日志或回复中展示 token 值
2. **认证方式**: 推荐使用 `PRIVATE-TOKEN` HTTP Header（两个域名均支持）；也可使用 `access_token` query 参数（仅 `gitcode.com` 域名支持，`api.gitcode.com` 不支持）
3. **分页处理**: 列表接口默认每页 20 条，数据量大时应循环翻页
4. **文件内容接口**: 路径不含 `/api/v5`，注意区分
5. **行内评论**: 提交行内评论需同时提供 `commit_id`、`path`、`position`
6. **discussions_id vs comment_id**: 回复评论使用 discussion ID，编辑/删除使用 comment ID，两者不同

---

## API 文档参考

完整文档: https://docs.gitcode.com/docs/apis/

---

## PR 检视意见处理知识库

当用户提供 PR 检视意见并要求分析时，应遵循以下流程和判断准则。

### 处理流程

1. **获取检视意见**：调用 [API 6] 获取 PR 所有评论，过滤 `comment_type: "diff_comment"` 的检视意见
2. **判断评论状态（重要）**：对每条检视意见，先判断是否已解决，已解决的**跳过处理**：
   - `resolved: true` → 评论已被标记为已解决，直接跳过，**不要回复**，不要重复修改
   - `reply` 数组中已有评论作者或当前 PR 作者的回复，且内容显示"已修复/已修改/changed this line on [commit]"等 → 视为已处理，跳过
   - 仅处理 `resolved: false` 且无有效回复的评论
3. **获取代码上下文**：读取本地对应文件，同时查找同类算子（如 ReduceSum）的实现作为对比参照
4. **逐条分析**：将未解决的意见分为「需要修改」「建议修改」「不需要修改」三类
5. **执行修改**：修改代码后，对不修改的意见逐条调用 [API 7] 回复 discussion 说明理由
6. **回复格式**：以"感谢review。"开头，说明不修改的原因，引用具体的参考算子代码位置

### 判断评论是否已解决的示例

```python
def should_process(comment):
    """判断一条 diff_comment 是否需要处理"""
    # 1. 已标记为 resolved → 跳过
    if comment.get("resolved") is True:
        return False
    # 2. 已有 robot/作者自动回复"changed this line on [commit]" → 已通过后续 commit 修复
    replies = comment.get("reply", []) or []
    for r in replies:
        body = (r.get("body") or "").lower()
        if "changed this line on" in body or "已修复" in body or "已修改" in body:
            return False
    return True

# 使用：
to_process = [c for c in diff_comments if should_process(c)]
```

### 判断准则：需要修改

以下类型的意见通常需要修改：

| 类型 | 示例 |
|------|------|
| 明确的代码错误 | 文件注释名与实际文件名不一致 |
| 缺少必要的校验 | README 声明 axes 不可为空但代码未检查 |
| 死代码 | InferShape 总是返回 true 导致外层 OP_CHECK 永远不触发 |
| 注释与实现不一致 | 头部注释声明 3 个测试用例但只实现了 1 个 |
| 防御性编程缺失 | 输入归一化后可能为空但未检查 |

### 判断准则：不需要修改（可拒绝）

以下类型的意见通常可以拒绝，但**必须给出具体理由**：

#### 1. 框架惯用模式
- **kernel 端静默 return**：设备端（AICore）没有标准错误上报机制，workspace/userWS 为空时直接 return 是框架惯用做法
  - 参照：ReduceSum `reduce_sum_apt.cpp` 使用完全相同模式
- **TilingParse 空实现**：atvoss 框架的标准模式，`[[maybe_unused]]` 注解已说明意图
- **Contiguous 不先检查 IsContiguous()**：`Contiguous()` 内部已处理连续 tensor（零开销返回），且 OpDef 设置了 `.AutoContiguous()`
  - 参照：ReduceSum `aclnn_reduce_sum.cpp` 同样直接调用

#### 2. 架构分层设计
- **dtype 列表在 L2/L0 重复定义**：L2（aclnn）和 L0 是不同架构层，各自独立编译，分层解耦是项目架构设计
  - 参照：ReduceSum 在 `aclnn_reduce_sum.cpp` 和 `reduce_sum_op.cpp` 各自定义
- **轴归一化逻辑多处重复**：各层使用不同类型（`aclIntArray*` vs `gert::ListInt*`），抽取公共函数需跨层耦合
  - 参照：ReduceMeanV2、ReduceSumV2 也各自重复此逻辑

#### 3. 框架 API 限制
- **attr index 硬编码**：`gert::RuntimeAttrs` 不提供按属性名称查找的接口，硬编码索引是项目中唯一用法
  - 参照：`reduce_mean_v2_tiling.cpp`、`trilu_tiling.cpp`、`reduce_sum_v2_infershape.cpp` 均使用硬编码索引
- **opFile.value 硬编码字符串**：所有算子 OpDef 均硬编码 kernel 文件名，是框架标准写法

#### 4. 已有等效处理
- **代码已有注释**：如建议添加注释但代码中已存在等效注释
- **文档职责边界**：README 描述算子规格，不列举 API 错误码细节

#### 5. 语义差异
- **空 Tensor 行为**：不同算子语义不同。如 ReduceSum 空输入填 0（sum(empty)=0 有数学意义），但 ReduceLogSum 的 log(0)=-inf 不是有意义的默认值，不触碰输出是合理行为

### 回复模板

**需要修改的意见** — 直接修改代码，无需回复。

**不需要修改的意见** — 调用 [API 7] 回复 discussion：

```
感谢review。此处不修改，原因：{具体原因}。{可选：参照 XxxOperator（xxx.cpp:行号）使用相同模式}。
```

### 注意事项

- **永远先查参照算子**：判断一个模式是否为"项目惯例"，至少找到 1 个同类算子的对应实现作为依据
- **不要凭空拒绝**：即使判断为不修改，也要给出具体的代码引用或框架原因，而非"这是惯例"一句话
- **区分"建议修改"**：有些意见改了更好但非必须（如 `#define` 改 `constexpr`、`%d` 改类型名打印），可与用户商量决定

---

## 流程 D：PR 代码安全检视（用户确认机制）

### 适用场景

当用户要求检视 PR 时，触发此流程。例如：
- "请检视 https://gitcode.com/cann/ops-nn/pull/4408"
- "对 PR #123 进行代码检视"
- "审查这个 PR 的安全性"

### 核心流程

#### 阶段 1：准备工作

1. **解析 PR 信息**：
   - 从 URL 或用户输入提取 `owner`、`repo`、`number`
   - 检查环境变量 `GITCODE_TOKEN` 是否存在

2. **获取 PR 数据**：
   - 调用 **[API 9]** 获取文件变更列表（`/files.json`）
   - 解析 diff 数据，提取：
     - 文件路径（`path`）
     - 变更类型（`added`、`modified`、`deleted`）
     - 新增行号（`new_line.line_num`）
     - 删除行号（`old_line.line_num`）
     - 代码片段（`line_content`）

3. **调用 ascendc-code-review skill**：
   - 将关键代码片段传递给 code review skill
   - 使用假设检验方法论进行系统性检视
   - 生成检视报告（包含风险等级、规范引用、修复建议）

#### 阶段 2：生成检视意见列表

检视意见应包含以下字段：

```json
{
  "severity": "high|medium|low",  // 风险等级
  "emoji": "🔴|🟡|🟢",             // 视觉标识
  "issue_type": "问题类型",
  "location": {
    "file": "文件路径",
    "line": 行号,
    "commit_id": "commit SHA"
  },
  "violation": "违反的规范条款",
  "description": "问题详细说明",
  "suggestion": "修复建议",
  "code_snippet": "问题代码片段"
}
```

**风险等级分类**：

| 等级 | Emoji | 触发条件 | 处理优先级 |
|------|-------|---------|-----------|
| 🔴 高风险 | 🔴 | 违反安全编码红线规范（内存安全、数值溢出、未初始化等） | P0 - 必须修复 |
| 🟡 中风险 | 🟡 | 违反通用编码规范（命名、常量、格式等） | P1 - 建议修复 |
| 🟢 低风险 | 🟢 | 代码优化建议（性能、可读性等） | P2 - 可选修复 |

#### 阶段 3：用户逐个确认（关键流程）

**重要原则**：所有检视意见必须经过用户确认后才能提交到 PR，禁止自动提交。

**确认流程**：

```python
# 对每条检视意见执行以下循环
for review_item in review_items:
    # 1. 展示检视意见详情
    display_review_detail(review_item)
    
    # 2. 使用 question tool 让用户选择
    user_choice = ask_user_confirmation(review_item)
    
    # 3. 根据用户选择执行操作
    if user_choice == "提交此检视意见":
        submit_review_comment(review_item)
        log_success(review_item)
    elif user_choice == "跳过此检视意见":
        log_skip(review_item)
    elif user_choice == "修改检视内容":
        custom_body = ask_custom_content()
        submit_review_comment(review_item, custom_body=custom_body)
    elif user_choice == "查看更多细节":
        show_more_details(review_item)
        # 返回步骤2重新询问
```

**展示检视意见格式**：

```
检视意见 #N / 总数 M

🔴 高风险 - API 向后兼容性破坏
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
文件：conv3d_bp_intf_base.h
行号：49
违反规范：cpp-secure.md 规范 10.5

问题说明：
Init 函数新增 hasBias_ 参数改变函数签名，未提供旧版本接口...

建议修复：
1. 提供两个版本的 Init 函数
2. 或在文档中明确说明这是破坏性改动...

问题代码：
__aicore__ inline void Init(..., const bool hasBias_=false)
```

**用户确认选项**（使用 question tool）：

```json
{
  "questions": [{
    "question": "是否提交此检视意见到 PR？",
    "header": "检视意见确认",
    "options": [
      {"label": "提交此检视意见", "description": "将检视意见提交到 PR 的对应代码行"},
      {"label": "跳过此检视意见", "description": "不提交此检视意见，继续下一个"},
      {"label": "修改检视内容", "description": "自定义检视意见内容后再提交"},
      {"label": "查看更多细节", "description": "查看完整的假设检验过程和证据链"},
      {"label": "暂停检视流程", "description": "停止检视，保存当前进度"}
    ]
  }]
}
```

#### 阶段 4：提交检视意见

**提交到 PR 的 API 调用**：

```bash
curl -X POST -H "PRIVATE-TOKEN: $GITCODE_TOKEN" \
  "https://api.gitcode.com/api/v5/repos/{owner}/{repo}/pulls/{number}/comments" \
  -d '{
    "body": "检视意见内容（Markdown格式）",
    "commit_id": "commit SHA",
    "path": "文件路径",
    "position": 行号
  }'
```

**检视意见内容模板**：

```markdown
{emoji} **{issue_type}**

**违反规范**：{规范文档} 规范 {条款编号} - {规范名称}

**风险说明**：
{详细问题描述}

**建议修复**：
{修复方案}
```

#### 阶段 5：生成检视报告

完成所有检视意见确认后，生成汇总报告：

```markdown
## 检视完成报告

### 统计信息
- 总检视意见数：X 条
- 已提交：Y 条
- 已跳过：Z 条
- 用户自定义：W 条

### 已提交的检视意见列表
| # | 问题类型 | 文件位置 | 行号 | 评论ID | 状态 |
|---|---------|---------|------|--------|------|
| 1 | API 兼容性 | file.h | 49 | 123456 | ✅ 已提交 |

### PR 链接
https://gitcode.com/{owner}/{repo}/merge_requests/{number}

### 下一步建议
等待 PR 作者回复处理方案...
```

### 关键注意事项

- **禁止自动提交**：每条检视意见必须逐个经用户确认，不得批量提交
- **行号使用 diff 数据**：从 `/files.json` 提取 `new_line` / `old_line`，确保 `position` 正确
- **规范引用要具体**：标注违反的规范编号和来源文档，不得主观判断

