---
name: gitcode-issue-creator
description: GitCode Issue 文档生成与创建技能。用于根据问题分析结果生成符合 GitCode Issue 模板格式的文档，或直接往 GitCode 仓库创建 Issue。触发条件包括：1) 用户请求"提 issue"、"创建 issue"、"往 XX 仓库提 issue"；2) 用户要求"生成 issue 文档"、"输出 issue 格式报告"、"创建 issue md 文件"；3) 用户提供仓库 URL 要求创建 issue；4) 用户要求根据扫描/分析结果生成 issue 文档；5) 扫描 Skill 执行完成后自动触发（针对严重问题）。支持 Bug-Report、Documentation、Requirement、Question 和空白模板。
---

# GitCode Issue 创建器

## 命名规范

### Issue 文件命名

**统一格式**: `reports/{command_name}/issues/{repo}_{issue_type}_issue_{timestamp}.md`

| 部分 | 说明 | 示例 |
|-----|------|------|
| `{command_name}` | Command 名称 | op-doc-completeness, cmake-scan, ut-analysis-guide 等 |
| `{repo}` | 目标仓库名 | ops-math, ops-nn, ops-cv, ops-transformer |
| `{issue_type}` | 问题类型 | cmake_error, ut_missing, readme_missing, aclnn_doc_missing 等 |
| `{timestamp}` | 时间戳 | 20260427_173045 |

**时间戳获取方式**:
```bash
timestamp=$(date +"%Y%m%d_%H%M%S")
# 输出: 20260427_173045
```

### Issue 文件存放位置

**统一路径**: `reports/{command_name}/issues/`

```
reports/
├── op-doc-completeness/
│   └── issues/                                      # 文档完备性 Issue
│       ├── {repo}_readme_missing_issue_{timestamp}.md
│       └── {repo}_aclnn_doc_missing_issue_{timestamp}.md
├── cmake-scan/
│   └── issues/                                      # CMake 问题 Issue
│       └── {repo}_cmake_error_issue_{timestamp}.md
├── ut-analysis-guide/
│   └── issues/                                      # UT 缺失 Issue
│       └── {repo}_ut_missing_issue_{timestamp}.md
├── ut-test-report/
│   └── issues/                                      # UT 测试 Issue
│       └── {repo}_ut_failure_issue_{timestamp}.md
├── repo-docs-scan/
│   └── issues/                                      # 文档质量 Issue
│       ├── {repo}_doc_error_issue_{timestamp}.md
│       └── {repo}_link_error_issue_{timestamp}.md
└── examples-analysis-guide/
    └── issues/                                      # Examples 缺失 Issue
        └── {repo}_examples_missing_issue_{timestamp}.md
```

---

## 两种输出模式

| 模式 | 触发条件 | 输出方式 |
|------|---------|---------|
| **生成 MD 文档** | 用户未指定仓库（默认）或扫描自动触发 | 保存到 `reports/issues/{repo}_{issue_type}_issue_{timestamp}.md` |
| **直接提交** | 用户指定仓库路径/URL | 通过 GitCode API 直接创建 Issue |

### 用户指令示例

| 用户指令 | 模式 | 说明 |
|---------|------|------|
| "创建一个 issue" | MD 文档 | 默认生成 MD 文档 |
| "提个 issue，问题描述..." | MD 文档 | 默认生成 MD 文档 |
| "往 ops-nn 仓库提 issue" | 直接提交 | 指定仓库则尝试 API 提交 |
| "给 cann/ops-math 创建 issue" | 直接提交 | 指定仓库则尝试 API 提交 |
| 扫描完成后自动生成 | MD 文档 | 扫描 Skill 发现严重问题时自动触发 |

---

## 三种触发场景

### 1. 用户手动触发

用户明确请求创建 Issue，按上述两种模式处理。

### 2. 扫描自动触发

扫描 Skill 执行完成后，自动为严重问题生成 Issue 文件：

**触发条件**：
- 发现 🔴 阻塞/严重问题
- 问题性质为 BUG
- 影响范围明确

**自动生成流程**：
1. 扫描 Skill 提取严重问题列表
2. 调用本 Skill 的 `generate_issue_md` 函数
3. 生成 Issue 文件到 `reports/issues/` 目录
4. 输出用户确认提示

### 3. 批量确认提交

扫描完成后，生成 Issue 汇总文件供用户一次性确认：

```
✅ 扫描完成！

已生成 {n} 个 Issue 文件：

| 序号 | Issue 文件 | Issue 标题 | 目标仓库 |
|:---:|-----------|-----------|---------|
| 1 | reports/issues/ops-nn_001_issue_{timestamp}.md | [Bug-Report]: cmake语法错误 | ops-nn |
| 2 | reports/issues/ops-nn_002_issue_{timestamp}.md | [Bug-Report]: 变量不存在 | ops-nn |

请选择处理方式：
1. 全部提交
2. 选择提交
3. 手动提交
4. 暂不提交
```

---

## 工作流程

1. **解析请求** - 识别是否有目标仓库，确定输出模式
2. **生成时间戳** - 获取当前时间戳 `{timestamp}`
3. **选择模板** - 根据用户描述或问题类型选择合适的模板
4. **生成标题** - 按模板格式生成标题，**必须包含 `[AI 识别]` 标记**
5. **确认内容** - 向用户确认 Issue 标题和内容，重点确认 `[AI 识别]` 标记是否存在
6. **输出处理**:
   - **MD 文档模式**: 创建 `reports/issues/` 目录，生成 `{repo}_{issue_type}_issue_{timestamp}.md` 文件
   - **直接提交模式**: 获取项目 ID，调用 GitCode API 创建 Issue

## 标题格式要求

所有模板标题必须包含 `[AI 识别]` 标记：

| 模板类型 | 标题格式 |
|---------|---------|
| Bug-Report | `[Bug-Report|缺陷反馈]: [AI 识别] <问题简述>` |
| Documentation | `[Documentation|文档反馈]: [AI 识别] <简述>` |
| Requirement | `[Requirement|需求建议]: [AI 识别] <需求简述>` |
| Question | `[Question|问题咨询]: [AI 识别] <问题简述>` |
| Blank | `[AI 识别] <用户自定义标题>` |

## MD 文档格式

生成的 MD 文档结构如下：

```markdown
# <标题>

**标签**: `<标签名>`
**生成时间**: {timestamp}
**Command**: {command_name}

---

<模板正文内容>

---

**提交地址**: https://gitcode.com/<仓库路径>/issues/new
**Issue 文件**: reports/{command_name}/issues/{repo}_{issue_type}_issue_{timestamp}.md
```

## 模板选择

根据用户描述自动选择模板，详见 [templates.md](references/templates.md):

| 用户意图 | 选择模板 |
|---------|---------|
| 发现 bug/缺陷/问题 | Bug-Report |
| 文档有错/文档问题 | Documentation |
| 需要新功能/需求建议 | Requirement |
| 咨询问题/讨论 | Question |
| 其他 | Blank（空白模板）|

**模板文件位置**: `.gitcode/ISSUE_TEMPLATE/*.yml`

## API 使用（直接提交模式）

**基础 URL**: `https://api.gitcode.com/api/v4`

**认证**: Header `PRIVATE-TOKEN: <token>`

### 获取项目 ID

```bash
curl -s --header "PRIVATE-TOKEN: <token>" \
  "https://api.gitcode.com/api/v4/projects/<URL编码路径>"
```

路径编码: `StoneChan_/tmp` → `StoneChan_%2Ftmp`

### 创建 Issue

```bash
curl -s --request POST \
  --header "PRIVATE-TOKEN: <token>" \
  "https://api.gitcode.com/api/v4/projects/<项目ID>/issues" \
  --data "title=<标题>" \
  --data "description=<描述>" \
  --data "labels=<标签>"
```

**可选参数**: `assignee_ids`, `milestone_id`, `confidential`

### 获取 Token

```bash
git credential fill <<EOF
protocol=https
host=gitcode.com
EOF
```

返回的 `password` 字段即为 PRIVATE-TOKEN。

### 权限说明

| 权限等级 | access_level | 能否创建 Issue |
|---------|---------------|----------------|
| Guest | 10 | Web 可，API 不行 |
| Reporter | 20 | 可 |
| Developer | 30 | 可 |

若 API 返回 `403 Forbidden`，说明权限不足，改为生成 MD 文档供用户手动提交。

## 示例

**示例1: 默认生成 MD 文档**
- 用户: "创建一个 issue，cmake/ut.cmake 有语法错误"
- 模板: Bug-Report
- 输出: `reports/cmake-scan/issues/ops-nn_cmake_error_issue_{timestamp}.md`

**示例2: 指定仓库生成 MD**
- 用户: "给 ops-nn 创建个 issue"
- 模板: Bug-Report
- 输出: `reports/cmake-scan/issues/ops-nn_cmake_error_issue_{timestamp}.md`

**示例3: 直接提交**
- 用户: "往 cann/ops-nn 仓库提 issue"
- 模板: Bug-Report
- 标题: `[Bug-Report|缺陷反馈]: [AI 识别] cmake/ut.cmake语法错误`
- 标签: `bug-report`
- 操作: 调用 API 创建 Issue

**示例4: 权限不足降级**
- 用户: "往 cann/ops-nn 仓库提 issue"
- API 返回: 403 Forbidden
- 降级处理: 生成 MD 文档 `reports/cmake-scan/issues/ops-nn_cmake_error_issue_{timestamp}.md`，提示用户手动提交

**示例5: op-doc-completeness 自动生成**
- 扫描完成后自动触发
- 发现 README 缺失
- 输出: `reports/op-doc-completeness/issues/ops-transformer_readme_missing_issue_{timestamp}.md`
- 标题: `[Documentation|文档反馈]: [AI 识别] 补充 XXX 的 README.md`