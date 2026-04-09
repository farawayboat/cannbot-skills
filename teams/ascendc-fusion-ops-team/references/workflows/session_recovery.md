# 历史会话与上下文恢复

### 会话日志

每次会话结束时，Stop hook 自动将对话转录保存为 Markdown：`logs/session_{YYYYMMDD}_{HHMMSS}_{session_id}.md`

**常用命令**：

```bash
# 查看最近 20 个会话
ls -lt logs/session_*.md | head -20

# 搜索涉及某个算子的会话
grep -l "leaky_relu" logs/session_*.md

# 搜索包含特定错误的会话
grep -rl "compile error\|编译报错" logs/session_*.md

# 按日期范围搜索
ls logs/session_20260227_*.md
```

### Hook 恢复机制

| 时机 | Hook | 动作 |
|------|------|------|
| **SessionStart** | `restore_state.py` | 从 `.state/` 恢复 MEMORY.md + settings |
| **SessionStart** | `cat critical-rules.md` | 注入 8 条关键规则 |
| **PostToolUse** | `periodic_save.py` | 每 5 分钟同步 MEMORY.md + settings；每次追加 execution_trace.jsonl |
| **PreCompact** | `pre_compact.py` | 压缩前保存上下文提醒 + git diff 快照 |
| **PreCompact** | `cat critical-rules.md` | 压缩前再次注入关键规则 |
| **PreToolUse** | `procedure_guard.py` | 拦截危险 Bash 命令，输出 stderr 提醒 |
| **Stop** | `save_session.py` | 保存持久状态 + 对话转录为 Markdown |

### 恢复上一次工作的上下文

```bash
# 查看某算子当前有哪些产物（推断进度）
ls output/<op_name>/

# 查看最近一次涉及该算子的会话日志
grep -l "<op_name>" logs/session_*.md | tail -1 | xargs cat
```

### 恢复 design_mode

上下文压缩后，`design_mode` 变量可能丢失。恢复方法：
1. Read `config.yaml`，读取 `context.length` 字段
2. `context.length <= 200000` → `design_mode = "delegated"`（设计由子 agent 完成）；`> 200000` 或字段缺失 → `design_mode = "inline"`（MasterAgent 直接设计）
3. 若用户在压缩前声明过覆盖值（如"用 inline 模式"），优先尊重用户声明；不确定时告知用户当前推断值并请确认

### 执行事件流（Layer 1 自动记录）

每次 PostToolUse 自动追加一条 JSONL 事件到 `.state/sessions/{session_id}/execution_trace.jsonl`。

```bash
# 查看最近会话的事件流
cat .state/sessions/$(ls -t .state/sessions/ | head -1)/execution_trace.jsonl | python3 -m json.tool

# 搜索编译错误事件
grep '"error_sig"' .state/sessions/*/execution_trace.jsonl | grep -v null

# 统计某会话的工具使用分布
python3 -c "
import json; from collections import Counter
events = [json.loads(l) for l in open('.state/sessions/SESSION_ID/execution_trace.jsonl')]
print(f'Total: {len(events)}')
print(f'Errors: {sum(1 for e in events if e.get(\"error_sig\"))}')
print(f'Tools: {dict(Counter(e[\"tool\"] for e in events))}')
"
```

