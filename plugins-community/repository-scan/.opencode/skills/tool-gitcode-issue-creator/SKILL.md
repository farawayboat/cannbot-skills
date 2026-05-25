---
name: tool-gitcode-issue-creator
description: GitCode Issue 批量创建工具。根据扫描报告或问题列表批量生成符合 GitCode Issue 模板格式的文档，或直接往 GitCode 仓库创建 Issue。支持模板查询（自动检测仓库模板）、预设模板 fallback、同类问题合并。当用户提供问题列表、扫描报告、要求"批量创建 Issue / 合并创建 Issue / 根据扫描报告创建 Issue"时触发此 skill。
license: MIT
---

# GitCode Issue 批量创建工具

根据扫描报告或问题列表批量生成 GitCode Issue，支持模板查询、智能合并、自动填充。

---

## 核心原则

| 原则 | 说明 |
|------|------|
| **所有问题都创建 Issue** | 不考虑问题级别（严重/中等/轻微），所有发现问题都生成 Issue 文件 |
| **报告后询问提交** | 每次生成报告后，必须询问用户是否提交到 GitCode |
| **同类问题合并选项** | 同类问题涉及多个算子时，询问用户是否合并成一个 Issue（按问题类型+仓库合并） |
| **模板优先查询仓库** | 创建 Issue 前先查询仓库模板，无模板时使用预设模板 |

---

## API 与环境配置

本 skill 引用 gitcode-toolkit 的通用文档：

- [gitcode-toolkit/references/gitcode-api.md](../gitcode-toolkit/references/gitcode-api.md) — GitCode Issue API 详细文档（创建、获取、错误处理）
- [gitcode-toolkit/references/env-check.md](../gitcode-toolkit/references/env-check.md) — 环境预检（token / git / curl / /tmp）
- [gitcode-toolkit/references/token-config.md](../gitcode-toolkit/references/token-config.md) — Token 配置优先级

---

## 工作流程

```
Step 0    环境预检（token / git / curl / /tmp）
Step 1    解析输入（扫描报告 / 问题列表）
Step 2    模板查询（检测仓库模板 → 无模板使用预设模板）
Step 3    模板匹配（问题类型 → 模板选择）
Step 4    询问合并（同类问题是否合并）
Step 5    生成 Issue 文件
Step 6    询问提交
Step 7    执行提交（API 创建或手动提交链接）
```

---

## Step 0：环境预检（必经）

> 详见 [gitcode-toolkit/references/env-check.md](../gitcode-toolkit/references/env-check.md)

执行时机：拿到输入数据后、解析任何业务字段前，立即执行。

必检项（任一失败立即通过 AskUserQuestion 询问，一次只问一个）：

1. **GitCode Token**：用户消息 → 环境变量 `GITCODE_TOKEN` → 都没有则询问
2. **git / curl / python3**：缺失则询问是否继续
3. **/tmp 可写**

预检通过后输出一段简短报告（格式参考 env-check.md），无需用户确认，直接进入 Step 1。

---

## Step 1：解析输入

### 输入类型

| 输入类型 | 解析方式 | 说明 |
|---------|---------|------|
| **扫描报告** | 从报告提取问题列表、问题分类、算子路径 | repository-scan 扫描结果 |
| **问题列表** | 直接使用用户提供的问题列表 | 用户手动提供 |
| **问题描述** | 单个问题描述 | 用户手动创建单个 Issue |

### 扫描报告解析字段

| 字段 | 说明 | 用途 |
|------|------|------|
| `repo` | 仓库名称 | Issue 目标仓库 |
| `issue_type` | 问题类型（README缺失、UT缺失等） | 模板选择 |
| `op_name` | 算子名称 | Issue 标题、合并判断 |
| `op_class` | 算子分类 | Issue 内容生成 |
| `problem_count` | 问题数量 | 合并策略判断 |
| `description` | 问题描述 | Issue body 内容 |

---

## Step 2：模板查询

> 详见 [references/template-matching.md](references/template-matching.md)

### 模板查询流程

```
查询仓库模板
    │
    ├── 检查 .gitcode/ISSUE_TEMPLATE/  (GitCode 官方目录)
    ├── 检查 .github/ISSUE_TEMPLATE/  (兼容 GitHub 格式)
    │
    ▼ 有模板
解析模板内容（Base64 decode）
    │
    ├── YAML 表单模板：解析 name、description、labels、body
    ├── Markdown 模板：解析 front-matter（---包围的 YAML）
    │
    ▼ 无模板
使用预设模板（references/issue-templates.md）
```

### API 查询模板

```bash
# 获取模板目录列表
curl "https://api.gitcode.com/api/v5/repos/${owner}/${repo}/contents/.gitcode/ISSUE_TEMPLATE?access_token=${GITCODE_TOKEN}"

# 获取单个模板内容（返回 Base64 编码）
curl "https://api.gitcode.com/api/v5/repos/${owner}/${repo}/contents/.gitcode/ISSUE_TEMPLATE/bug_report.yml?access_token=${GITCODE_TOKEN}"

# 解码内容
echo "${content}" | base64 -d
```

### 模板优先级

| 优先级 | 路径 | 说明 |
|:-----:|------|------|
| 1 | `.gitcode/ISSUE_TEMPLATE/*.zh-CN.yml` | GitCode 中文模板（优先） |
| 2 | `.gitcode/ISSUE_TEMPLATE/*.yml` | GitCode 默认模板 |
| 3 | `.github/ISSUE_TEMPLATE/*.md` | GitHub 格式兼容 |
| 4 | **预设模板** | 仓库无模板时使用 references/issue-templates.md |

---

## Step 3：模板匹配

> 详见 [references/template-matching.md](references/template-matching.md)

### 问题类型 → 模板选择

| 问题类型 | 推荐模板 | 标签 |
|---------|---------|------|
| **README缺失** | Documentation | documentation |
| **aclnn文档缺失** | Documentation | documentation |
| **CMake配置错误** | Bug-Report | bug-report |
| **UT缺失** | Bug-Report | bug-report |
| **UT测试失败** | Bug-Report | bug-report |
| **Examples缺失** | Requirement | requirement |
| **Examples失败** | Bug-Report | bug-report |
| **断链问题** | Documentation | documentation |
| **功能需求** | Requirement | requirement |
| **咨询问题** | Question | question |

### 模板不存在时的降级

按 `requirement` → `feature-request` → `bug-report` → `documentation` 顺序降级。

---

## Step 4：询问合并

### 智能合并判断

> 详见 [references/batch-creation-guide.md](references/batch-creation-guide.md)

```python
MERGE_THRESHOLD = {
    "auto_merge": 10,       # 超过 10 个算子 → 自动合并（仅提示用户）
    "ask_merge": 3,         # 3-10 个算子 → 询问用户
    "no_merge": 1,          # 1-2 个算子 → 不合并（直接创建）
}

def decide_merge_strategy(problem_count):
    if problem_count >= MERGE_THRESHOLD["auto_merge"]:
        return "auto_merge"     # 自动合并，仅提示
    elif problem_count >= MERGE_THRESHOLD["ask_merge"]:
        return "ask_user"       # 询问用户
    else:
        return "no_merge"       # 不合并
```

### 合并询问格式

```
发现以下同类问题涉及多个算子：

| 问题类型 | 仓库 | 涉及算子数 | 示例算子 |
|---------|------|:---:|---------|
| README缺失 | ops-cv | 15 | aipp, col2im, grid_sample... |
| aclnn文档缺失 | ops-cv | 8 | grid_sample, resize_bilinear... |

合并选项：
【合并】将同类问题合并成一个 Issue（按问题类型+仓库）
【不合并】每个算子单独一个 Issue

请选择处理方式：
1. 合并同类问题（推荐）
2. 不合并，每个算子单独一个 Issue
3. 部分合并（指定哪些问题类型合并）
```

---

## Step 5：生成 Issue 文件

> 详见 [references/batch-creation-guide.md](references/batch-creation-guide.md)

### Issue 文件命名规范

| 模式 | 命名格式 | 说明 |
|------|---------|------|
| **合并模式** | `reports/{date}/{repo}/issues/{issue_type}_merged_issue_{time}.md` | 同类问题合并 |
| **单算子模式** | `reports/{date}/{repo}/issues/{op_name}_{issue_type}_issue_{time}.md` | 单个算子 Issue |

### 标题格式规范

| 模板类型 | 单算子标题 | 合并标题 |
|---------|-----------|---------|
| Bug-Report | `[Bug-Report|缺陷反馈]: [AI 识别] {repo} {op_name} {问题简述}` | `[Bug-Report|缺陷反馈]: [AI 识别] {repo} {问题简述}（{n}个算子）` |
| Documentation | `[Documentation|文档反馈]: [AI 识别] {repo} {op_name} {简述}` | `[Documentation|文档反馈]: [AI 识别] {repo} {简述}（{n}个算子）` |
| Requirement | `[Requirement|需求建议]: [AI 识别] {repo} {op_name} {简述}` | `[Requirement|需求建议]: [AI 识别] {repo} {简述}（{n}个算子）` |

### 合并 Issue 内容格式

```markdown
# [模板类型]: [AI 识别] {repo} {问题类型}（{n}个算子）

**标签**: `{标签}`
**生成时间**: {timestamp}
**涉及算子数**: {n}

---

## Missing Operators List（问题算子列表）

| 序号 | 算子名称 | 算子路径 | 状态 |
|:---:|---------|---------|:---:|
| 1 | {op_name_1} | {repo}/{op_class}/{op_name_1}/ | ❌ {问题描述} |
| 2 | {op_name_2} | {repo}/{op_class}/{op_name_2}/ | ❌ {问题描述} |

## Existing Issues（存在的问题）

{问题描述详情}

## Suggested Fix（修复建议）

{修复建议}

---

**提交地址**: https://gitcode.com/cann/{repo}/issues/new
```

---

## Step 6：询问提交

**生成 Issue 文件后，必须询问用户是否提交**：

```
已生成 {n} 个 Issue 文件：

| 序号 | Issue 文件 | Issue 标题 | 涉及算子数 | 目标仓库 |
|:---:|-----------|-----------|:---:|---------|
| 1 | reports/{date}/{repo}/issues/readme_missing_merged_issue_{time}.md | [Documentation]: [AI 识别] {repo} README缺失（15个算子） | 15 | cann/{repo} |

是否提交 Issue 到对应仓库？
1. 是，全部提交 - 通过 API 直接提交所有 Issue
2. 是，选择提交 - 选择部分 Issue 提交
3. 否，暂不提交 - 仅保留 Issue 文件，后续手动处理
4. 否，手动提交 - 提供提交链接，用户自行复制内容提交
```

---

## Step 7：执行提交

> 详见 [gitcode-toolkit/references/gitcode-api.md](../gitcode-toolkit/references/gitcode-api.md)

### API 创建 Issue

```bash
# 获取项目 ID
curl -s "https://api.gitcode.com/api/v5/projects/${encoded_path}?access_token=${token}"

# 创建 Issue
curl -s --request POST \
  "https://api.gitcode.com/api/v5/projects/${project_id}/issues?access_token=${token}" \
  --data "title=${title}" \
  --data "description=${description}" \
  --data "labels=${labels}"
```

### 权限说明

| 权限等级 | access_level | 能否创建 Issue |
|---------|:------------:|:-------------:|
| Guest | 10 | Web 可，API 不行 |
| Reporter | 20 | ✅ 可 |
| Developer | 30 | ✅ 可 |

### 失败处理

| 状态码 | 说明 | 处理方式 |
|--------|------|----------|
| 403 | 无权限 | 降级为手动提交（提供提交链接） |
| 401 | Token 无效 | 提示用户提供新 token |
| 404 | 项目不存在 | 确认仓库路径是否正确 |
| 422 | 参数验证失败 | 检查参数格式 |

---

## 脚本工具

| 脚本 | 功能 | 用法 |
|------|------|------|
| `scripts/generate_issue_md.py` | 生成 Issue MD 文件 | `python generate_issue_md.py --repo ops-math --template bug-report --summary "..."` |
| `scripts/create_issue.py` | API 创建 Issue | `python create_issue.py <项目路径> <标题> <描述> [标签]` |
| `scripts/query_templates.py` | 查询仓库模板 | `python query_templates.py --repo ops-math` |

---

## 参考文档

- [references/issue-templates.md](references/issue-templates.md) — 预设模板（Bug-Report、Documentation、Requirement、Question、Blank）
- [references/batch-creation-guide.md](references/batch-creation-guide.md) — 批量创建指南（合并策略、文件命名、自动填充）
- [references/template-matching.md](references/template-matching.md) — 模板匹配规则（问题类型 → 模板选择）
- [gitcode-toolkit/references/gitcode-api.md](../gitcode-toolkit/references/gitcode-api.md) — GitCode Issue API
- [gitcode-toolkit/references/env-check.md](../gitcode-toolkit/references/env-check.md) — 环境预检
- [gitcode-toolkit/references/token-config.md](../gitcode-toolkit/references/token-config.md) — Token 配置