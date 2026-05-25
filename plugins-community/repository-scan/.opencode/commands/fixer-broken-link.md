---
description: 扫描并修复 Markdown 断链，创建修复 PR
---

执行 Markdown 断链扫描与修复，目标：$ARGUMENTS

---

## 报告与 Issue 输出规范

> **遵循统一规范**: 详见 `templates/issue_workflow_spec.md`

### 目录结构

```
reports/
└── broken-link-fixer/
    ├── {repo}_broken_link_report_{timestamp}.md     # 断链扫描报告
    ├── {repo}_broken_link_fix_report_{timestamp}.md # 修复报告
    └── issues/
        ├── {repo}_broken_link_high_{timestamp}.md
        ├── {repo}_broken_link_medium_{timestamp}.md
        └── {repo}_broken_link_low_{timestamp}.md
```

## 执行步骤

### Step 1: 仓库检测与准备

```bash
# 检测仓库路径（使用 repo_detector）
python .opencode/scripts/repo_detector.py --repo $ARGUMENTS

# 更新到 master 分支
git checkout master && git pull origin master
```

### Step 2: 断链扫描

```bash
# 扫描断链（仅报告）
python .opencode/skills/fixer-broken-link/scripts/scan_links.py \
  --repo $ARGUMENTS \
  --scope readme
```

### Step 3: 断链分析与分类

分类断链类型：
| 类型 | 可自动修复 | 修复策略 |
|------|:---:|---------|
| 路径错误 | ✅ | 修正路径 |
| 链接换行 | ✅ | 合并单行 |
| 文件不存在 | ❌ | 删除链接，标注待补充 |
| 外部链接失效 | ❌ | 跳过 |

### Step 4: 自动修复（可选）

```bash
# 自动修复断链
python .opencode/skills/fixer-broken-link/scripts/scan_links.py \
  --repo $ARGUMENTS \
  --fix
```

### Step 5: 创建 PR（可选）

```bash
# 修复并创建 PR
python .opencode/skills/fixer-broken-link/scripts/scan_links.py \
  --repo $ARGUMENTS \
  --fix \
  --create-pr \
  --pr-title "fix: 修复 README 断链问题"
```

### Step 6: 生成报告与 Issue 文件

```bash
timestamp=$(date +"%Y%m%d_%H%M%S")

# 创建报告目录
mkdir -p reports/broken-link-fixer/issues

# 报告路径
report_file="reports/broken-link-fixer/{repo}_broken_link_report_${timestamp}.md"

# 输出断链统计
echo "扫描发现 {total} 个断链："
echo "  可自动修复: {fixable}"
echo "  需人工处理: {manual}"
```

## 完成后确认

- [ ] 断链扫描完成
- [ ] 报告文件已生成
- [ ] 自动修复完成（如有）
- [ ] PR 已创建（如有）

## 注意事项

1. 扫描范围默认为 README.md，可通过 `--scope all` 扫描全部 Markdown 文件

2. 自动修复仅处理可修复的断链，需人工处理的断链会在报告中标注

3. 创建 PR 需要先配置 git credential store