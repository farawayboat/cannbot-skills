---
name: op-doc-completeness
description: Ascend C 算子文档完备性分析技能。用于扫描 ops-math/ops-nn/ops-transformer/ops-cv 仓库的算子文档完备性，检查 README.md 和 aclnn API 文档是否缺失。扫描完成后自动生成 Issue 文件。当用户需要算子文档质量评估、文档缺失分析时使用。
---

# 算子文档完备性分析

## 概述

本技能用于分析 Ascend C 算子仓库的文档完备性，帮助判断：
- 算子 README.md 是否缺失
- 算子 aclnn API 文档是否缺失
- 不应存在的占位文档

**自动生成 Issue**: ✅ 扫描完成后，针对所有文档缺失问题自动生成 Issue 文件。

---

## 输出目录结构

```
reports/
└── op-doc-completeness/                          # 本 Skill 专属目录
    ├── {repo}_doc_completeness_report_{timestamp}.md    # 扫描报告
    ├── issues/                                   # Issue 文件目录
    │   ├── {repo}_readme_missing_issue_{timestamp}.md   # README 缺失 Issue
    │   └── {repo}_aclnn_doc_missing_issue_{timestamp}.md # aclnn 文档缺失 Issue
    └── his/                                      # 历史报告归档
```

**路径生成示例**:
```bash
command_name="op-doc-completeness"
repo="ops-transformer"
timestamp=$(date +"%Y%m%d_%H%M%S")

# 报告路径
report_path="reports/${command_name}/${repo}_doc_completeness_report_${timestamp}.md"

# Issue 路径
readme_issue_path="reports/${command_name}/issues/${repo}_readme_missing_issue_${timestamp}.md"
aclnn_issue_path="reports/${command_name}/issues/${repo}_aclnn_doc_missing_issue_${timestamp}.md"

# 创建目录
mkdir -p "reports/${command_name}"
mkdir -p "reports/${command_name}/issues"
```

---

## 入口参数

| 参数名 | 含义 | 取值约束 | 初值推断 |
|-------|------|---------|---------|
| repo_type | 仓库类型 | 枚举值["ops-math", "ops-nn", "ops-transformer", "ops-cv"] | 根据工作目录推断 |
| repo_root | 仓库根目录 | 绝对路径 | 默认为 **当前工作目录** 下的 `{repo_type}/` 子目录 |

> **路径推断规则**：所有路径默认基于**当前工作目录**。例如：
> - 当前工作目录为 `/path/to/project/`，repo_type 为 `ops-cv`
> - 则 repo_root = `/path/to/project/ops-cv/`

---

## 判断规则

### 1. README.md 判断规则

每个算子目录都应有 `README.md`（必选）：

| 场景 | README内容要求 |
|-----|---------------|
| 有算子源码（存在 op_host/op_kernel 等目录） | 介绍算子规格：功能说明、输入输出、数据类型支持等 |
| 无算子源码（仅有空目录结构） | 固定一句话引导用户贡献算子源码 |

### 2. aclnn API文档判断规则

**核心判断依据**：仅看 `ACLNNTYPE` 和 `op_api` 目录

| 判断条件 | aclnn来源 | 是否需要docs/aclnn*.md |
|---------|----------|----------------------|
| `ACLNNTYPE=aclnn` 或 `aclnn_inner` | CMake自动生成 | ✅ 必须有 |
| `ACLNNTYPE=aclnn_exclude` + `op_api`目录有`aclnn_xxx.cpp/h` | 手动实现 | ✅ 必须有 |
| `ACLNNTYPE=aclnn_exclude` + `op_api`目录无`aclnn_xxx` | 无aclnn接口 | ❌ 无需 |

**关键区分**：
- `aclnn_xxx.cpp/h`：aclnn 接口实现文件 → 需要文档
- `xxx.cpp/h`（无 aclnn_ 前缀）：L0 接口实现 → 不是 aclnn，无需文档

**注意**：`ascendc_config.json` 中的 `auto_sync` 字段**不决定** aclnn 是否生成，仅控制二进制包同步行为。

---

## 分析流程

### Step 1: 扫描算子目录

```bash
# 查找所有算子目录
find {repo}/image {repo}/objdetect {repo}/experimental -mindepth 1 -maxdepth 1 -type d

# 排除非算子目录
grep -v "/tests" | grep -v "/examples" | grep -v "/docs" | grep -v "/framework"
```

### Step 2: 检查 ACLNNTYPE

```bash
# 检查顶层 CMakeLists.txt
grep -oP "ACLNNTYPE\s+\K[a-z_]+" {算子目录}/CMakeLists.txt

# 检查 op_host/CMakeLists.txt
grep -oP "ACLNNTYPE\s+\K[a-z_]+" {算子目录}/op_host/CMakeLists.txt
```

### Step 3: 检查 op_api 目录

```bash
# 检查顶层 op_api 目录是否有 aclnn_xxx 文件
ls {算子目录}/op_api/aclnn*.cpp {算子目录}/op_api/aclnn*.h 2>/dev/null | wc -l

# 检查 op_host/op_api 目录是否有 aclnn_xxx 文件
ls {算子目录}/op_host/op_api/aclnn*.cpp {算子目录}/op_host/op_api/aclnn*.h 2>/dev/null | wc -l
```

### Step 4: 检查文档状态

```bash
# 检查 README.md
ls {算子目录}/README.md

# 检查 docs/aclnn*.md
ls {算子目录}/docs/aclnn*.md
```

### Step 5: 综合判定

根据判断规则，对每个算子判定：
- README.md 状态
- aclnn 文档需求与状态

---

## 详细判定逻辑

### ACLNNTYPE 参数说明

| 值 | 含义 |
|---|-----|
| `aclnn` | 编译时自动生成 aclnn 接口 |
| `aclnn_inner` | 编译时自动生成 aclnnInner 接口 |
| `aclnn_exclude` | 不自动生成，需手动实现或无 aclnn |

### op_api 目录判断

| 文件类型 | 含义 |
|---------|-----|
| `aclnn_xxx.cpp` + `aclnn_xxx.h` | aclnn 接口实现，需要文档 |
| `xxx.cpp` + `xxx.h`（无 aclnn_ 前缀） | L0 接口，非 aclnn，无需文档 |

### op_api 文件位置

| 位置 | 说明 |
|-----|-----|
| `op_api/aclnn_xxx.cpp` | 标准写法 |
| `op_host/op_api/aclnn_xxx.cpp` | 老写法（历史遗留） |

---

## 输出格式

### 统一报告模板

本 Skill 使用统一报告模板，详见 `templates/unified_report_template.md`。

**本 Skill 特殊字段**（在 `{Skill特殊字段区域}` 增加）：

| 字段名称 | 内容说明 |
|---------|---------|
| 判断规则说明 | README.md判断规则 + aclnn API文档判断规则表格 |
| 文档完备性详情 | README缺失列表 + aclnn缺失列表 + 无需文档列表 + 不应存在占位文档列表 |

### 报告模板（Issue友好格式）

```markdown
# {repo_type} 算子文档完备性扫描报告

**扫描时间**: {date}
**仓库路径**: `{repo_root}`

---

## 一、扫描概览

### 1.1 统计摘要

| 检查项 | 算子总数 | 完备数 | 缺失数 | 无需数 |
|-------|---------|--------|--------|--------|
| README.md | X | Y | Z | 0 |
| aclnn API文档 | X | Y | Z | W |
| **总计** | X | Y | Z | W |

---

## 二、缺失详情汇总表

### 2.1 README.md 缺失详情

| 序号 | 算子路径 | 有算子源码 | 需补充内容 |
|-----|---------|-----------|----------|
| 1 | {算子路径} | 有(op_host) | 算子功能说明、输入输出规格 |

### 2.2 aclnn API文档缺失详情

| 序号 | 算子路径 | ACLNNTYPE | 建议文档路径 |
|-----|---------|-----------|-------------|
| 1 | {算子路径} | aclnn | docs/aclnnXxx.md |

### 2.3 不应存在的占位文档

| 序号 | 算子路径 | ACLNNTYPE | op_api/aclnn | 现有docs | 问题 |
|-----|---------|-----------|-------------|---------|-----|
| 1 | {算子路径} | aclnn_exclude | 无 | aclnnXxx.md | 不应存在占位文档 |

---

## 三、问题详情（Issue格式）

> 以下每个问题均可直接转换为 GitCode Issue 提交

### Issue #1: [Documentation|文档反馈]: 补充 {算子名} 的 README.md

**问题类型**: 文档缺失
**严重程度**: 中等
**影响范围**: {算子路径}

#### Document Link（文档链接）

{算子路径}/README.md

#### Issues Section（问题文档片段）

该算子目录存在源码文件（op_host/op_kernel），但缺少 README.md 文件介绍算子规格。

#### Existing Issues（存在的问题）

算子缺少 README.md 文档，导致：
1. 用户无法了解算子功能说明
2. 用户无法获取输入输出规格
3. 用户无法查看支持的数据类型

#### Expected Behavior（预期结果）

应创建 README.md，包含以下内容：
- 算子功能说明
- 输入输出规格（shape、dtype）
- 支持的数据类型列表
- 调用方式说明

#### Suggested Fix（修复建议）

参考其他算子的 README.md 格式创建文档，如 `math/add/README.md`。

---

### Issue #2: [Documentation|文档反馈]: 补充 {算子名} 的 aclnn API文档

**问题类型**: 文档缺失
**严重程度**: 中等
**影响范围**: {算子路径}

#### Document Link（文档链接）

{算子路径}/docs/aclnn{OpName}.md

#### Issues Section（问题文档片段）

该算子的 ACLNNTYPE 为 `{aclnn_type}`，存在 aclnn 接口，但缺少 aclnn API 文档。

#### Existing Issues（存在的问题）

aclnn API 文档缺失，导致：
1. 用户无法了解接口参数说明
2. 用户无法获取调用示例
3. 用户无法查看返回值说明

#### Expected Behavior（预期结果）

应创建 `docs/aclnn{OpName}.md`，包含以下内容：
- 接口功能说明
- 参数说明表格
- 返回值说明
- 调用示例代码
- 错误码说明

#### Suggested Fix（修复建议）

参考其他算子的 aclnn 文档格式创建，如 `math/add/docs/aclnnAdd.md`。

---

### Issue #3: [Documentation|文档反馈]: 删除 {算子名} 的不应存在的占位文档

**问题类型**: 文档冗余
**严重程度**: 轻微
**影响范围**: {算子路径}

#### Document Link（文档链接）

{算子路径}/docs/aclnnXxx.md

#### Issues Section（问题文档片段）

该算子的 ACLNNTYPE 为 `aclnn_exclude`，且无 `op_api/aclnn_*.cpp` 文件，不应存在 aclnn 文档。

#### Existing Issues（存在的问题）

不应存在的占位文档：
- ACLNNTYPE 为 `aclnn_exclude` 表示不自动生成 aclnn 接口
- 无 `aclnn_*.cpp` 文件表示无自定义 aclnn 接口
- 存在的 aclnn 文档为占位文档，内容无实际意义

#### Expected Behavior（预期结果）

删除不应存在的占位文档，避免用户误导。

#### Suggested Fix（修复建议）

删除文件 `{算子路径}/docs/aclnnXxx.md`

---

## 四、判断规则说明

### README.md 判断规则

| 场景 | README内容要求 |
|-----|---------------|
| 有算子源码（存在 op_host/op_kernel） | 介绍算子规格：功能说明、输入输出、数据类型支持 |
| 无算子源码（仅有空目录结构） | 固定一句话引导用户贡献算子源码 |

### aclnn API文档判断规则

| ACLNNTYPE | op_api/aclnn | 是否需要aclnn文档 |
|-----------|-------------|------------------|
| `aclnn` 或 `aclnn_inner` | CMake自动生成 | ✅ 必须有 |
| `aclnn_exclude` + 有 `aclnn_*.cpp` | 手动实现 | ✅ 必须有 |
| `aclnn_exclude` + 无 `aclnn_*.cpp` | 无aclnn接口 | ❌ 无需 |

---

**报告生成时间**: {timestamp}
```

---

### Issue 格式规范

每个文档缺失问题需遵循 GitCode Issue 模板格式：

#### 1. 问题标题格式

```
[Documentation|文档反馈]: 补充/删除 {算子名} 的 {文档类型}
```

示例：
- `[Documentation|文档反馈]: 补充 abs 的 README.md`
- `[Documentation|文档反馈]: 补充 add 的 aclnn API文档`
- `[Documentation|文档反馈]: 删除 pad_v3_grad 的不应存在的占位文档`

#### 2. Description 字段映射

| Issue 字段 | 报告内容 |
|-----------|---------|
| Document Link | 缺失文档的预期路径或文件路径 |
| Issues Section | 当前状态描述（缺少/不应存在） |
| Existing Issues | 文档缺失的影响（用户无法了解...） |
| Expected Behavior | 应创建的文档内容要求 |
| Suggested Fix | 参考文档或具体操作建议 |

---

## 输出检查项

完成分析后，确保输出以下内容：

### 终端输出检查

| 检查项 | 内容 |
|-------|------|
| 判断规则说明 | README 和 aclnn 判断规则 |
| 统计摘要 | 两类检查项的完备/缺失/无需统计 |
| README 缺失列表 | 缺失算子路径和补充建议 |
| aclnn 缺失列表 | 缺失算子路径和建议文档名 |
| 占位文档列表 | 不应存在文档的算子路径 |

### 报告文件检查

| 文件 | 位置 | 内容 |
|------|------|------|
| Markdown 报告 | `reports/op-doc-completeness/{repo}_doc_completeness_report_{timestamp}.md` | 完整报告（Issue格式） |
| README 缺失 Issue | `reports/op-doc-completeness/issues/{repo}_readme_missing_issue_{timestamp}.md` | 自动生成 |
| aclnn 文档缺失 Issue | `reports/op-doc-completeness/issues/{repo}_aclnn_doc_missing_issue_{timestamp}.md` | 自动生成 |

### Issue 自动创建

扫描完成后，**自动生成 Issue 文件**：

**触发条件**: ✅ **所有文档缺失问题**

| 问题类型 | Issue 类型 | 自动生成 |
|---------|-----------|---------|
| README.md 缺失 | readme_missing | ✅ 自动生成 |
| aclnn API 文档缺失 | aclnn_doc_missing | ✅ 自动生成 |

**Issue 文件命名**:
- README 缺失：`reports/op-doc-completeness/issues/{repo}_readme_missing_issue_{timestamp}.md`
- aclnn 文档缺失：`reports/op-doc-completeness/issues/{repo}_aclnn_doc_missing_issue_{timestamp}.md`

**用户确认流程**:
```
扫描完成！发现 {n} 个 README 缺失和 {m} 个 aclnn 文档缺失，已生成 Issue 文件：

| 序号 | Issue 文件 | Issue 标题 |
|:---:|-----------|-----------|
| 1 | reports/op-doc-completeness/issues/{repo}_readme_missing_issue_{timestamp}.md | [Documentation]: 补充 XXX 的 README.md |

请选择处理方式：
1. 全部提交 - API 直接提交所有 Issue
2. 选择提交 - 选择部分 Issue 提交
3. 手动提交 - 我会自行复制内容提交
4. 暂不提交 - 仅保留 Issue 文件
```

### 完整检查清单

- [ ] 已输出判断规则说明
- [ ] 已输出统计摘要表格
- [ ] 已输出 README 缺失详情
- [ ] 已输出 aclnn 文档缺失详情
- [ ] 已输出不应存在的占位文档（如有）
- [ ] 已生成 Markdown 报告（Issue格式）
- [ ] 已生成 Issue 文件（README 缺失）
- [ ] 已生成 Issue 文件（aclnn 文档缺失）
- [ ] 问题详情已按 Issue 格式组织
- [ ] 已提示用户选择提交方式

---

## 扫描脚本

本技能提供扫描脚本：

| 脚本 | 功能 |
|------|------|
| `scripts/op_doc_scan.py` | 扫描算子目录，生成分析报告 |

### 脚本用法

```bash
python scripts/op_doc_scan.py --repo ops-cv

可选参数：
  --repo          仓库类型（ops-math/ops-nn/ops-transformer/ops-cv）
  --repo-root     仓库根目录（默认根据 repo 推断）
  --output        输出报告文件路径（默认 reports/op-doc-completeness/{repo}_doc_completeness_report_{timestamp}.md）
```

---

## 用户交互规则

当用户请求文档完备性分析时：

| 用户表述 | 分析行为 |
|---------|---------|
| "分析算子文档完备性" | 执行完整分析 |
| "检查 README 缺失" | 仅检查 README.md |
| "检查 aclnn 文档缺失" | 仅检查 aclnn 文档 |
| "扫描 ops-cv 文档" | 执行完整分析 |

---

## 附录

### ascendc_config.json 说明

`ascendc_config.json` 中 `auto_sync` 字段含义：

| auto_sync值 | 含义 |
|-------------|-----|
| `true` | 算子会打包到二进制包，支持同步 |
| `false` | 仅编译 kernel，不支持同步 |

**注意**：`auto_sync` 不影响 aclnn 接口是否生成。aclnn 生成由 `ACLNNTYPE` 决定。

### 参考文档

- ACLNNTYPE 参数详解：见仓库 CMakeLists.txt
- op_api 目录规范：见算子开发指南