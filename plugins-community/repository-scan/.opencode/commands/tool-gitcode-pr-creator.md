---
description: 创建 GitCode Pull Request，支持跨仓库 PR（fork → upstream）
---

执行 GitCode PR 创建，目标：$ARGUMENTS

---

## 报告与 Issue 输出规范

> **遵循统一规范**: 详见 `templates/issue_workflow_spec.md`

### 目录结构

```
reports/
└── gitcode-pr-creator/
    ├── {repo}_pr_creation_{timestamp}.md     # PR 创建记录
    └── issues/
```

## 执行步骤

### Step 1: 检测仓库信息

```bash
# 获取当前分支
git branch --show-current

# 获取 remote 配置
git remote -v
```

### Step 2: 获取 Token

```bash
# 从 git credential store 获取
git credential fill <<EOF
protocol=https
host=gitcode.com
EOF
```

返回的 `password` 字段即为 Token。

### Step 3: 构建 PR 参数

根据用户输入构建 PR 参数：
- `title`: PR 标题（必填）
- `head`: 源分支（自动检测或用户指定）
- `base`: 目标分支（默认 master）
- `fork_path`: fork 仓库路径（跨仓库 PR 时需要）

### Step 4: 调用 GitCode API

```bash
# 使用脚本创建 PR
python .opencode/skills/tool-gitcode-pr-creator/scripts/create_pr.py \
  --title "{title}" \
  --body "{body}" \
  --head "{head}" \
  --base "{base}" \
  --target-repo "{target_repo}"
```

### Step 5: 输出结果

- PR 创建成功 → 输出 PR URL
- PR 创建失败 → 生成 Issue 文件描述问题

## 完成后确认

- [ ] PR 已成功创建
- [ ] PR URL 已输出
- [ ] 记录文件已生成

## 注意事项

1. 需要先配置 git credential store：
   ```bash
   git config --global credential.helper store
   ```
   
2. 首次 push 时输入用户名和 Token

3. Token 权限需包含 `repo` 和 `write_repository`