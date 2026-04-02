# Claude Code Hook Interface Documentation

**Date**: March 2, 2026
**Source**: Analysis of `.claude/hooks/` implementations in ascendc-agent project
**Status**: Verified against 5 working hooks + settings.json configuration

---

<!-- @keywords: Claude Code hooks, 生命周期, session, PreToolUse, PostToolUse, SessionStart, PreCompact, Stop, stdin, 脚本 -->
## Overview

Claude Code hooks are scripts that execute at specific lifecycle points in a conversation session. They receive metadata about the session and/or tool invocation via JSON on stdin and can perform actions like logging, validation, state management, or execution blocking.

---

<!-- @keywords: hook类型, timing, stdin数据, blocking, exit code, 拦截, 生命周期事件 -->
## Hook Types & Timing

| Hook | Timing | stdin Data | Can Block? | Use Case |
|------|--------|-----------|-----------|----------|
| **SessionStart** | Session begins | `session_id` | No | Restore state |
| **PreToolUse** | Before tool executes | `tool_input` | Yes (exit 2) | Validate/gate tool calls |
| **PostToolUse** | After tool completes | `session_id` only | No | Periodic cleanup |
| **PreCompact** | Before context compression | `session_id` | No | Save state snapshot |
| **Stop** | Session ends | `session_id`, `transcript_path` | No | Process full transcript |

---

<!-- @keywords: PreToolUse, 工具拦截, 验证, blocking, exit 2, tool_input, matcher, Bash, Read, Edit, Write -->
## 1. PreToolUse Hook

**Execution**: Before a tool runs. Can inspect inputs and block execution.

**stdin JSON**:
```json
{
  "tool_input": {
    // Parameters vary by tool
    // All tool input parameters are included
  }
}
```

**For Bash tool** (observed in `procedure_guard.py`):
```json
{
  "tool_input": {
    "command": "bash build.sh --pkg --soc=ascend950 -j16",
    "description": "Build operator package",
    "timeout": 120000,
    "run_in_background": false
  }
}
```

**For Read tool** (inferred):
```json
{
  "tool_input": {
    "file_path": "/path/to/file",
    "offset": null,
    "limit": null
  }
}
```

**For Edit tool** (inferred):
```json
{
  "tool_input": {
    "file_path": "/path/to/file",
    "old_string": "...",
    "new_string": "..."
  }
}
```

**Capabilities**:
- Access to all input parameters before execution
- Can validate inputs
- Can print warnings to stderr
- **Can block execution** by exiting with code 2

**Example** (tracking Read() calls):
```python
#!/usr/bin/env python3
import json, sys
from pathlib import Path

try:
    hook_data = json.loads(sys.stdin.read() or "{}")
except:
    hook_data = {}

tool_input = hook_data.get("tool_input", {})
file_path = tool_input.get("file_path")

if file_path:
    # Log file access
    log = Path("/tmp/read_access.log")
    log.append(f"{file_path}\n")
    print(f"Reading {file_path}", file=sys.stderr)

sys.exit(0)  # Approve execution
# sys.exit(2)  # Would block execution
```

**Registration** in `.claude/settings.json`:
```json
"PreToolUse": [
  {
    "matcher": "Read",  // Only triggers for Read tool
    "hooks": [
      {
        "type": "command",
        "command": "python3 $CLAUDE_PROJECT_DIR/.claude/hooks/track_reads.py",
        "timeout": 5000
      }
    ]
  }
]
```

---

<!-- @keywords: PostToolUse, 频率控制, throttle, session_id, 非阻塞, 周期性保存, 无法过滤工具 -->
## 2. PostToolUse Hook

**Execution**: After a tool completes. Receives minimal data for frequency-based actions.

**stdin JSON**:
```json
{
  "session_id": "abc123def456-uuid"
}
```

**Limitations**:
- **Cannot see which tool was called** (tool_name not provided)
- **Cannot see tool_input** (parameters not provided)
- **Cannot see tool_result** (output not provided)
- **Cannot filter by tool type** (matcher is ignored, always triggers for all tools)

**Design**: Intended for frequency-based (time-throttled) actions, not content-based logic.

**Example** (observed in `periodic_save.py`):
```python
#!/usr/bin/env python3
import json, sys, time
from pathlib import Path

try:
    hook_data = json.loads(sys.stdin.read() or "{}")
except:
    hook_data = {}

session_id = hook_data.get("session_id", "unknown")

# Throttle: only run every 5 minutes
throttle_file = Path(f"/tmp/throttle_{session_id}")
if throttle_file.exists() and (time.time() - throttle_file.stat().st_mtime) < 300:
    sys.exit(0)

# Time to save
save_memory()  # Generic operation, not based on tool content
throttle_file.touch()
print("Saved state", file=sys.stderr)
sys.exit(0)
```

**Registration** in `.claude/settings.json`:
```json
"PostToolUse": [
  {
    "matcher": "",  // Matches ALL tools (matcher is ignored for PostToolUse)
    "hooks": [
      {
        "type": "command",
        "command": "python3 $CLAUDE_PROJECT_DIR/.claude/hooks/periodic_save.py",
        "timeout": 5000
      }
    ]
  }
]
```

---

<!-- @keywords: SessionStart, 会话开始, 状态恢复, restore_state, MEMORY.md, session_id -->
## 3. SessionStart Hook

**Execution**: Once at session start.

**stdin JSON**:
```json
{
  "session_id": "uuid-string"
}
```

**Example** (observed in `restore_state.py`):
```python
#!/usr/bin/env python3
import json, sys, shutil
from pathlib import Path

try:
    hook_data = json.loads(sys.stdin.read() or "{}")
except:
    hook_data = {}

session_id = hook_data.get("session_id")

# Restore previous session state
state_dir = Path(f"/tmp/state/{session_id}")
memory_src = Path(f"{state_dir}/MEMORY.md")
memory_dst = Path.home() / ".claude" / "memory" / "MEMORY.md"

if memory_src.exists():
    shutil.copy2(str(memory_src), str(memory_dst))
    print(f"Restored MEMORY.md", file=sys.stderr)

sys.exit(0)
```

---

<!-- @keywords: PreCompact, 上下文压缩, context compression, 快照, git diff, 状态保存 -->
## 4. PreCompact Hook

**Execution**: Before Claude Code compresses conversation context.

**stdin JSON**:
```json
{
  "session_id": "uuid-string"
}
```

**Purpose**: Save critical state before context compression (similar to SessionStart but at compression time).

**Example** (observed in `pre_compact.py`):
```python
#!/usr/bin/env python3
import json, sys, subprocess
from pathlib import Path
from datetime import datetime

try:
    hook_data = json.loads(sys.stdin.read() or "{}")
except:
    hook_data = {}

session_id = hook_data.get("session_id")

# Save git diff snapshot before compression
result = subprocess.run(
    ["git", "diff"],
    capture_output=True, text=True, timeout=10
)

snapshot = Path(f"/tmp/pre_compact_{session_id}.patch")
snapshot.write_text(result.stdout)

print("Saved pre-compression snapshot", file=sys.stderr)
sys.exit(0)
```

---

<!-- @keywords: Stop, 会话结束, transcript, JSONL, transcript_path, 完整记录, tool calls解析 -->
## 5. Stop Hook

**Execution**: Once at session end. Has access to full transcript.

**stdin JSON**:
```json
{
  "session_id": "uuid-string",
  "transcript_path": "/path/to/transcript.jsonl"
}
```

**Special Capability**: Can access the full chat transcript.

**Transcript Structure**: JSONL (one JSON object per line)
```json
{
  "type": "user",
  "timestamp": "2026-03-02T23:18:00Z",
  "message": {
    "role": "user",
    "content": [
      {"type": "text", "text": "Help me fix this"},
      {"type": "tool_use", "name": "Read", "id": "read_1", "input": {"file_path": "/path/to/file"}}
    ]
  }
}
```

**Example: Track all tool calls** (from `save_session.py`):
```python
#!/usr/bin/env python3
import json, sys
from pathlib import Path

try:
    hook_data = json.loads(sys.stdin.read() or "{}")
except:
    hook_data = {}

transcript_path = hook_data.get("transcript_path")
if not transcript_path:
    sys.exit(1)

tool_calls = []

# Parse transcript
with open(transcript_path) as f:
    for line in f:
        entry = json.loads(line)
        if entry.get("type") == "user":
            content = entry.get("message", {}).get("content", [])
            for block in content:
                if block.get("type") == "tool_use":
                    tool_calls.append({
                        "name": block.get("name"),
                        "input": block.get("input")
                    })

# Analyze tool calls
for call in tool_calls:
    if call["name"] == "Read":
        file_path = call["input"].get("file_path")
        print(f"Read: {file_path}", file=sys.stderr)

print(f"Total tool calls: {len(tool_calls)}", file=sys.stderr)
sys.exit(0)
```

---

<!-- @keywords: settings.json, 配置格式, hooks配置, command, timeout, matcher, CLAUDE_PROJECT_DIR, type -->
## Configuration Format

**Location**: `.claude/settings.json`

**Structure**:
```json
{
  "hooks": {
    "SessionStart": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "python3 $CLAUDE_PROJECT_DIR/.claude/hooks/restore_state.py",
            "timeout": 5000
          }
        ]
      }
    ],
    "PreToolUse": [
      {
        "matcher": "Bash",  // Tool name to filter
        "hooks": [{"type": "command", "command": "...", "timeout": 5000}]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "",  // Cannot filter (ignored)
        "hooks": [{"type": "command", "command": "...", "timeout": 5000}]
      }
    ],
    "PreCompact": [
      {
        "matcher": "",
        "hooks": [{"type": "command", "command": "..."}]
      }
    ],
    "Stop": [
      {
        "matcher": "",
        "hooks": [{"type": "command", "command": "..."}]
      }
    ]
  }
}
```

---

<!-- @keywords: matcher, 工具过滤, Bash, Read, Edit, Write, Grep, Glob, 通配, PreToolUse过滤 -->
## Matcher Values

Controls which tools trigger a hook (PreToolUse only):

| Matcher | Tools Matched |
|---------|---------------|
| `""` (empty) | ALL tools |
| `"Bash"` | Bash tool only |
| `"Read"` | Read tool only |
| `"Edit"` | Edit tool only |
| `"Write"` | Write tool only |
| `"Grep"` | Grep tool only |
| `"Glob"` | Glob tool only |

**Note**: For PostToolUse, matcher is ignored (always triggers for all tools).

---

<!-- @keywords: stdin, JSON格式, json.loads, UTF-8, hook_data, 错误处理, 空stdin -->
## stdin Data Format

All hooks receive data as JSON on stdin:

```python
import json, sys

try:
    raw = sys.stdin.read()
    hook_data = json.loads(raw) if raw.strip() else {}
except (json.JSONDecodeError, IOError):
    hook_data = {}  # Safe fallback for empty stdin
```

**Encoding**: UTF-8
**Structure**: Single JSON object per invocation
**Error handling**: Empty stdin is valid (treated as `{}`)

---

<!-- @keywords: exit code, 退出码, 阻塞, blocking, exit 0, exit 2, 错误码, 执行控制 -->
## Exit Codes

| Code | Meaning |
|------|---------|
| 0 | Success - hook completed normally, tool continues (or session action proceeds) |
| 1 | Error - hook failed, tool execution unclear (PreToolUse continues anyway) |
| 2 | Block - **PreToolUse only** - prevents tool execution |
| 2+ | Error conditions |

**PreToolUse**: Exit code 2 blocks tool execution; exit code 0 approves it.
**All others**: Exit code is informational (doesn't affect flow).

---

<!-- @keywords: 文件访问追踪, Read tracking, log, 实际示例, PreToolUse实践, settings.json注册 -->
## Real-World Example: File Access Tracking

To track all files Read() during a session:

**Create** `.claude/hooks/track_read_calls.py`:
```python
#!/usr/bin/env python3
"""PreToolUse hook to log all Read() calls."""
import json, sys
from pathlib import Path

try:
    hook_data = json.loads(sys.stdin.read() or "{}")
except:
    hook_data = {}

tool_input = hook_data.get("tool_input", {})
file_path = tool_input.get("file_path")

if file_path:
    log_file = Path("/tmp/read_calls.log")
    with log_file.open("a") as f:
        f.write(f"{file_path}\n")
    print(f"Read: {file_path}", file=sys.stderr)

sys.exit(0)
```

**Register** in `.claude/settings.json`:
```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Read",
        "hooks": [
          {
            "type": "command",
            "command": "python3 $CLAUDE_PROJECT_DIR/.claude/hooks/track_read_calls.py",
            "timeout": 2000
          }
        ]
      }
    ]
  }
}
```

Result: Every Read() call logs the file path to `/tmp/read_calls.log` in real-time.

---

<!-- @keywords: 最佳实践, best practices, stderr logging, 快速响应, 错误处理, 安全降级, 本地测试 -->
## Best Practices

1. **Always handle JSON errors gracefully**
   ```python
   try:
       hook_data = json.loads(sys.stdin.read() or "{}")
   except:
       hook_data = {}
   ```

2. **Use stderr for logging, stdout for structured output**
   ```python
   print("User message", file=sys.stderr)  # Visible to user
   print(json.dumps(result), sys.stdout)   # Structured data
   ```

3. **Keep hooks fast**
   - PreToolUse: <100ms (blocks tool execution)
   - PostToolUse: <100ms (should be throttled anyway)
   - SessionStart: <1s
   - PreCompact: <10s
   - Stop: No hard limit, but keep reasonable (<30s)

4. **Use matcher to reduce execution**
   - `"matcher": "Read"` runs only for Read() calls
   - `"matcher": ""` runs for every tool (slower, less selective)

5. **Handle missing fields safely**
   ```python
   tool_input = hook_data.get("tool_input", {})
   command = tool_input.get("command", "")
   ```

6. **Test hooks locally**
   ```bash
   # Simulate PreToolUse for Bash
   echo '{"tool_input":{"command":"ls -la"}}' | python3 .claude/hooks/my_hook.py
   
   # Simulate SessionStart
   echo '{"session_id":"test-123"}' | python3 .claude/hooks/my_hook.py
   ```

---

<!-- @keywords: 局限性, limitations, workarounds, PostToolUse不可见, 无法暂停, 替代方案, transcript解析 -->
## Limitations & Workarounds

| Limitation | Issue | Workaround |
|-----------|-------|-----------|
| PostToolUse doesn't see inputs/outputs | Cannot track what tool did | Use Stop hook + transcript parsing |
| PostToolUse cannot filter by tool | All tools trigger equally | Use PreToolUse with matcher |
| PreToolUse cannot see results | Cannot validate output | Use Stop hook to validate transcript |
| Cannot pause/resume hooks | Blocking hooks freeze tool execution | Keep hooks <100ms |

---

<!-- @keywords: 实际实现, procedure_guard, periodic_save, restore_state, pre_compact, save_session, 参考实现 -->
## Real Working Implementations

See `.claude/hooks/`:

1. **procedure_guard.py** - PreToolUse hook for Bash tool
   - Matches dangerous patterns (build.sh, .run install, etc.)
   - Prints warnings to stderr
   - Always approves (exit 0)

2. **periodic_save.py** - PostToolUse hook
   - Throttled to run every 5 minutes
   - Saves MEMORY.md and settings
   - Non-blocking

3. **restore_state.py** - SessionStart hook
   - Restores MEMORY.md from previous session
   - Restores global settings
   - Creates session directory

4. **pre_compact.py** - PreCompact hook
   - Saves git diff snapshot
   - Warns user about context compression
   - Prepares for state loss

5. **save_session.py** - Stop hook
   - Parses full transcript JSONL
   - Converts to readable Markdown
   - Saves session log to `logs/`

---

<!-- @keywords: 环境变量, CLAUDE_PROJECT_DIR, HOME, PATH, USER, hook命令, 变量注入 -->
## Environment Variables

Variables available in hook commands:

| Variable | Value | Example |
|----------|-------|---------|
| `$CLAUDE_PROJECT_DIR` | Project root path | `{workspace_root}/ascendc-agent` |
| `$HOME` | User home | `/home/developer` |
| `$PATH` | Shell PATH | Standard |
| `$USER` | Username | `developer` |

---

<!-- @keywords: 调试, debug, hook_debug.log, --debug hooks, 手动测试, 日志, 问题排查 -->
## Debugging Hooks

Enable debug logging:
```bash
claude --debug hooks --debug-file .claude/hook_debug.log
```

Check logs:
```bash
tail -f .claude/debug/hooks.log
```

Test hook manually:
```bash
echo '{"session_id":"test"}' | python3 .claude/hooks/my_hook.py
```

---

<!-- @keywords: 总结, summary, hook选择, PreToolUse门控, PostToolUse清理, Stop分析, 生命周期管理 -->
## Summary

- **PreToolUse**: Real-time validation, can block, sees full inputs
- **PostToolUse**: Frequency-based, cannot see details, non-blocking
- **Stop**: Full transcript access, batch processing at session end
- **SessionStart/PreCompact**: Session lifecycle management

Choose the right hook for your use case: PreToolUse for gating, PostToolUse for cleanup, Stop for comprehensive analysis.

