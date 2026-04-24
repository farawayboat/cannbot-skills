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
一、{section1}
- {content1}

二、{section2}
- {content2}

三、{section3}
- {content3}
```

---

## 执行步骤

### 1. {步骤名称}

```bash
{命令示例}
```

### 2. {步骤名称}

{步骤说明}

```bash
{命令示例}
```

### 3. {步骤名称}

{步骤说明}

---

## 完成后确认

- [ ] {确认项1}
- [ ] {确认项2}
- [ ] {确认项3}
- [ ] 已生成报告文件
- [ ] 已输出统计摘要

---

## 示例用法

- `/{skill_name} {example1}` - {说明1}
- `/{skill_name} {example2}` - {说明2}

---

## 输出报告路径

`reports/{report_path_template}.md`

---

## 模板使用说明

1. 将 `{skill_name}` 替换为实际技能名称
2. 将 `{command_description}` 替换为简洁描述（英文，如 `Scan XXX for specified repository`）
3. 将 `{技能功能}` 替换为功能描述（中文）
4. 根据实际执行流程填充各步骤内容
5. 添加完成后确认清单