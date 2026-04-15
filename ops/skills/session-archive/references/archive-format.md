# 会话归档格式规范

本文档定义了会话归档的文件结构和数据格式。

## 目录结构

```
session_archive/
├── ses_xxx/
│   ├── session.json          # 原始会话数据（opencode export 输出）
│   ├── metadata.yaml         # 元数据摘要
│   ├── transcript.md         # 可读的对话记录
│   └── artifacts/            # 相关文件快照
│       ├── code/
│       ├── configs/
│       └── logs/
```

## 文件说明

### session.json

原始 opencode 会话导出数据，包含：
- `info`: 会话元信息
- `messages`: 消息列表
- `parts`: 消息内容片段

### metadata.yaml

```yaml
session_id: ses_xxx
title: "会话标题"
created_at: 2026-03-23T10:30:00Z
updated_at: 2026-03-23T12:45:00Z
status: success | failed | in_progress
operator_name: Add
tags:
  - ascendc
  - kernel
summary: |
  会话摘要描述
files_changed:
  - path/to/file1
  - path/to/file2
errors_encountered:
  - error_message_1
  - error_message_2
```

### transcript.md

人类可读的对话记录，格式：

```markdown
# 会话记录: 标题

**Session ID**: ses_xxx
**时间**: 2026-03-23 10:30 - 12:45

---

## 用户
问题或请求内容...

## AI
响应内容...

## 用户
后续问题...

## AI
后续响应...
```

## 状态判断规则

| 状态 | 判断条件 |
|------|---------|
| success | 包含"成功"、"完成"、"测试通过"等关键词 |
| failed | 包含"失败"、"错误"、"error"且无成功标记 |
| in_progress | 默认状态，无法确定成功或失败 |

## 敏感信息处理

导出前需要检查并处理以下敏感信息：
- API 密钥、Token
- 密码、凭证
- 内部 IP 地址
- 私有仓库 URL

处理方式：
1. 提示用户确认是否包含敏感信息
2. 提供脱敏选项
3. 记录脱敏日志