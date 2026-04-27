# Native Integration — 与 Claude Code / OpenCode 原生机制对接

> 状态：骨架。完整设计见 `cannbot_doc/知识沉淀与反馈.md` §九。

## 1. 复用原则

| 原方案模块 | 用原生机制替换 | 节省 |
|---|---|---|
| P0 必注入通路 | CLAUDE.md + @import 仓库层 anti-patterns | 省一套自建注入器 |
| 上下文预算 | Claude Code 原生 context 自管理 | 省一套压缩逻辑 |
| Session 隔离 | hook payload 自带 session_id | 省一套 ID 生成 |
| token 计费 | otel exporter | 省一套计数 |
| 历史会话挖掘 | 直接扫 `~/.claude/projects/<hash>/*.jsonl` | 出第一批种子数据 |

## 2. Hook 配置示例

`.claude/settings.json`（项目级）或 `~/.claude/settings.json`（用户级）：

```json
{
  "hooks": {
    "SessionEnd": [
      { "command": "ops/skills/knowledge/hooks/on_session_end.sh" }
    ],
    "PostToolUse": [
      {
        "matcher": "Bash",
        "command": "ops/skills/knowledge/hooks/on_post_tool_use.sh"
      }
    ],
    "UserPromptSubmit": [
      { "command": "ops/skills/knowledge/hooks/on_user_prompt_submit.sh" }
    ],
    "Stop": [
      { "command": "ops/skills/knowledge/hooks/on_stop.sh" }
    ]
  }
}
```

## 3. transcript JSONL 关键字段

```
~/.claude/projects/<encoded-cwd>/<session-id>.jsonl
```

常用字段（A 路径解析依据）：
- `type`: `user | assistant | tool_use | tool_result`
- `tool_use_id`, `tool_name`, `tool_input`, `tool_response`
- `tool_response.exit_code`（Bash）
- `message.content`：assistant 文本（用于 L3 引用判断）
- `usage.input_tokens / output_tokens`

## 4. otel 集成

启用：`CLAUDE_CODE_ENABLE_TELEMETRY=1` + OTLP endpoint。

供给 `_stats/` 的字段：token 数、模型版本、工具调用计数、阶段耗时。

## 5. schema 漂移防御

- transcript_harvest.py 解析前探测字段集合 vs 已知版本签名
- 漂移时降级：只取 `type` / `tool_name` / `tool_response.exit_code` / `message.content` 四个最稳定字段
- 漂移事件写本地 `_stats/schema_drift.jsonl`，promote 时合入仓

## 6. OpenCode 兼容

| 维度 | 现状 |
|---|---|
| 规则文件 | OpenCode 同时读 `AGENTS.md` 与 `CLAUDE.md` → 写一份 P0 配置双吃 |
| Session 存储 | `~/.local/share/opencode/storage/session/`，格式不同需适配器 |
| Hook 系统 | 不如 Claude Code 完善，短期不强求采集兼容 |
| 短期策略 | OpenCode 用户先靠 B 路径写 |
| 长期策略 | 补 OpenCode transcript 适配器到 transcript_harvest.py |

## 7. 隐私与脱敏（双重保险）

- **本地层**：transcript_harvest.py 解析时第一次脱敏
- **promote 时**：promote.py 再次扫描 + 公司黑名单过滤
- env vars 含 `*_KEY` / `*_SECRET` / `*_TOKEN` 整行剔除
- 任何脱敏失败 → 拒绝 promote
- 原始未脱敏 transcript 永不入仓

## 8. 历史会话挖掘（P0 启动期）

第一周可批量扫 `~/.claude/projects/<hash>/*.jsonl` 历史会话，出第一批种子失败记录，无需等待新会话产生数据。

## 9. 待补

- 各 hook 脚本的具体实现
- otel 字段映射到 feedback_event 的细则
- OpenCode 适配器的接口签名
