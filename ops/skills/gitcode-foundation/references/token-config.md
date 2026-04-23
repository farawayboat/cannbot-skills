# Token 配置

GitCode API Token 的获取优先级和使用方式。

---

## 获取优先级

按以下优先级获取 Token：

1. **用户在请求中直接提供** — 用户明确在消息中给出了 token
2. **环境变量 `GITCODE_TOKEN`** — 从系统环境变量读取
3. **询问用户** — 使用 AskUserQuestion 提示用户输入

---

## 使用方式

Token 通过 `access_token` 查询参数传递给 API：

```bash
curl "https://api.gitcode.com/api/v5/repos/{owner}/{repo}/pulls/{number}?access_token={token}"
```

---

## 注意事项

1. **权限确认**：确保 Token 有对应仓库的读写权限
2. **安全保护**：不在日志中输出 token 明文
3. **过期处理**：遇到 401 错误时，提示用户提供新 token
