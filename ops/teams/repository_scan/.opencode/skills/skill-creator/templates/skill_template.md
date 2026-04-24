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

## 报告与 Issue 输出规范

> **遵循统一规范**: 详见 `templates/issue_workflow_spec.md`

### 目录结构

```
reports/
└── {command_name}/
    ├── {repo}_{report_type}_report_{timestamp}.md
    ├── issues/
    │   ├── {repo}_{issue_type}_high_{timestamp}.md  # 高优先级
    │   ├── {repo}_{issue_type}_medium_{timestamp}.md # 中优先级
    │   └── {repo}_{issue_type}_low_{timestamp}.md   # 低优先级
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
| 🟢 信息 | Documentation | ✅ 自动生成 | 最后 |

### Issue 文件命名规范

```
reports/{command_name}/issues/{repo}_{issue_type}_{priority}_{timestamp}.md
```

**优先级标识**：
- `_high_` - 高优先级（严重/阻塞）
- `_medium_` - 中优先级（失败/中等）
- `_low_` - 低优先级（警告/轻微）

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

.opencode/skills/templates/     # 统一模板目录（推荐）
├── unified_report_template.md  # 统一报告模板
└── issue_workflow_spec.md      # Issue 创建流程规范
```

---

## 模板使用说明

1. 将 `{skill_name}` 替换为实际技能名称（小写字母+连字符）
2. 将 `{skill_description}` 替换为简洁的功能描述
3. 根据实际需求填充各章节内容
4. **必须添加**「报告与 Issue 输出规范」章节，引用统一模板
5. **必须定义** Issue 自动生成规则（所有问题生成，按优先级排序）
6. 创建完成后，**必须同步更新**：
   - `templates/unified_report_template.md`（添加特殊字段）
   - `templates/issue_workflow_spec.md`（添加扫描类型）
   - `commands/{skill_name}.md`（创建 Command）
   - `AGENTS.md`（skills 列表 + 扫描类型表格）
   - `README.md`（目录结构 + 快速使用）