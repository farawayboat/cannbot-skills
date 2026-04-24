---
description: {command_description}
---

执行{技能功能}，目标：$ARGUMENTS

{默认行为说明}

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

**触发时机**: 扫描/测试完成后，发现问题

**核心规则**: **所有问题都生成 Issue 文件，按优先级排序**

| 问题严重程度 | Issue 类型 | 自动生成 | 排序位置 |
|:---:|:---:|:---:|:---:|
| 🔴 严重/阻塞 | Bug-Report | ✅ 自动生成 | 前 1-N |
| 🟠 失败/中等 | Bug-Report | ✅ 自动生成 | 中间 |
| 🟡 警告/轻微 | Documentation | ✅ 自动生成 | 后面 |

---

## 执行步骤

### Step 1: {步骤名称}

```bash
{命令示例}
```

### Step 2: {步骤名称}

{步骤说明}

```bash
{命令示例}
```

### Step 3: {步骤名称}

{步骤说明}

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
high_issue="reports/{command_name}/issues/{repo}_{issue_type}_high_${timestamp}.md"

# 中优先级 Issue
medium_issue="reports/{command_name}/issues/{repo}_{issue_type}_medium_${timestamp}.md"

# 低优先级 Issue
low_issue="reports/{command_name}/issues/{repo}_{issue_type}_low_${timestamp}.md"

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

---

## 完成后确认

- [ ] {确认项1}
- [ ] {确认项2}
- [ ] 已生成报告文件
- [ ] 已输出统计摘要
- [ ] 已生成 Issue 文件（所有问题按优先级排序）
- [ ] 已遵循统一规范 `templates/issue_workflow_spec.md`

---

## 示例用法

- `/{skill_name} {example1}` - {说明1}
- `/{skill_name} {example2}` - {说明2}

---

## 输出报告路径

`reports/{command_name}/{repo}_{report_type}_report_{timestamp}.md`

---

## 注意事项

1. **必须先 source 环境变量**（如有）
2. **报告生成后自动创建 Issue 文件**，所有问题按优先级排序生成
3. **Issue 文件按优先级命名**：`_high_`、`_medium_`、`_low_`
4. **遵循统一规范**：详见 `templates/issue_workflow_spec.md`

---

## 模板使用说明

1. 将 `{skill_name}` 替换为实际技能名称
2. 将 `{command_description}` 替换为简洁描述（英文）
3. 将 `{技能功能}` 替换为功能描述（中文）
4. **必须添加**「报告与 Issue 输出规范」章节
5. **必须添加**「生成报告与 Issue 文件」步骤
6. 创建完成后，**必须同步更新**：
   - `templates/unified_report_template.md`
   - `templates/issue_workflow_spec.md`
   - `AGENTS.md`
   - `README.md`