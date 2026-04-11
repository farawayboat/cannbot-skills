# Installing CANNBot (ops-direct-invoke) for OpenCode

## Prerequisites

- [OpenCode](https://opencode.ai) installed
- Git installed
- CANN toolkit environment (Ascend NPU)

## Quick Install (Recommended)

Tell OpenCode:

```
Fetch and follow instructions from https://gitcode.com/yanhf/cann_skills/raw/dev/teams/ops-direct-invoke/.opencode/INSTALL.md
```

Or run the installer directly:

```bash
bash <(curl -s https://gitcode.com/yanhf/cann_skills/raw/dev/teams/ops-direct-invoke/.opencode/install.sh)
```

## Manual Installation

### 1. Clone the repository

```bash
git clone https://gitcode.com/yanhf/cann_skills.git -b dev ~/.config/opencode/cann-skills
```

### 2. Register the Plugin

```bash
mkdir -p ~/.config/opencode/plugins
ln -sf ~/.config/opencode/cann-skills/teams/ops-direct-invoke/.opencode/plugins/cann-skills.js \
       ~/.config/opencode/plugins/cann-skills.js
```

### 3. Symlink Skills

```bash
mkdir -p ~/.config/opencode/skills
ln -sfn ~/.config/opencode/cann-skills/teams/ops-direct-invoke/skills \
        ~/.config/opencode/skills/cann
```

### 4. Symlink Agents

```bash
mkdir -p ~/.config/opencode/agents
for f in ~/.config/opencode/cann-skills/teams/ops-direct-invoke/.opencode/agents/*.md; do
  ln -sf "$f" ~/.config/opencode/agents/$(basename "$f")
done
```

### 5. Restart OpenCode

Restart OpenCode. The plugin will inject CANNBot context automatically.

## Verify

```bash
# Check symlinks
ls -l ~/.config/opencode/plugins/cann-skills.js
ls -l ~/.config/opencode/skills/cann
ls -l ~/.config/opencode/agents/ascendc-kernel-*.md
```

You should see 1 plugin, 11 skills, and 3 agent files.

## Usage

### List Agents

```
opencode agent list
```

You should see: `ascendc-kernel-architect`, `ascendc-kernel-developer`, `ascendc-kernel-reviewer`.

### Load a Skill

```
use skill tool to load cann/ascendc-tiling-design
```

### Skill Priority

Project skills > Personal skills > CANNBot skills

## Updating

```bash
cd ~/.config/opencode/cann-skills && git pull
```

Skills and agents update automatically via symlinks.

## Uninstalling

```bash
rm ~/.config/opencode/plugins/cann-skills.js
rm ~/.config/opencode/skills/cann
rm ~/.config/opencode/agents/ascendc-kernel-*.md
# Optionally remove the clone:
rm -rf ~/.config/opencode/cann-skills
```

## Troubleshooting

### Plugin not loading

1. Check plugin symlink: `ls -l ~/.config/opencode/plugins/cann-skills.js`
2. Check source exists: `ls ~/.config/opencode/cann-skills/teams/ops-direct-invoke/.opencode/plugins/cann-skills.js`
3. Check OpenCode logs for errors

### Agents not found

1. Check agents: `ls ~/.config/opencode/agents/ascendc-kernel-*.md`
2. Verify symlinks: `ls -l ~/.config/opencode/agents/`

### Tool mapping

When skills reference Claude Code tools:
- `TodoWrite` -> `todowrite`
- `Task` with subagents -> `@mention` syntax
- `Skill` tool -> OpenCode's native `skill` tool
- File operations -> your native tools
