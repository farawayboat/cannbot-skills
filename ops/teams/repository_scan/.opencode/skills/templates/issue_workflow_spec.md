# Issue 创建流程规范

## 一、命名规范

### 1.1 报告文件命名

**格式**: `reports/{repo}_{scan_type}_report_{YYYYMMDD_HHMMSS}.md`

| 部分 | 说明 | 示例 |
|-----|------|------|
| `{repo}` | 仓库名称 | ops-math, ops-nn, ops-cv, ops-transformer |
| `{scan_type}` | 扫描类型 | ut_test, ut_missing, doc_scan, cmake, examples, doc_completeness |
| `{YYYYMMDD_HHMMSS}` | 时间戳 | 20260427_173045 |

**示例**:
- `reports/ops-math_ut_test_report_20260427_173045.md`
- `reports/ops-nn_cmake_report_20260427_173045.md`
- `reports/ops-cv_doc_scan_report_20260427_173045.md`

### 1.2 Issue 文件命名

**格式**: `reports/issues/{repo}_{issue_type}_issue_{YYYYMMDD_HHMMSS}.md`

| 部分 | 说明 | 示例 |
|-----|------|------|
| `{repo}` | 目标仓库 | ops-math, ops-nn, ops-cv, ops-transformer |
| `{issue_type}` | Issue类型 | cmake_error, ut_missing, doc_error, link_error |
| `{YYYYMMDD_HHMMSS}` | 时间戳 | 20260427_173045 |

**示例**:
- `reports/issues/ops-nn_cmake_error_issue_20260427_173045.md`
- `reports/issues/ops-math_ut_missing_issue_20260427_173045.md`
- `reports/issues/ops-cv_doc_error_issue_20260427_173045.md`

### 1.3 扫描类型与 Issue 类型映射

| 扫描 Skill | scan_type | issue_type | Issue 模板 |
|-----------|-----------|------------|-----------|
| cmake-scan | cmake | cmake_error | Bug-Report |
| repo-docs-scan | doc_scan | doc_error, link_error | Documentation |
| ut-analysis-guide | ut_missing | ut_missing | Bug-Report |
| ut-test-report | ut_test | ut_failure | Bug-Report |
| op-doc-completeness | doc_completeness | doc_missing | Documentation |
| examples-analysis-guide | examples | examples_missing | Requirement |

---

## 二、Issue 创建流程

### 2.1 流程总览

```
扫描执行 → 生成报告 → 提取问题 → 生成 Issue MD → 用户确认 → 选择提交方式
    │           │          │           │            │           │
    ▼           ▼          ▼           ▼            ▼           ▼
  Step 1    Step 2     Step 3      Step 4       Step 5     Step 6/7
```

### 2.2 详细步骤

#### Step 1: 扫描执行

各 Skill 执行扫描任务，收集问题数据。

#### Step 2: 生成报告

生成带时间戳的报告文件：
```
reports/{repo}_{scan_type}_report_{timestamp}.md
```

#### Step 3: 提取问题

从报告中提取需要提交 Issue 的问题列表：
- 严重程度为 🔴 的问题（阻塞/严重）
- 问题性质为 BUG 的问题
- 影响范围明确的问题

#### Step 4: 生成 Issue MD 文件

调用 `gitcode-issue-creator` Skill，生成 Issue 文件：

```
reports/issues/{repo}_{issue_type}_issue_{timestamp}.md
```

**每个问题单独生成一个 Issue 文件**，命名规则：
```
reports/issues/{repo}_{problem_id}_issue_{timestamp}.md
```

例如：
- `reports/issues/ops-nn_cmake_001_issue_20260427_173045.md`（第1个问题）
- `reports/issues/ops-nn_cmake_002_issue_20260427_173045.md`（第2个问题）

#### Step 5: 用户确认

提示用户确认 Issue 内容：

```
已生成以下 Issue 文件，请确认：

| 序号 | Issue 文件 | Issue 标题 | 提交目标 |
|:---:|-----------|-----------|---------|
| 1 | `reports/issues/ops-nn_cmake_001_issue_...md` | [Bug-Report]: cmake语法错误 | ops-nn |
| 2 | `reports/issues/ops-nn_cmake_002_issue_...md` | [Bug-Report]: 变量不存在 | ops-nn |

确认选项：
1. 全部提交 - 直接通过 API 提交所有 Issue
2. 选择提交 - 选择部分 Issue 提交
3. 手动提交 - 用户自行复制内容提交
4. 暂不提交 - 仅保留 Issue 文件，后续手动处理
```

#### Step 6: API 直接提交（用户选择"全部提交"或"选择提交"）

调用 GitCode API 创建 Issue：

```bash
curl -s --request POST \
  --header "PRIVATE-TOKEN: <token>" \
  "https://api.gitcode.com/api/v4/projects/<project_id>/issues" \
  --data "title=<标题>" \
  --data "description=<描述>" \
  --data "labels=<标签>"
```

**提交结果记录**：
- 成功：记录 Issue URL
- 失败（403）：提示权限不足，改为手动提交

#### Step 7: 手动提交（用户选择"手动提交"）

提供提交链接：
```
Issue 文件已生成，请手动提交：
- Issue 1: https://gitcode.com/CANN/ops-nn/issues/new
- Issue 2: https://gitcode.com/CANN/ops-nn/issues/new

文件路径：
- reports/issues/ops-nn_cmake_001_issue_20260427_173045.md
- reports/issues/ops-nn_cmake_002_issue_20260427_173045.md
```

---

## 三、各 Skill Issue 创建触发点

### 3.1 cmake-scan

**触发时机**: 扫描完成后，发现 BUG 类型问题

**Issue 类型**: Bug-Report

**输出**:
```markdown
## Issue 创建提示

扫描发现 {n} 个 BUG 类型问题，已生成 Issue 文件：

| 序号 | Issue 文件 | 问题类型 |
|:---:|-----------|---------|
| ... | ... | ... |

是否需要提交 Issue？
```

### 3.2 repo-docs-scan

**触发时机**: 扫描完成后，发现断链或文档错误

**Issue 类型**: Documentation

**输出**:
```markdown
## Issue 创建提示

扫描发现 {n} 个文档问题和 {m} 个断链问题，已生成 Issue 文件。
```

### 3.3 ut-analysis-guide

**触发时机**: 分析完成后，发现高优先级 UT 缺失

**Issue 类型**: Bug-Report（高优先级）或 Requirement（中优先级）

**输出**:
```markdown
## Issue 创建提示

发现 {n} 个高优先级 UT 缺失，已生成 Issue 文件。
```

### 3.4 ut-test-report

**触发时机**: 测试完成后，发现阻塞问题

**Issue 类型**: Bug-Report

**输出**:
```markdown
## Issue 创建提示

测试发现 {n} 个阻塞问题，已生成 Issue 文件。
```

### 3.5 op-doc-completeness

**触发时机**: 扫描完成后，发现文档缺失

**Issue 类型**: Documentation

**输出**:
```markdown
## Issue 创建提示

发现 {n} 个 README 缺失和 {m} 个 aclnn API 文档缺失，已生成 Issue 文件。
```

### 3.6 examples-analysis-guide

**触发时机**: 扫描完成后，发现高优先级 examples 缺失

**Issue 类型**: Requirement

**输出**:
```markdown
## Issue 创建提示

发现 {n} 个算子缺少 examples，已生成 Issue 文件。
```

---

## 四、Issue 内容规范

### 4.1 标题格式

**必须包含 `[AI 识别]` 标记**：

| 模板 | 标题格式 |
|-----|---------|
| Bug-Report | `[Bug-Report|缺陷反馈]: [AI 识别] {repo} {问题简述}` |
| Documentation | `[Documentation|文档反馈]: [AI 识别] {repo} {问题简述}` |
| Requirement | `[Requirement|需求建议]: [AI 识别] {repo} {需求简述}` |

### 4.2 正文格式

参考 `gitcode-issue-creator/references/templates.md`：

**Bug-Report 正文结构**:
```
### Describe the current behavior / 问题描述
{问题描述}

### Environment / 环境信息
- 仓库: {repo}
- 问题类型: {issue_type}
- 问题文件数: {count}
- 问题性质: BUG

### Steps to reproduce the issue / 重现步骤
1. {步骤1}
2. {步骤2}

### Describe the expected behavior / 预期结果
{修复建议}

### Related log / screenshot / 日志 / 截图
{问题文件列表}

### Special notes for this issue/备注
{影响说明}
```

---

## 五、目录结构

```
reports/
├── {repo}_{scan_type}_report_{timestamp}.md    # 扫描报告（带时间戳）
├── issues/
│   ├── {repo}_{problem_id}_issue_{timestamp}.md # Issue 文件（带时间戳）
│   └── issue_summary_{timestamp}.md             # Issue 汇总（可选）
├── scan_reports/
│   └── {repo}_scan_report_{timestamp}.md        # 文档质量扫描报告
├── ut_reports/
│   └── {repo}_ut_test_report_{timestamp}.md     # UT 测试报告
└── his/                                         # 历史报告（归档）
```

---

## 六、用户交互流程

### 6.1 扫描完成提示

```
✅ 扫描完成！

报告已生成: reports/{repo}_{scan_type}_report_{timestamp}.md

发现 {n} 个问题，已生成 Issue 文件：

| 序号 | Issue 文件 | Issue 标题 | 目标仓库 |
|:---:|-----------|-----------|---------|
| 1 | reports/issues/{repo}_001_issue_{timestamp}.md | [Bug-Report]: ... | {repo} |

请选择处理方式：
1. 全部提交 - API 直接提交所有 Issue
2. 选择提交 - 选择部分 Issue 提交
3. 手动提交 - 我会自行复制内容提交
4. 暂不提交 - 仅保留 Issue 文件

请输入选项编号 (1/2/3/4):
```

### 6.2 提交结果反馈

```
提交结果：

| 序号 | Issue 标题 | 提交状态 | Issue URL |
|:---:|-----------|:-------:|---------|
| 1 | [Bug-Report]: cmake语法错误 | ✅ 成功 | https://gitcode.com/CANN/ops-nn/issues/123 |
| 2 | [Bug-Report]: 变量不存在 | ❌ 权限不足 | 请手动提交 |

提交地址：https://gitcode.com/CANN/{repo}/issues/new
Issue 文件路径：reports/issues/{repo}_002_issue_{timestamp}.md
```

---

## 七、时间戳生成方式

### Shell 获取时间戳

```bash
timestamp=$(date +"%Y%m%d_%H%M%S")
echo "20260427_173045"
```

### Python 获取时间戳

```python
from datetime import datetime
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
# "20260427_173045"
```

### 命令别名

```bash
# 在 Skill 中使用
timestamp=$(date +"%Y%m%d_%H%M%S")
report_path="reports/${repo}_${scan_type}_report_${timestamp}.md"
issue_path="reports/issues/${repo}_${issue_type}_issue_${timestamp}.md"
```