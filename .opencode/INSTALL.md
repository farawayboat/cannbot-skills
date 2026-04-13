# Installing CANNBot for OpenCode

## Prerequisites

- [OpenCode.ai](https://opencode.ai) v1.3+ installed
- Git installed
- Python 3 installed (for asc-devkit documentation cleanup)

## Option 1: Plugin Install (Recommended)

### Step 1: Install the plugin

```bash
opencode plugin cann-skills@git+https://gitcode.com/yanhf/cann_skills.git
```

For global installation (available in all projects):

```bash
opencode plugin cann-skills@git+https://gitcode.com/yanhf/cann_skills.git -g
```

### Step 2: Select a team

The plugin defaults to `ops-direct-invoke` (Ascend C Kernel direct-invoke). To use a different team, edit your `opencode.json` (project-level `.opencode/opencode.json` or global `~/.config/opencode/opencode.json`):

**Ascend C Kernel direct-invoke** (default, no edit needed):

```json
{
  "plugin": [
    "cann-skills@git+https://gitcode.com/yanhf/cann_skills.git"
  ]
}
```

**PyPTO operator development**:

```json
{
  "plugin": [
    ["cann-skills@git+https://gitcode.com/yanhf/cann_skills.git", {"team": "pypto-op-orchestrator"}]
  ]
}
```

Available teams:

| Team | Description |
|------|-------------|
| `ops-direct-invoke` | Ascend C Kernel direct-invoke development (default) |
| `pypto-op-orchestrator` | PyPTO operator development |

### Step 3: Restart OpenCode

Restart OpenCode to load the plugin.

## Option 2: Script Install

### 1. Clone the repository

```bash
git clone https://gitcode.com/yanhf/cann_skills.git ~/.config/opencode/cann-skills
```

### 2. Run the installer

**Ascend C Kernel direct-invoke**:

```bash
cd ~/.config/opencode/cann-skills/ops/teams/ops-direct-invoke
bash init.sh global opencode
```

**PyPTO operator development**:

```bash
cd ~/.config/opencode/cann-skills/ops/teams/pypto-op-orchestrator
bash init.sh global opencode
```

### 3. Restart OpenCode

Restart OpenCode to load the new skills and agents.

## Verify Installation

After restarting OpenCode, ask:

```
你有哪些 skills？
```

You should see team-specific skills listed (e.g., `ascendc-*` for ops-direct-invoke, `pypto-*` for pypto-op-orchestrator).

You can also verify by asking:

```
你是谁？
```

The agent should identify itself as CANNBot.

## Updating

### Plugin mode

```bash
opencode plugin cann-skills@git+https://gitcode.com/yanhf/cann_skills.git -f
```

### Script mode

```bash
cd ~/.config/opencode/cann-skills && git pull
cd ops/teams/ops-direct-invoke && bash init.sh global opencode
```

## Troubleshooting

### Skills not found

1. Check if skills directory exists:
   - Plugin mode: `ls ~/.cache/opencode/packages/cann-skills*/node_modules/cann-skills/ops/teams/ops-direct-invoke/skills/`
   - Script mode: `ls ~/.config/opencode/skills/`
2. Verify AGENTS.md is accessible
3. Restart OpenCode

### asc-devkit not available

The asc-devkit is cloned automatically on first use. If it fails:

```bash
cd <cann-skills-root>/ops/teams/ops-direct-invoke
git clone https://gitcode.com/cann/asc-devkit.git asc-devkit
```

### Tool mapping

When AGENTS.md references Claude Code concepts, use OpenCode equivalents:
- Subagent dispatch → `@ascendc-kernel-architect`, `@ascendc-kernel-developer`, `@ascendc-kernel-reviewer`
- `Read`, `Write`, `Edit`, `Bash` → Your native tools
- `skill` tool → OpenCode's native `skill` tool

## Getting Help

- Repository: https://gitcode.com/yanhf/cann_skills
- Issues: https://gitcode.com/yanhf/cann_skills/issues
