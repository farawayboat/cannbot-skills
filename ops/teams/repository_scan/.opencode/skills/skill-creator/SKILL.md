---
name: skill-creator
description: Skill 创建指导技能。用于指导用户创建新的 OpenCode Skill，包含 SKILL.md 文件结构、templates 目录、AGENTS.md/README.md 更新、commands 创建等完整流程。当用户请求创建 skill、添加新技能、编写 skill 模板时使用。
---

# Skill 创建指导

## 概述

本技能用于指导用户创建新的 OpenCode Skill，提供完整的创建流程和模板，包括：
- SKILL.md 文件结构与内容
- **统一模板引用**（遵循 `templates/issue_workflow_spec.md`）
- templates 目录与模板文件
- **同步更新机制**（commands + AGENTS.md + README.md）
- **Issue 自动生成规则**（所有问题生成 Issue，按优先级排序）

---

## 核心原则

### 统一规范遵循

> **重要**：所有新创建的 Skill 必须遵循统一规范

每个 Skill 必须：
1. **引用统一模板**：在 SKILL.md 和 Command 中引用 `templates/issue_workflow_spec.md`
2. **统一目录结构**：报告存放到 `reports/{command_name}/` 目录
3. **统一报告格式**：遵循 `templates/unified_report_template.md`
4. **Issue 自动生成**：所有问题自动生成 Issue 文件，按优先级排序

### 同步更新机制

创建或更新 Skill 时，**必须同步更新**以下文件：

| 文件 | 更新内容 | 必须 |
|------|---------|:---:|
| `.opencode/skills/{skill_name}/SKILL.md` | Skill 主文件 | ✅ |
| `.opencode/commands/{skill_name}.md` | Command 文件 | ✅ |
| `.opencode/skills/templates/unified_report_template.md` | 统一报告模板（添加特殊字段） | ✅ |
| `.opencode/skills/templates/issue_workflow_spec.md` | Issue 流程规范（添加扫描类型） | ✅ |
| `AGENTS.md` | skills 列表、扫描类型表格、快速使用 | ✅ |
| `README.md` | 目录结构、快速使用章节、技能表格 | ✅ |

---

## Issue 自动生成规则

### 核心规则

**所有问题都生成 Issue 文件**，按优先级排序：

```
Issue 文件列表排序：
├── 高优先级 Issue（严重/阻塞）
│   ├── Issue #1: [Bug-Report]: {repo} {严重问题}
│   ├── Issue #2: [Bug-Report]: {repo} {阻塞问题}
│   └── ...
├── 中优先级 Issue（中等/非阻塞）
│   ├── Issue #N: [Bug-Report]: {repo} {中等问题}
│   └── ...
└── 低优先级 Issue（轻微/信息）
    ├── Issue #M: [Documentation]: {repo} {轻微问题}
    └── ...
```

### Issue 类型与优先级映射

| 问题严重程度 | Issue 类型 | 优先级 | 排序位置 |
|:---:|:---:|:---:|:---:|
| 🔴 严重/阻塞 | Bug-Report | 高 | 前 1-N |
| 🟠 失败/中等 | Bug-Report | 中 | 中间 |
| 🟡 警告/轻微 | Documentation | 低 | 后面 |
| 🟢 信息 | Documentation | 低 | 最后 |

### Issue 文件命名

```
reports/{command_name}/issues/{repo}_{issue_type}_issue_{timestamp}.md
```

---

## Skill 创建流程

```
Step 1: 创建目录结构
    │
    ├── 创建 skills/{skill_name}/ 目录
    ├── 创建 templates/ 子目录（可选，推荐统一到 skills/templates/）
    │
    ▼
Step 2: 编写 SKILL.md
    │
    ├── 定义元信息（name、description）
    ├── 编写概述与入口参数
    ├── 编写执行流程
    ├── 添加报告与 Issue 输出规范（引用统一模板）
    ├── 添加 Issue 自动生成规则
    │
    ▼
Step 3: 更新统一模板
    │
    ├── 更新 unified_report_template.md（添加特殊字段）
    ├── 更新 issue_workflow_spec.md（添加扫描类型）
    │
    ▼
Step 4: 创建 Command 文件
    │
    ├── 创建 commands/{skill_name}.md
    ├── 引用统一规范
    ├── 添加 Issue 自动生成规则
    │
    ▼
Step 5: 同步更新根目录文档
    │
    ├── 更新 AGENTS.md（skills 列表 + 扫描类型表格）
    ├── 更新 README.md（目录结构 + 快速使用 + 技能表格）
    │
    ▼
Step 6: 验证完成
```

---

## Step 1：创建目录结构

### 标准目录结构

```
.opencode/skills/{skill_name}/
├── SKILL.md                    # 必需：技能描述与流程
└── templates/                  # 可选：模板文件（推荐统一到 skills/templates/）
```

> **推荐**：模板文件统一存放到 `.opencode/skills/templates/` 目录，遵循统一规范。

### 创建命令

```bash
# 创建基础目录
mkdir -p .opencode/skills/{skill_name}

# 模板统一存放（推荐）
mkdir -p .opencode/skills/templates
```

---

## Step 2：编写 SKILL.md

### SKILL.md 必需章节

```markdown
---
name: {skill_name}
description: {skill_description}。用于{具体用途}。当用户{触发条件}时使用。
---

# {技能标题}

## 概述

## 入口参数

## 执行流程

## 报告与 Issue 输出规范       ← 必需：引用统一模板

## Issue 自动生成规则          ← 必需：定义自动生成规则

## 快速使用

## 技能文件结构
```

### 报告与 Issue 输出规范章节模板

```markdown
## 报告与 Issue 输出规范

> **遵循统一规范**: 详见 `templates/issue_workflow_spec.md`

### 目录结构

```
reports/
└── {command_name}/
    ├── {repo}_{report_type}_report_{timestamp}.md
    ├── issues/
    │   ├── {repo}_{issue_type}_issue_{timestamp}.md  # 高优先级
    │   ├── {repo}_{issue_type}_issue_{timestamp}.md  # 中优先级
    │   └── {repo}_{issue_type}_issue_{timestamp}.md  # 低优先级
    └── his/
```

### Issue 自动生成规则

**触发时机**: 扫描完成后，发现问题

**核心规则**: **所有问题都生成 Issue 文件，按优先级排序**

| 问题严重程度 | Issue 类型 | 自动生成 | 排序位置 |
|:---:|:---:|:---:|:---:|
| 🔴 严重/阻塞 | Bug-Report | ✅ 自动生成 | 前 1-N |
| 🟠 失败/中等 | Bug-Report | ✅ 自动生成 | 中间 |
| 🟡 警告/轻微 | Documentation | ✅ 自动生成 | 后面 |
```

---

## Step 3：更新统一模板

### 3.1 更新 unified_report_template.md

**位置**：`.opencode/skills/templates/unified_report_template.md`

**更新内容**：在「各 Skill 特殊字段区域」表格添加新 Skill

```markdown
| Skill | 特殊字段名称 | 特殊内容 |
|-------|-------------|---------|
| **{skill_name}** | {特殊字段1} | {内容1} |
| **{skill_name}** | {特殊字段2} | {内容2} |
```

### 3.2 更新 issue_workflow_spec.md

**位置**：`.opencode/skills/templates/issue_workflow_spec.md`

**更新内容**：

1. **目录结构**：添加 `{command_name}/` 目录
2. **扫描类型映射**：添加新扫描类型行
3. **Issue 创建触发点**：添加 `3.X {skill_name}` 章节

```markdown
| 扫描 Command | scan_type | issue_type | Issue 模板 | 自动生成 |
|-------------|-----------|------------|-----------|---------|
| {skill_name} | {scan_type} | {issue_type} | {template} | ✅ **所有问题** |

### 3.X {skill_name}

**触发时机**: 扫描完成后，发现问题

**Issue 类型**: 根据问题严重程度选择

**自动生成规则**: ✅ **所有问题自动生成 Issue，按优先级排序**

| 问题严重程度 | Issue 类型 | 自动生成 |
|:---:|:---:|:---:|
| 🔴 严重/阻塞 | Bug-Report | ✅ 自动生成 |
| 🟠 失败/中等 | Bug-Report | ✅ 自动生成 |
| 🟡 警告/轻微 | Documentation | ✅ 自动生成 |
```

---

## Step 4：创建 Command 文件

### Command 文件必需章节

```markdown
---
description: {command_description}
---

执行{技能功能}，目标：$ARGUMENTS

---

## 报告与 Issue 输出规范       ← 必需：引用统一模板

## 执行步骤

### Step N: 生成报告与 Issue 文件  ← 必需：Issue 自动生成步骤

## 完成后确认                  ← 必需：包含 Issue 生成确认项

## 注意事项                    ← 必需：包含 Issue 自动生成说明
```

### 报告与 Issue 输出规范章节模板

```markdown
## 报告与 Issue 输出规范

> **遵循统一规范**: 详见 `templates/issue_workflow_spec.md`

### 目录结构

```
reports/
└── {command_name}/
    ├── {repo}_{report_type}_report_{timestamp}.md
    ├── issues/
    └── his/
```

### Issue 自动生成规则

**触发时机**: 扫描/测试完成后，发现问题

**核心规则**: **所有问题都生成 Issue 文件，按优先级排序**

| 问题严重程度 | Issue 类型 | 自动生成 | 排序位置 |
|:---:|:---:|:---:|:---:|
| 🔴 严重/阻塞 | Bug-Report | ✅ 自动生成 | 前 1-N |
| 🟠 失败/中等 | Bug-Report | ✅ 自动生成 | 中间 |
| 🟡 警告/轻微 | Documentation | ✅ 自动生成 | 后面 |
```

### 生成报告与 Issue 文件步骤模板

```markdown
### Step N: 生成报告与 Issue 文件

> **遵循统一规范**: 详见 `templates/issue_workflow_spec.md`

```bash
timestamp=$(date +"%Y%m%d_%H%M%S")

# 创建报告目录
mkdir -p reports/{command_name}/issues

# 报告路径
report_file="reports/{command_name}/{repo}_{report_type}_report_${timestamp}.md"

# 使用统一模板生成报告
# 模板路径: templates/unified_report_template.md

# Issue 文件命名（按优先级排序）
# 高优先级 Issue
high_priority_issue="reports/{command_name}/issues/{repo}_{issue_type}_high_{timestamp}.md"

# 中优先级 Issue  
medium_priority_issue="reports/{command_name}/issues/{repo}_{issue_type}_medium_{timestamp}.md"

# 低优先级 Issue
low_priority_issue="reports/{command_name}/issues/{repo}_{issue_type}_low_{timestamp}.md"

# 调用 gitcode-issue-creator Skill 生成 Issue
# Issue 标题格式：[Bug-Report/Documentation]: [AI 识别] {repo} {问题简述}

# 输出 Issue 创建提示
echo "扫描发现 {total} 个问题，已生成 Issue 文件（按优先级排序）："
echo ""
echo "=== 高优先级 Issue ==="
# 高优先级问题列表
echo ""
echo "=== 中优先级 Issue ==="
# 中优先级问题列表
echo ""
echo "=== 低优先级 Issue ==="
# 低优先级问题列表
echo ""
echo "是否需要提交 Issue？"
echo "1. 全部提交 - API 直接提交所有 Issue"
echo "2. 选择提交 - 选择部分 Issue 提交"
echo "3. 手动提交 - 我会自行复制内容提交"
echo "4. 暂不提交 - 仅保留 Issue 文件"
```
```

---

## Step 5：同步更新根目录文档

### 5.1 更新 AGENTS.md

**位置**：`AGENTS.md` 文件

**必须更新的内容**：

1. **skills 列表**（文件顶部）

```yaml
skills:
  - repo-docs-scan
  - op-doc-completeness
  - cmake-scan
  - ut-analysis-guide
  - ut-test-report
  - examples-analysis-guide
  - examples-test-report        # 新增
  - {new_skill_name}            # 新增
  - gitcode-issue-creator
  - link-checker
  - skill-creator
```

2. **扫描类型表格**（约第 75 行）

```markdown
| **{技能名称}** | `/{skill_name}` | `reports/{command_name}/{repo}_{report_type}_report_{timestamp}.md` | {功能说明} |
```

3. **工作流程**（约第 87 行）

```markdown
    ├── {技能名称} → 调用 {skill_name} Skill
```

4. **调用规则表格**（约第 136 行）

```markdown
| {技能名称} | `/{skill_name} {repo}` | `reports/{command_name}/` |
```

5. **快速使用章节**（约第 241 行）

```markdown
# {技能名称}
/{skill_name} {repo}
/{skill_name} {repo} {参数示例}
```

### 5.2 更新 README.md

**位置**：`README.md` 文件

**必须更新的内容**：

1. **目录结构**（约第 17 行）

```markdown
│   ├── {new_skill_name}/           # 新增
```

2. **快速使用章节**（添加新章节）

```markdown
### X. {技能名称}

{功能说明}：

```opencode
/{skill_name} {repo_type}
/{skill_name} {repo_type} {参数示例}
```

**{关键内容}**：
- {内容1}
- {内容2}

**输出报告**：`reports/{command_name}/{repo}_{report_type}_report_{timestamp}.md`

> **注意**：报告生成后自动创建 Issue 文件，所有问题按优先级排序生成
```

3. **技能模块表格**（约第 163 行）

```markdown
| `{skill_name}` | {功能} | {详细说明} |
```

4. **更新日志**（文件末尾）

```markdown
- **{日期}**: 新增 `{skill_name}` 技能和 `/{skill_name}` 命令，支持{功能说明}
```

---

## Step 6：验证完成

### 完成确认清单

| 序号 | 检查项 | 必须 |
|:---:|--------|:---:|
| 1 | 已创建 `.opencode/skills/{skill_name}/SKILL.md` | ✅ |
| 2 | 已添加「报告与 Issue 输出规范」章节 | ✅ |
| 3 | 已添加「Issue 自动生成规则」章节 | ✅ |
| 4 | 已更新 `templates/unified_report_template.md` | ✅ |
| 5 | 已更新 `templates/issue_workflow_spec.md` | ✅ |
| 6 | 已创建 `.opencode/commands/{skill_name}.md` | ✅ |
| 7 | 已更新 `AGENTS.md` skills 列表 | ✅ |
| 8 | 已更新 `AGENTS.md` 扫描类型表格 | ✅ |
| 9 | 已更新 `AGENTS.md` 快速使用 | ✅ |
| 10 | 已更新 `README.md` 目录结构 | ✅ |
| 11 | 已更新 `README.md` 快速使用章节 | ✅ |
| 12 | 已更新 `README.md` 技能表格 | ✅ |

### 验证命令

```bash
# 验证 Skill 目录
ls -la .opencode/skills/{skill_name}/

# 验证 Command 文件
ls -la .opencode/commands/{skill_name}.md

# 验证统一模板更新
grep "{skill_name}" .opencode/skills/templates/unified_report_template.md
grep "{skill_name}" .opencode/skills/templates/issue_workflow_spec.md

# 验证根目录文档更新
grep "{skill_name}" AGENTS.md
grep "{skill_name}" README.md
```

---

## 模板文件

详见 `templates/` 目录：
- `skill_template.md` - SKILL.md 文件模板（已更新）
- `command_template.md` - 命令文件模板（已更新）

---

## 快速使用

当用户请求创建 skill 时，按以下顺序执行：

1. **收集信息**：询问 skill_name、skill_description、功能说明
2. **创建目录**：执行目录创建命令
3. **编写 SKILL.md**：使用模板生成文件，包含统一规范引用
4. **更新统一模板**：更新 unified_report_template.md 和 issue_workflow_spec.md
5. **创建 Command**：创建命令文件，包含 Issue 自动生成步骤
6. **同步更新文档**：更新 AGENTS.md 和 README.md 所有相关位置
7. **验证完成**：输出完成确认清单

---

## 技能文件结构

```
.opencode/skills/skill-creator/
├── SKILL.md                        # 本文件
└── templates/
    ├── skill_template.md           # SKILL.md 模板
    └── command_template.md         # 命令文件模板

.opencode/skills/templates/         # 统一模板目录
├── unified_report_template.md      # 统一报告模板
└── issue_workflow_spec.md          # Issue 创建流程规范
```