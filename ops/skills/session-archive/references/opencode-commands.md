# OpenCode Session Commands Reference

## 会话管理命令

### 列出会话

```bash
# 表格格式
opencode session list

# JSON 格式
opencode session list --format json

# 限制数量
opencode session list -n 10
```

### 导出会话

```bash
# 导出最新会话
opencode export latest

# 导出指定会话
opencode export ses_xxx

# 保存到文件
opencode export ses_xxx > session.json
```

### 导入会话

```bash
# 从文件导入
opencode import session.json

# 从 URL 导入
opencode import https://example.com/session.json
```

### 删除会话

```bash
opencode session delete ses_xxx
```

## 会话 JSON 结构

```json
{
  "info": {
    "id": "ses_xxx",
    "title": "Session Title",
    "created": 1234567890000,
    "updated": 1234567900000,
    "projectId": "xxx",
    "directory": "/path/to/project"
  },
  "messages": [
    {
      "id": "msg_xxx",
      "role": "user",
      "content": "用户输入",
      "time": 1234567890000
    },
    {
      "id": "msg_yyy",
      "role": "assistant",
      "content": "AI响应",
      "toolCalls": [...],
      "time": 1234567891000
    }
  ],
  "parts": [...]
}
```

## 获取当前会话 ID

```bash
# 方法1: 从日志获取
cat ~/.local/share/opencode/log/*.log | grep -i "sessionID" | tail -1

# 方法2: 从会话列表获取最新
opencode session list --format json -n 1 | jq -r '.[0].id'

# 方法3: 在会话中查看状态栏（如果有 UI）
```

## 常用组合

```bash
# 导出最新会话并带时间戳
opencode export latest > session_$(date +%Y%m%d_%H%M%S).json

# 批量导出最近5个会话
for id in $(opencode session list --format json | jq -r '.[].id' | head -5); do
  opencode export "$id" > "session_${id}.json"
done

# 搜索特定标题的会话
opencode session list --format json | jq '.[] | select(.title | contains("Add"))'
```