# Issue 创建流程规范

## 一、目录结构规范

### 1.1 统一目录结构

每个 Command/Skill 对应独立目录，报告和 Issues 分离存放：

```
reports/
├── op-doc-completeness/                          # 算子文档完备性扫描
│   ├── {repo}_doc_completeness_report_{timestamp}.md
│   ├── issues/
│   │   ├── {repo}_readme_missing_issue_{timestamp}.md
│   │   └── {repo}_aclnn_doc_missing_issue_{timestamp}.md
│   └── his/                                      # 历史报告归档
├── cmake-scan/                                   # CMake 配置问题扫描
│   ├── {repo}_cmake_report_{timestamp}.md
│   ├── issues/
│   │   └── {repo}_cmake_error_issue_{timestamp}.md
│   └── his/
├── ut-analysis-guide/                            # UT 缺失分析
│   ├── {repo}_ut_missing_report_{timestamp}.md
│   ├── issues/
│   │   └── {repo}_ut_missing_issue_{timestamp}.md
│   └── his/
├── ut-test-report/                               # UT 测试执行与报告
│   ├── {repo}_ut_test_report_{timestamp}.md
│   ├── issues/
│   │   └── {repo}_ut_failure_issue_{timestamp}.md
│   └── his/
├── repo-docs-scan/                               # 仓库文档质量扫描
│   ├── {repo}_doc_scan_report_{timestamp}.md
│   ├── issues/
│   │   ├── {repo}_doc_error_issue_{timestamp}.md
│   │   └── {repo}_link_error_issue_{timestamp}.md
│   └── his/
├── examples-analysis-guide/                      # Examples 缺失分析
│   ├── {repo}_examples_report_{timestamp}.md
│   ├── issues/
│   │   └── {repo}_examples_missing_issue_{timestamp}.md
│   └── his/
├── examples-test-report/                         # Examples 测试执行与报告
│   ├── {repo}_examples_test_report_{timestamp}.md
│   ├── issues/
│   │   └── {repo}_examples_failure_issue_{timestamp}.md
│   └── his/
└── his/                                          # 全局历史归档（可选）
```

### 1.2 报告文件命名

**格式**: `reports/{command_name}/{repo}_{scan_type}_report_{YYYYMMDD_HHMMSS}.md`

| 部分 | 说明 | 示例 |
|-----|------|------|
| `{command_name}` | Command 名称 | op-doc-completeness, cmake-scan, ut-analysis-guide 等 |
| `{repo}` | 仓库名称 | ops-math, ops-nn, ops-cv, ops-transformer |
| `{scan_type}` | 扫描类型 | doc_completeness, cmake, ut_missing, ut_test 等 |
| `{YYYYMMDD_HHMMSS}` | 时间戳 | 20260427_173045 |

**示例**:
- `reports/op-doc-completeness/ops-transformer_doc_completeness_report_20260428_151345.md`
- `reports/cmake-scan/ops-nn_cmake_report_20260427_173045.md`
- `reports/ut-analysis-guide/ops-math_ut_missing_report_20260427_173045.md`

### 1.3 Issue 文件命名

**格式**: `reports/{command_name}/issues/{repo}_{issue_type}_issue_{YYYYMMDD_HHMMSS}.md`

| 部分 | 说明 | 示例 |
|-----|------|------|
| `{command_name}` | Command 名称 | op-doc-completeness, cmake-scan 等 |
| `{repo}` | 目标仓库 | ops-math, ops-nn, ops-cv, ops-transformer |
| `{issue_type}` | Issue类型 | readme_missing, aclnn_doc_missing, cmake_error, ut_missing 等 |
| `{YYYYMMDD_HHMMSS}` | 时间戳 | 20260427_173045 |

**示例**:
- `reports/op-doc-completeness/issues/ops-transformer_readme_missing_issue_20260428_151345.md`
- `reports/cmake-scan/issues/ops-nn_cmake_error_issue_20260427_173045.md`
- `reports/ut-analysis-guide/issues/ops-math_ut_missing_issue_20260427_173045.md`

### 1.4 扫描类型与 Issue 类型映射

| 扫描 Command | scan_type | issue_type | Issue 模板 | 自动生成 |
|-------------|-----------|------------|-----------|---------|
| cmake-scan | cmake | cmake_error | Bug-Report | ✅ **所有问题** |
| repo-docs-scan | doc_scan | doc_error, link_error | Documentation | ✅ **所有问题** |
| ut-analysis-guide | ut_missing | ut_missing | Bug-Report | ✅ **所有问题** |
| ut-test-report | ut_test | ut_failure | Bug-Report | ✅ **所有问题** |
| op-doc-completeness | doc_completeness | readme_missing, aclnn_doc_missing | Documentation | ✅ **所有问题** |
| examples-analysis-guide | examples | examples_missing | Requirement | ✅ **所有问题** |
| examples-test-report | examples_test | examples_failure | Bug-Report | ✅ **所有问题** |

> **核心规则**：**所有问题都自动生成 Issue 文件**，按优先级排序：
> - 🔴 高优先级（严重/阻塞）→ Bug-Report → 排在前 1-N 位
> - 🟠 中优先级（失败/中等）→ Bug-Report → 排在中间
> - 🟡 低优先级（警告/轻微）→ Documentation → 排在后面

### 1.5 Issue 文件优先级命名

**命名格式**: `{repo}_{issue_type}_{priority}_{timestamp}.md`

| 优先级标识 | 适用问题 | 排序位置 |
|----------|---------|:---:|
| `_high_` | 🔴 严重/阻塞 | 前 1-N |
| `_medium_` | 🟠 失败/中等 | 中间 |
| `_low_` | 🟡 警告/轻微 | 后面 |

**示例**：
- `ops-cv_cmake_error_high_20260427_173045.md` - 高优先级
- `ops-cv_cmake_error_medium_20260427_173045.md` - 中优先级
- `ops-cv_link_error_low_20260427_173045.md` - 低优先级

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
reports/{command_name}/{repo}_{scan_type}_report_{timestamp}.md
```

#### Step 3: 提取问题

从报告中提取需要提交 Issue 的问题列表：
- 严重程度为 🔴 的问题（阻塞/严重）
- 问题性质为 BUG 的问题
- 影响范围明确的问题
- **op-doc-completeness**: 所有 README 缺失和 aclnn 文档缺失问题

#### Step 4: 生成 Issue MD 文件

调用 `gitcode-issue-creator` Skill，生成 Issue 文件：

```
reports/{command_name}/issues/{repo}_{issue_type}_issue_{timestamp}.md
```

**每个问题单独生成一个 Issue 文件**，命名规则：
```
reports/{command_name}/issues/{repo}_{issue_type}_issue_{timestamp}.md
```

例如：
- `reports/op-doc-completeness/issues/ops-transformer_readme_missing_issue_20260428.md`（README 缺失）
- `reports/op-doc-completeness/issues/ops-transformer_aclnn_doc_missing_issue_20260428.md`（aclnn 文档缺失）
- `reports/cmake-scan/issues/ops-nn_cmake_error_issue_20260427_173045.md`（CMake 问题）

#### Step 5: 用户确认

提示用户确认 Issue 内容：

```
已生成以下 Issue 文件，请确认：

| 序号 | Issue 文件 | Issue 标题 | 提交目标 |
|:---:|-----------|-----------|---------|
| 1 | `reports/op-doc-completeness/issues/{repo}_readme_missing_issue_{timestamp}.md` | [Documentation]: 补充 README.md | {repo} |
| 2 | `reports/op-doc-completeness/issues/{repo}_aclnn_doc_missing_issue_{timestamp}.md` | [Documentation]: 补充 aclnn API文档 | {repo} |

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
- Issue 1: https://gitcode.com/CANN/ops-transformer/issues/new
- Issue 2: https://gitcode.com/CANN/ops-transformer/issues/new

文件路径：
- reports/op-doc-completeness/issues/ops-transformer_readme_missing_issue_20260428.md
- reports/op-doc-completeness/issues/ops-transformer_aclnn_doc_missing_issue_20260428.md
```

---

## 三、各 Skill Issue 创建触发点

### 核心规则

**所有 Skill 遵循统一规则**：**扫描完成后，所有问题自动生成 Issue 文件，按优先级排序**

```
Issue 文件排序：
├── 高优先级 Issue（🔴 严重/阻塞）
│   ├── Issue #1: [Bug-Report]: {repo} {严重问题}
│   ├── Issue #2: [Bug-Report]: {repo} {阻塞问题}
│   └── ...
├── 中优先级 Issue（🟠 失败/中等）
│   ├── Issue #N: [Bug-Report]: {repo} {中等问题}
│   └── ...
└── 低优先级 Issue（🟡 警告/轻微）
    ├── Issue #M: [Documentation]: {repo} {轻微问题}
    └── ...
```

### Issue 类型与优先级映射

| 问题严重程度 | Issue 类型 | 优先级标识 | 排序位置 |
|:---:|:---:|:---:|:---:|
| 🔴 严重/阻塞 | Bug-Report | `_high_` | 前 1-N |
| 🟠 失败/中等 | Bug-Report | `_medium_` | 中间 |
| 🟡 警告/轻微 | Documentation | `_low_` | 后面 |
| 🟢 信息 | Documentation | `_low_` | 最后 |

---

### 3.1 cmake-scan

**触发时机**: 扫描完成后，发现所有问题

**Issue 类型**: Bug-Report（高/中优先级），Documentation（低优先级）

**自动生成规则**: ✅ **所有问题自动生成 Issue，按优先级排序**

**输出**:
```markdown
## Issue 创建提示

扫描发现 {n} 个问题，已生成 Issue 文件（按优先级排序）：

=== 高优先级 Issue ({high_count} 个) ===
| 序号 | Issue 文件 | 问题类型 |
|:---:|-----------|---------|
| 1 | reports/cmake-scan/issues/{repo}_cmake_error_high_{timestamp}.md | OPTYPE不一致 |
| ... | ... | ... |

=== 中优先级 Issue ({medium_count} 个) ===
| 序号 | Issue 文件 | 问题类型 |
|:---:|-----------|---------|

=== 低优先级 Issue ({low_count} 个) ===
| 序号 | Issue 文件 | 问题类型 |
|:---:|-----------|---------|

是否需要提交 Issue？
```

### 3.2 repo-docs-scan

**触发时机**: 扫描完成后，发现所有问题

**Issue 类型**: Documentation

**自动生成规则**: ✅ **所有问题自动生成 Issue，按优先级排序**

**输出**:
```markdown
## Issue 创建提示

扫描发现 {n} 个问题，已生成 Issue 文件（按优先级排序）：

=== 高优先级 Issue ===
断链TOP10、严重文档错误

=== 中优先级 Issue ===
执行验证失败问题

=== 低优先级 Issue ===
轻微描述问题
```

### 3.3 ut-analysis-guide

**触发时机**: 分析完成后，发现所有 UT 缺失

**Issue 类型**: Bug-Report（高/中优先级），Requirement（低优先级）

**自动生成规则**: ✅ **所有 UT 缺失自动生成 Issue，按优先级排序**

**输出**:
```markdown
## Issue 创建提示

分析发现 {n} 个 UT 缺失，已生成 Issue 文件（按优先级排序）：

=== 高优先级 Issue ===
高优先级 UT 缺失列表

=== 中优先级 Issue ===
中优先级 UT 缺失列表

=== 低优先级 Issue ===
低优先级 UT 缺失列表
```

### 3.4 ut-test-report

**触发时机**: 测试完成后，发现所有问题

**Issue 类型**: Bug-Report

**自动生成规则**: ✅ **所有问题自动生成 Issue，按优先级排序**

**输出**:
```markdown
## Issue 创建提示

测试发现 {n} 个问题，已生成 Issue 文件（按优先级排序）：

=== 高优先级 Issue ===
阻塞问题（段错误）

=== 中优先级 Issue ===
测试失败问题

=== 低优先级 Issue ===
警告问题
```

### 3.5 op-doc-completeness

**触发时机**: 扫描完成后，发现所有文档缺失

**Issue 类型**: Documentation

**自动生成规则**: ✅ **所有缺失问题自动生成 Issue，按优先级排序**

**输出**:
```markdown
## Issue 创建提示

扫描发现 {n} 个 README 缺失和 {m} 个 aclnn API 文档缺失，已生成 Issue 文件（按优先级排序）：

=== 高优先级 Issue ===
有算子源码但 README 缺失

=== 中优先级 Issue ===
aclnn API 文档缺失

=== 低优先级 Issue ===
无算子源码但存在占位文档（需删除）
```

### 3.6 examples-analysis-guide

**触发时机**: 扫描完成后，发现所有 examples 缺失

**Issue 类型**: Requirement

**自动生成规则**: ✅ **所有缺失自动生成 Issue，按优先级排序**

**输出**:
```markdown
## Issue 创建提示

发现 {n} 个算子缺少 examples，已生成 Issue 文件（按优先级排序）：

=== 高优先级 Issue ===
有 kernel 和调用接口但无 examples

=== 中优先级 Issue ===
有调用接口但无 examples

=== 低优先级 Issue ===
建议补充但不强制
```

### 3.7 examples-test-report

**触发时机**: 测试完成后，发现所有失败问题

**Issue 类型**: Bug-Report

**自动生成规则**: ✅ **所有失败问题自动生成 Issue，按优先级排序**

| 问题类型 | Issue 类型 | 优先级 | 自动生成 |
|---------|-----------|:---:|---------|
| 段错误阻塞 | Bug-Report | 高 | ✅ 自动生成 |
| eager 测试失败 | Bug-Report | 中 | ✅ 自动生成 |
| graph 测试失败 | Bug-Report | 中 | ✅ 自动生成 |
| 编译失败 | Bug-Report | 中 | ✅ 自动生成 |

**输出**:
```markdown
## Issue 创建提示

测试发现 {n} 个失败问题，已生成 Issue 文件（按优先级排序）：

=== 高优先级 Issue ===
| 序号 | Issue 文件 | Issue 标题 |
|:---:|-----------|-----------|
| 1 | reports/examples-test-report/issues/{repo}_{op}_examples_failure_high_{timestamp}.md | [Bug-Report]: {repo} {op} 段错误阻塞 |

=== 中优先级 Issue ===
| 序号 | Issue 文件 | Issue 标题 |
|:---:|-----------|-----------|
| 1 | reports/examples-test-report/issues/{repo}_{op}_examples_failure_medium_{timestamp}.md | [Bug-Report]: {repo} {op} eager 测试失败 |

=== 低优先级 Issue ===
暂无

是否需要提交 Issue？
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

### 5.1 统一目录结构

每个 Command/Skill 对应独立目录：

```
reports/
├── op-doc-completeness/                          # 算子文档完备性扫描
│   ├── {repo}_doc_completeness_report_{timestamp}.md
│   ├── issues/
│   │   ├── {repo}_readme_missing_issue_{timestamp}.md
│   │   └── {repo}_aclnn_doc_missing_issue_{timestamp}.md
│   └── his/
├── cmake-scan/                                   # CMake 配置问题扫描
│   ├── {repo}_cmake_report_{timestamp}.md
│   ├── issues/
│   │   └── {repo}_cmake_error_issue_{timestamp}.md
│   └── his/
├── ut-analysis-guide/                            # UT 缺失分析
│   ├── {repo}_ut_missing_report_{timestamp}.md
│   ├── issues/
│   │   └── {repo}_ut_missing_issue_{timestamp}.md
│   └── his/
├── ut-test-report/                               # UT 测试执行与报告
│   ├── {repo}_ut_test_report_{timestamp}.md
│   ├── issues/
│   │   └── {repo}_ut_failure_issue_{timestamp}.md
│   └── his/
├── repo-docs-scan/                               # 仓库文档质量扫描
│   ├── {repo}_doc_scan_report_{timestamp}.md
│   ├── issues/
│   │   ├── {repo}_doc_error_issue_{timestamp}.md
│   │   └── {repo}_link_error_issue_{timestamp}.md
│   └── his/
├── examples-analysis-guide/                      # Examples 缺失分析
│   ├── {repo}_examples_report_{timestamp}.md
│   ├── issues/
│   │   └── {repo}_examples_missing_issue_{timestamp}.md
│   └── his/
├── examples-test-report/                         # Examples 测试执行与报告
│   ├── {repo}_examples_test_report_{timestamp}.md
│   ├── issues/
│   │   └── {repo}_examples_failure_issue_{timestamp}.md
│   └── his/
└── his/                                          # 全局历史归档（可选）
```

### 5.2 目录创建规则

执行扫描时自动创建目录：

```bash
# 创建报告目录
mkdir -p reports/{command_name}

# 创建 Issues 目录
mkdir -p reports/{command_name}/issues

# 创建历史归档目录（可选）
mkdir -p reports/{command_name}/his
```

### 5.3 报告路径生成示例

```bash
command_name="op-doc-completeness"
repo="ops-transformer"
timestamp=$(date +"%Y%m%d_%H%M%S")

# 报告路径
report_path="reports/${command_name}/${repo}_doc_completeness_report_${timestamp}.md"

# Issue 路径
issue_path="reports/${command_name}/issues/${repo}_readme_missing_issue_${timestamp}.md"
```

---

## 六、用户交互流程

### 6.1 扫描完成提示

```
✅ 扫描完成！

报告已生成: reports/{command_name}/{repo}_{scan_type}_report_{timestamp}.md

发现 {n} 个问题，已生成 Issue 文件：

| 序号 | Issue 文件 | Issue 标题 | 目标仓库 |
|:---:|-----------|-----------|---------|
| 1 | reports/{command_name}/issues/{repo}_{issue_type}_issue_{timestamp}.md | [Documentation]: ... | {repo} |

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
| 1 | [Documentation]: 补充 README.md | ✅ 成功 | https://gitcode.com/CANN/ops-transformer/issues/123 |
| 2 | [Documentation]: 补充 aclnn API文档 | ❌ 权限不足 | 请手动提交 |

提交地址：https://gitcode.com/CANN/{repo}/issues/new
Issue 文件路径：reports/{command_name}/issues/{repo}_aclnn_doc_missing_issue_{timestamp}.md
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
command_name="op-doc-completeness"  # 或 cmake-scan, ut-analysis-guide 等
timestamp=$(date +"%Y%m%d_%H%M%S")

# 报告路径
report_path="reports/${command_name}/${repo}_${scan_type}_report_${timestamp}.md"

# Issue 路径
issue_path="reports/${command_name}/issues/${repo}_${issue_type}_issue_${timestamp}.md"

# 创建目录
mkdir -p "reports/${command_name}"
mkdir -p "reports/${command_name}/issues"
```