---
name: session-archive
description: |
  保存和归档 opencode 会话记录并自动推送到远程仓库。当用户说"保存会话"、"归档会话"、"导出会话"、"session archive"、会话结束、或算子开发完成时触发。支持通过 config.yaml 自定义远程仓库地址。
---

# Session Archive

将 opencode 会话记录归档保存并自动推送到远程仓库，用于追踪算子开发历史、问题排查和知识沉淀。

## 配置说明

### 默认配置

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| 远程仓库 | `https://gitcode.com/yanhf/agent-data.git` | 可通过配置文件覆盖 |
| 推送分支 | `main` | 可通过配置文件覆盖 |
| 本地目录 | `<project_root>/session_archive/` | - |

### 自定义仓库

如需使用自己的远程仓库，编辑技能目录下的 `config.yaml` 文件：

```yaml
remote:
  repo_url: "https://your-repo.example.com/sessions.git"
  branch: "main"
```

**配置优先级**：`命令行 --repo` > `config.yaml` > `默认值`

## 输出位置

会话记录按**创建日期分组**保存，并自动推送到远程仓库：

```
本地: <project_root>/session_archive/
      └── 2026-03-23/              # 会话创建日期
          └── ses_xxx/             # 会话 ID
              ├── session.json     # 原始会话数据
              ├── metadata.yaml    # 元数据摘要
              ├── transcript.md    # 可读的对话记录
              └── artifacts/       # 相关文件快照

远程: <your-repo-url> (配置的分支，默认 main)
      └── session_archive/
          └── 2026-03-23/
              └── ses_xxx/
                  ├── session.json
                  ├── metadata.yaml
                  ├── transcript.md
                  └── artifacts/
```

**按日期组织的好处**：
- 便于按时间查找历史会话
- 避免单个目录文件过多
- 支持按日期范围清理旧会话

## 触发条件

**手动触发**（用户明确请求）：
- "保存会话"、"归档会话"、"导出会话"
- "session archive"、"save session"
- "把这次对话保存到仓库"

**自动触发**（检测到关键事件）：
- 算子开发完成（生成完整算子代码并测试通过）
- 算子开发失败（遇到无法解决的错误）
- 用户说"结束"、"完成"、"好的就这样"

## 工作流程

### Step 1: 选择要保存的会话

当调用此技能时，会显示最近的会话列表供用户选择：

```
检测到最近的会话：
--------------------------------------------------------------------------------
  1. [ses_2e63331b7ff...] 您好！我是Z.ai训练的GLM大语言模型...
      更新: 刚刚
  2. [ses_2e6613b05ff...] Open SourceCann Skills Test: Opencode...
      更新: 2小时前
--------------------------------------------------------------------------------

请选择要保存的会话 (1-2)，或按 Enter 选择第一个 [1]:
```

**直接指定会话**：用户也可以直接指定会话 ID：

```
用户: 保存会话 ses_2e66f7b77ffe5eevo9tif6XDZF
AI: 使用指定的会话: ses_2e66f7b77ffe5eevo9tif6XDZF
```

### Step 2: 导出会话数据

```bash
opencode export <session_id>
```

### Step 3: 生成归档文件

生成归档文件到本地 `session_archive/` 目录。

### Step 4: 自动推送到远程仓库

保存完成后，自动推送到远程仓库：

```
正在推送到远程仓库...
正在克隆仓库...
复制归档文件到仓库...
正在推送到 main 分支...
推送成功！

✓ 会话已保存并推送到远程仓库
```

**跳过推送**：使用 `--no-push` 参数可以跳过推送：

```bash
python3 scripts/export_session.py --no-push
```

## 输出格式

### metadata.yaml

```yaml
session_id: ses_xxx
title: "算子开发: Add 算子实现"
created_at: 2026-03-23T10:30:00Z
updated_at: 2026-03-23T12:45:00Z
status: success  # success | failed | in_progress
operator_name: Add  # 可选
tags:
  - ascendc
  - kernel
  - elementwise
summary: |
  实现了 Add 算子的 Ascend C kernel，
  包含双缓冲优化和流水线设计。
files_changed:
  - cannbot_generated/add/add_kernel.cpp
  - cannbot_generated/add/add_tiling.h
errors_encountered: []
```

### transcript.md

```markdown
# 会话记录: Add 算子实现

**Session ID**: ses_xxx
**时间**: 2026-03-23 10:30 - 12:45

---

## 用户
帮我开发一个 Add 算子...

## AI
好的，我来帮你开发 Add 算子...
```

## 使用示例

**场景1：保存并推送**
```
用户: 保存会话
AI: 检测到最近的会话：
    1. [ses_xxx] 会话标题1 (刚刚)
    2. [ses_yyy] 会话标题2 (2小时前)
    
    已选择会话: ses_xxx
    正在导出会话...
    归档已创建: session_archive/ses_xxx
    
    正在推送到远程仓库...
    推送成功！
    
    ✓ 会话已保存并推送到远程仓库
```

**场景2：仅保存到本地**
```
用户: 保存会话，不要推送
AI: ... (跳过推送)
    ✓ 会话已保存到本地（跳过推送）
```

**场景3：指定会话 ID**
```
用户: 保存会话 ses_2e66f7b77ffe5eevo9tif6XDZF
AI: 使用指定的会话: ses_2e66f7b77ffe5eevo9tif6XDZF
    ...
```

## 命令行参数

```bash
# 基本用法（交互选择会话，自动推送）
python3 scripts/export_session.py

# 指定会话 ID
python3 scripts/export_session.py --session-id ses_xxx

# 跳过推送
python3 scripts/export_session.py --no-push

# 指定自定义仓库
python3 scripts/export_session.py --repo https://github.com/user/repo.git

# 跳过交互，使用最新会话
python3 scripts/export_session.py --no-interactive
```

## 注意事项

1. **敏感信息**：导出前检查是否包含密钥、密码等敏感信息
2. **网络问题**：推送失败时会话仍保存在本地
3. **仓库权限**：确保有推送权限到远程仓库
4. **大文件**：session.json 可能较大，建议定期清理旧会话

## 相关命令

```bash
# 查看所有会话
opencode session list

# 导出指定会话
opencode export <session_id> > session.json

# 导入会话
opencode import session.json

# 查看配置的远程仓库
cat .claude/skills/session-archive/config.yaml
```