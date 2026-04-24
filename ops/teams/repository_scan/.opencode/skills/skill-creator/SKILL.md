---
name: skill-creator
description: Skill 创建指导技能。用于指导用户创建新的 OpenCode Skill，包含 SKILL.md 文件结构、templates 目录、AGENTS.md/README.md 更新、commands 创建等完整流程。当用户请求创建 skill、添加新技能、编写 skill 模板时使用。
---

# Skill 创建指导

## 概述

本技能用于指导用户创建新的 OpenCode Skill，提供完整的创建流程和模板，包括：
- SKILL.md 文件结构与内容
- templates 目录与模板文件
- AGENTS.md 和 README.md 更新
- commands 快捷命令创建（可选）

---

## 入口参数

| 参数名 | 含义 | 取值约束 | 初值推断 |
|-------|------|---------|---------|
| skill_name | 技能名称 | 小写字母+连字符，如 `my-skill` | 用户指定 |
| skill_description | 技能描述 | 简洁描述技能功能 | 用户指定 |
| need_command | 是否需要快捷命令 | true/false | 询问用户 |

---

## Skill 创建流程

```
Step 1: 创建目录结构
    │
    ├── 创建 skills/{skill_name}/ 目录
    ├── 创建 templates/ 子目录（可选）
    │
    ▼
Step 2: 编写 SKILL.md
    │
    ├── 定义元信息（name、description）
    ├── 编写概述与入口参数
    ├── 编写执行流程
    ├── 编写输出规范
    ├── 添加模板变量说明
    │
    ▼
Step 3: 创建模板文件（可选）
    │
    ├── 在 templates/ 目录创建模板
    ├── 定义模板变量
    │
    ▼
Step 4: 更新配置文件
    │
    ├── 更新 AGENTS.md（skills 列表）
    ├── 更新 README.md（目录结构、快速使用）
    │
    ▼
Step 5: 询问是否创建 commands
    │
    ├── 用户确认 → 创建 commands/{skill_name}.md
    ├── 用户拒绝 → 仅保留 Skill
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
└── templates/                  # 可选：模板文件目录
    └── {template_name}.md      # 模板文件（如报告模板）
```

### 创建命令

```bash
# 创建基础目录
mkdir -p .opencode/skills/{skill_name}

# 如需模板，创建 templates 子目录
mkdir -p .opencode/skills/{skill_name}/templates
```

---

## Step 2：编写 SKILL.md

### SKILL.md 文件结构

```markdown
---
name: {skill_name}
description: {skill_description}。{触发场景说明}。当用户{触发条件}时使用。
---

# {技能标题}

## 概述

本技能用于{功能说明}，帮助：
- {能力1}
- {能力2}
- {能力3}

---

## 入口参数

| 参数名 | 含义 | 取值约束 | 初值推断 |
|-------|------|---------|---------|
| {param1} | {含义} | {约束} | {默认值} |
| {param2} | {含义} | {约束} | {默认值} |

---

## 执行流程

### Step 1: {步骤名称}

{步骤说明}

### Step 2: {步骤名称}

{步骤说明}

...

---

## 输出规范

### 报告路径

{报告存放路径规则}

### 报告结构

{报告结构说明}

---

## 快速使用

```opencode
/{skill_name} {参数示例}
```

---

## 技能文件结构

```
.opencode/skills/{skill_name}/
├── SKILL.md
└── templates/
    └── {template_name}.md
```
```

### 元信息字段说明

| 字段 | 说明 | 示例 |
|------|------|------|
| `name` | 技能名称，小写字母+连字符 | `repo-docs-scan` |
| `description` | 技能描述 + 触发场景 + 使用时机 | `文档质量扫描技能。当用户需要评估文档质量时使用。` |

### 触发场景描述模板

```
{功能描述}。用于{具体用途}。当用户{触发条件}时使用。
```

示例：
- `CMake 配置问题扫描技能。用于扫描 CMakeLists.txt 文件。当用户询问 CMake 构建错误时使用。`
- `仓库文档质量扫描技能。用于扫描文档正确性、易理解性、规范性。当用户需要仓库文档质量评估时使用。`

---

## Step 3：创建模板文件（可选）

### 模板文件命名

```
templates/{purpose}_template.md
```

示例：
- `templates/scan_report_template.md` - 扫描报告模板
- `templates/ut_test_report_template.md` - UT 测试报告模板

### 模板变量定义

使用 `{variable_name}` 格式定义变量：

```markdown
# {repo_type} 仓库扫描报告

**扫描日期**: {date}
**仓库**: {repo_type}

## 扫描统计

| 类别 | 扫描项数 | 通过项数 | 问题项数 |
|------|:-------:|:-------:|:-------:|
{category_rows}
```

### 模板变量说明表

在 SKILL.md 中添加变量说明：

```markdown
## 模板变量说明

| 变量名 | 说明 | 示例值 |
|-------|------|-------|
| `{repo_type}` | 仓库类型 | ops-cv |
| `{date}` | 扫描日期 | 2026-04-27 |
| `{category_rows}` | 分类统计行 | 表格行内容 |
```

---

## Step 4：更新配置文件

### 4.1 更新 AGENTS.md

**位置**：`AGENTS.md` 文件顶部 `skills:` 列表

**更新内容**：添加新技能名称

```yaml
skills:
  - repo-docs-scan
  - op-doc-completeness
  - cmake-scan
  - ut-analysis-guide
  - ut-test-report
  - {new_skill_name}        # 新增
  - examples-analysis-guide
  - gitcode-issue-creator
  - link-checker
```

### 4.2 更新 README.md

**需要更新的位置**：

1. **目录结构**（约第 17-25 行）

```markdown
└── .opencode/
    ├── skills/
    │   ├── repo-docs-scan/
    │   ├── {new_skill_name}/           # 新增
    │   └── ...
```

2. **快速使用章节**（添加新章节）

```markdown
### X. {技能名称}

{功能说明}：

```opencode
/{skill_name} {repo_type}
```

**{关键内容}**：
- {内容1}
- {内容2}

**输出报告**：`reports/{report_path}.md`
```

3. **更新章节编号**

添加新章节后，需要调整后续章节编号。

---

## Step 5：询问是否创建 commands

### 询问用户

```
技能 {skill_name} 已创建完成。

是否需要为该技能创建快捷命令（/command）？
- 快捷命令允许用户通过 `/skill_name` 直接调用
- 命令文件位于 `.opencode/commands/{skill_name}.md`

请确认是否需要创建 commands：
1. 创建快捷命令（推荐）
2. 仅保留 Skill，不创建命令
```

### commands 创建流程（用户确认后执行）

#### 5.1 创建命令文件

**路径**：`.opencode/commands/{skill_name}.md`

#### 5.2 命令文件结构

```markdown
---
description: {command_description}
---

执行{技能功能}，目标：$ARGUMENTS

{默认行为说明}

---

## 报告格式要求

{报告结构说明}

### 报告结构

```
{结构模板}
```

---

## 执行步骤

### 1. {步骤名称}

```bash
{命令示例}
```

### 2. {步骤名称}

{步骤说明}

---

## 完成后确认

- [ ] {确认项1}
- [ ] {确认项2}
- [ ] {确认项3}

---

## 示例用法

- `/{skill_name} {example1}` - {说明1}
- `/{skill_name} {example2}` - {说明2}

---

## 输出报告路径

`reports/{report_path_template}.md`
```

#### 5.3 命令描述模板

```
{功能描述} for specified repository
```

示例：
- `Scan UT missing for specified repository`
- `Execute full UT test for specified repository`

---

## Step 6：验证完成

### 完成确认清单

| 序号 | 检查项 | 状态 |
|:---:|--------|:----:|
| 1 | 已创建 `.opencode/skills/{skill_name}/` 目录 | ⬜ |
| 2 | 已创建 `SKILL.md` 文件 | ⬜ |
| 3 | 已创建 `templates/` 目录（如需要） | ⬜ |
| 4 | 已创建模板文件（如需要） | ⬜ |
| 5 | 已更新 `AGENTS.md` skills 列表 | ⬜ |
| 6 | 已更新 `README.md` 目录结构 | ⬜ |
| 7 | 已更新 `README.md` 快速使用章节 | ⬜ |
| 8 | 已创建 commands 文件（如用户确认） | ⬜ |

### 验证命令

```bash
# 验证目录结构
ls -la .opencode/skills/{skill_name}/

# 验证配置更新
grep "{skill_name}" AGENTS.md
grep "{skill_name}" README.md

# 验证 commands（如有）
ls -la .opencode/commands/{skill_name}.md
```

---

## 模板文件

详见 `templates/` 目录：
- `skill_template.md` - SKILL.md 文件模板
- `command_template.md` - 命令文件模板

---

## 快速使用

当用户请求创建 skill 时，按以下顺序执行：

1. **收集信息**：询问 skill_name、skill_description
2. **创建目录**：执行目录创建命令
3. **编写 SKILL.md**：使用模板生成文件
4. **更新配置**：更新 AGENTS.md 和 README.md
5. **询问 commands**：确认是否创建快捷命令
6. **验证完成**：输出完成确认清单

---

## 技能文件结构

```
.opencode/skills/skill-creator/
├── SKILL.md                        # 本文件
└── templates/
    ├── skill_template.md           # SKILL.md 模板
    └── command_template.md         # 命令文件模板
```