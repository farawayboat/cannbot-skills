---
name: {skill_name}
description: {skill_description}。用于{具体用途}。当用户{触发条件}时使用。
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

```bash
{命令示例}
```

### Step 2: {步骤名称}

{步骤说明}

### Step 3: {步骤名称}

{步骤说明}

---

## 输出规范

### 报告路径

```
reports/{report_path_template}.md
```

### 报告结构

```markdown
# {report_title}

{report_structure_description}

## {section1}

{section1_content}

## {section2}

{section2_content}
```

---

## 模板变量说明（如有模板）

| 变量名 | 说明 | 示例值 |
|-------|------|-------|
| `{var1}` | {说明} | {示例} |
| `{var2}` | {说明} | {示例} |

---

## 快速使用

```opencode
/{skill_name} {参数示例}
/{skill_name} {repo_type}
```

---

## 技能文件结构

```
.opencode/skills/{skill_name}/
├── SKILL.md                    # 技能描述与流程
└── templates/                  # 模板目录（可选）
    └── {template_name}.md      # 模板文件
```

---

## 模板使用说明

1. 将 `{skill_name}` 替换为实际技能名称（小写字母+连字符）
2. 将 `{skill_description}` 替换为简洁的功能描述
3. 根据实际需求填充各章节内容
4. 如有模板文件，在 templates/ 目录创建并添加变量说明