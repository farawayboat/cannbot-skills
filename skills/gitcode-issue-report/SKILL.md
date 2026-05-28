---
name: gitcode-issue-report
description: GitCode Issue 报告基础技能，提供 Issue 草稿质量清单、信息收集字段、模板读取策略和 GitCode OpenAPI 参考。Use when 用户明确要求生成 Issue 草稿、整理 Issue 内容、提交 Issue，或上游 agent 明确调用时；不要因用户描述 bug、报错、需求或文档问题而主动触发。
license: CANN-2.0
---

# GitCode Issue 报告

## 核心原则

好的 Issue 应该做到：
- 问题明确
- 信息完整
- 可复现
- 未确认的信息明确标记为"待补充"

本技能是通用基础能力，不绑定具体业务域、框架、语言或仓库。

## 与 gitcode-issue-handler 的区别

| 维度 | gitcode-issue-report（本技能） | gitcode-issue-handler |
|------|-------------------------------|----------------------|
| **目标** | 创建**新 Issue 草稿**并提交 | 处理**已有 Issue**，自动选择 PR 或 Comment 路径 |
| **触发时机** | 用户说"提 Issue / 创建 Issue / 提单" | 用户说"处理 Issue / 跟进 Issue / 修复 Issue" |
| **输出** | Issue 草稿 → 用户确认 → 提交新 Issue | PR 代码变更 或 评论答复 |
| **是否改代码** | 否，只生成和提交 Issue | 是，PR 路径会修改代码并创建 PR |
| **典型场景** | 用户想向某个仓库报告 bug 或提需求 | 用户给定一个 Issue 链接，让 AI 判断是否需要改代码 |

> **一句话区分**：`gitcode-issue-report` 是**从无到有创建 Issue**，`gitcode-issue-handler` 是**从有到终处置 Issue**。

### 与 gitcode-issue-gen 的关系

| 维度 | `gitcode-issue-report`（本技能） | `gitcode-issue-gen` |
|------|-------------------------------|-------------------|
| **触发条件** | 用户直接描述问题、要求提单 | 用户提供 PR 链接，要求从代码变更生成 Issue |
| **信息来源** | 交互式询问用户 | 自动提取 PR diff |
| **职责** | 通用 Issue 草稿生成与提交 | PR → Issue 自动化关联 |

两者互补：当用户**直接描述问题**时使用本技能；当需要**从 PR 自动生成**关联 Issue 时使用 `gitcode-issue-gen`。

## 使用时机

**适用**：
- 用户明确要求生成 GitCode Issue 草稿
- 用户明确要求提交 Issue / 提单
- 其他 agent 已经确认需要进入 Issue 草稿或提交流程

**不适用**：
- 用户只是描述 bug、报错、需求或文档问题
- 用户当前目标是调试、修复、解释或定位问题
- 用户没有表达对外提交 Issue 的意图

---

## Issue 编写质量清单

### 必须项

- [ ] **标题**：简洁明确，包含对象、现象和关键条件
  - 好标题：`[Bug]: 导入 CSV 时空字段导致解析失败`
  - 差标题：`有问题`、`报错了`
- [ ] **问题描述**：说明实际发生了什么，包含关键日志或截图路径
- [ ] **环境信息**：包含操作系统、软件版本、运行环境；不可获取时标记"待补充"
- [ ] **复现步骤**：提供最小可复现步骤
- [ ] **预期结果**：说明正确行为应该是什么
- [ ] **实际结果**：说明当前观察到的行为

### 加分项

- [ ] 最小可复现代码或数据
- [ ] 影响范围、频率、是否阻塞
- [ ] 首次发现版本和最后正常版本
- [ ] 已尝试的排查方法
- [ ] 可能相关的已有 Issue、PR 或提交

---

## 信息收集字段

| 字段 | 说明 | 缺失时处理 |
|------|------|-----------|
| 问题类型 | Bug / Feature / Documentation / Question | 询问用户确认 |
| 标题 | 一句话概括问题 | 根据描述生成后让用户确认 |
| 问题描述 | 实际问题和上下文 | 询问用户补充 |
| 环境信息 | OS、版本、依赖、运行方式 | 标记"待补充" |
| 复现步骤 | 从干净环境到触发问题的步骤 | 标记"待补充" |
| 预期结果 | 正确行为 | 询问用户补充 |
| 实际结果 | 错误日志、截图、异常输出 | 引用用户提供内容 |
| 附加信息 | 相关链接、临时规避方法 | 可为空 |

---

## 模板读取策略

### 本地模板

优先读取目标仓库本地模板：

```bash
ls <project_root>/.gitcode/ISSUE_TEMPLATE/*.yml
```

解析字段：
- `name`
- `title`
- `labels`
- `body[].attributes.label`
- `body[].attributes.description`
- `body[].validations.required`

### 远程模板

当目标仓库不是当前本地仓库，或本地模板不存在时，通过 GitCode Contents API 获取：

```bash
curl -s "https://api.gitcode.com/api/v5/repos/{owner}/{repo}/contents/.gitcode/ISSUE_TEMPLATE?access_token=$GITCODE_TOKEN"
```

模板文件响应中的 `content` 字段通常为 base64 编码，需要解码后解析 YAML。

### 内置备选模板

当本地和远程模板都不可用时，允许使用内置备选模板，但必须在草稿中说明模板来源：

> 模板来自内置备选，可能与目标仓库最新模板不一致。

---

## GitCode OpenAPI 参考

### 查询 Issue

| 操作 | Method | URL |
|------|--------|-----|
| 获取仓库所有 Issue | GET | `https://api.gitcode.com/api/v5/repos/{owner}/{repo}/issues` |
| 获取单个 Issue | GET | `https://api.gitcode.com/api/v5/repos/{owner}/{repo}/issues/{number}` |

常用查询参数：

| 参数 | 说明 |
|------|------|
| `access_token` | GitCode API Token |
| `state` | `open` / `closed` / `all` |
| `labels` | 逗号分隔的标签 |
| `page` | 页码 |
| `per_page` | 每页数量 |

### 创建 Issue

GitCode 创建 Issue 使用：

```text
POST https://api.gitcode.com/api/v5/repos/{owner}/issues
```

参数：

| 参数 | 位置 | 必填 | 说明 |
|------|------|------|------|
| `access_token` | query | 是 | GitCode API Token |
| `repo` | formData | 是 | 仓库路径 |
| `title` | formData | 是 | Issue 标题 |
| `body` | formData | 否 | Issue 正文 |
| `labels` | formData | 否 | 逗号分隔的标签 |

示例：

```bash
curl --location --request POST "https://api.gitcode.com/api/v5/repos/{owner}/issues?access_token=$GITCODE_TOKEN" \
  --form "repo={repo}" \
  --form "title={title}" \
  --form "body={body}" \
  --form "labels={labels}"
```

### 认证方式

通过环境变量提供 token：

```bash
export GITCODE_TOKEN="your_token_here"
```

安全要求：
- 不输出 token 或 token 片段
- 不把 token 写入草稿、日志或临时文件
- 创建 Issue 前确认 token 具备对应仓库权限

---

## 工作流程

### Step 1：目标确认

#### 1.1 确定处理模式

先判断用户要求：
- "只生成草稿 / 先别提交"：只生成草稿，不调用创建 Issue API
- "帮我提交 / 提一个 Issue"：生成草稿并在提交前再次确认

#### 1.2 确定目标仓库

按优先级确定 owner/repo：

| 优先级 | 条件 | 行为 |
|--------|------|------|
| 1 | 调用方传入 `target_repo` | 规范化并使用该仓库 |
| 2 | 用户文本中包含 GitCode 仓库 URL 或 `{owner}/{repo}` | 提取并确认 |
| 3 | 当前目录存在 git remote | 从 `git remote get-url origin` 解析 |
| 4 | 仍无法确定 | 向用户询问目标仓库 |

接受并规范化以下格式：

| 输入格式 | 规范化结果 |
|---------|-----------|
| `owner/repo` | `owner/repo` |
| `https://gitcode.com/owner/repo` | `owner/repo` |
| `https://gitcode.com/owner/repo.git` | `owner/repo` |
| `git@gitcode.com:owner/repo.git` | `owner/repo` |

`target_repo` 规范化后必须恰好包含一个 `/`。

### Step 2：模板发现

按优先级发现模板：

1. **本地模板**：`git -C . rev-parse --show-toplevel` 后读取 `.gitcode/ISSUE_TEMPLATE/*.yml`
2. **远程模板**：通过 GitCode Contents API 获取（见上文「远程模板」节）
3. **内置备选**：本地和远程都不可用时使用，并告知用户来源

### Step 3：信息收集

基于模板必填字段收集信息。缺失信息优先向用户询问，一次不超过 3 个问题。

不要替用户推断未确认事实。可以根据用户提供的日志做"可能原因"说明，但必须标注为分析或推测。

### Step 4：草稿生成

根据模板生成：
- Issue 标题：模板 `title` 前缀 + 用户问题摘要
- Issue 正文：按模板章节填充
- labels：使用模板 labels 或用户指定 labels

展示完整草稿，等待用户确认。用户未确认前不得提交。

### Step 5：查重检查

提交前使用只读 API 查询已有 Issue：

```bash
curl -s "https://api.gitcode.com/api/v5/repos/{owner}/{repo}/issues?state=all&per_page=20&access_token=$GITCODE_TOKEN"
```

若发现可能重复项，展示标题和 URL，询问用户是否继续提交。

### Step 6：提交 Issue

前置检查：
- `GITCODE_TOKEN` 已设置（不输出 token 内容）
- `curl` 可用
- 目标仓库 owner/repo 已确认
- 用户已确认最终草稿

调用创建 Issue API（详见上文「创建 Issue」节），提交成功后返回 Issue 编号、状态和 `html_url`。

---

## 约束层

### 强制规则

| # | 规则 | 类型 |
|---|------|------|
| C1 | 仅在用户明确要求 Issue 草稿或提交时触发 | 触发控制 |
| C2 | 创建 Issue 等写操作必须经用户确认 | 流程控制 |
| C3 | 只读 API 可用于模板读取、仓库验证和查重，但应说明用途 | API 边界 |
| C4 | 模板优先级：本地模板 > 远程模板 > 内置备选模板 | 动态设计 |
| C5 | 缺失信息必须标记"待补充"，不得编造 | 数据真实性 |
| C6 | 不输出、不保存 token 或 token 片段 | 凭据安全 |
| C7 | 目标仓库必须规范化为 `{owner}/{repo}` | 输入验证 |

### 幻觉防控

- API 参数和路径必须以 GitCode 官方 OpenAPI 或用户提供文档为准
- 远程模板必须通过 GitCode Contents API 实际获取，失败时说明回退
- 对错误原因、复现条件、环境版本等未验证信息必须标注"不确定"或"待补充"
