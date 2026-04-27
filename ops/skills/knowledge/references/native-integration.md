# Native Integration — 与 Claude Code / OpenCode 原生机制对接

> 状态：骨架。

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

## 9. 双工具兼容路线图（P1）

**P0 骨架阶段不实现，仅声明设计方向**。本文档当前内容以 Claude Code 为主；P1 PR 会做以下重构：

### 9.1 引入适配器层

```
scripts/{archive,retrieve,feedback,refine,promote,event_ingest}.py   ← 工具无关
                          ▲
                          │ 依赖
                          │
        schemas/unified_event.schema.json (UES)                       ← 统一契约
                          ▲
              ┌───────────┴───────────┐
              │                       │
    adapters/claude_code/    adapters/opencode/                       ← 工具差异隔离
    · transcript_reader.py   · transcript_reader.py
    · hooks/*.sh             · hooks/*.sh
    · settings_template      · opencode_template
```

业务脚本不直接读 `~/.claude/projects/`，统一调适配器接口。

### 9.2 适配器接口契约

每个 adapter 必须提供：

```python
def stream_events(session_id: str) -> Iterator[UnifiedEvent]: ...
def list_sessions(since: datetime, cwd: Path) -> list[str]: ...
```

每个 hook 脚本只负责把工具原生 payload 翻译成 UES JSON，调统一入口 `event_ingest.py`。

### 9.3 工具识别

`event_ingest.py` 自动识别 `tool_origin`（基于环境变量或路径探测），UES 事件强制带此字段。

### 9.4 能力分级（Tier）矩阵

| 能力 | Claude Code | OpenCode |
|---|---|---|
| B 路径（Agent 自采） | Tier 1 | Tier 1 |
| A 路径 SessionEnd 归档 | Tier 1 | Tier 1（用 session.idle） |
| A 路径 PostToolUse 实时捕获 | Tier 1 | Tier 2（hook 粒度限制） |
| L3 referenced 自动检测 | Tier 1 | Tier 2 |
| otel token 统计 | Tier 1 | Tier 3（需自己埋点） |
| CLAUDE.md @import P0 注入 | Tier 1 | Tier 2（@import 支持需验证） |

KPI 计算必须容忍 Tier 2/3 字段缺失（如 OpenCode 用户的 token 字段为 null 不算异常）。

### 9.5 跨工具一致性监控

新增 KPI：**跨工具一致率** = 同类失败在不同 `tool_origin` 下根因分类一致比例。< 70% 时不触发 refine（先修 adapter 漂移）。

### 9.6 OpenCode 现状（参考）

| 维度 | 现状 |
|---|---|
| 规则文件 | OpenCode 同时读 `AGENTS.md` 与 `CLAUDE.md` → 一份 P0 配置双吃 |
| Session 存储 | `~/.local/share/opencode/storage/session/<id>/` |
| Hook 系统 | hooks + plugin TS API，事件粒度不如 Claude Code 细 |
| 短期策略 | OpenCode 用户先靠 B 路径 + 粗粒度 A 路径 |
| 长期策略 | P1 实现 transcript_reader + hooks，逐步对齐 Tier 1 |

## 10. 待补

- 各 hook 脚本的具体实现
- otel 字段映射到 feedback_event 的细则
- OpenCode 适配器的接口签名（P1 PR 落地）
- UES schema 的最终字段集（P1 PR 落地）
