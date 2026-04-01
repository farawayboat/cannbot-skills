# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

CANN Agent 开发平台 - a multi-agent system for Ascend C operator development. Provides modular Skills, Agents, and Agent Teams for the CANN (Compute Architecture for Neural Networks) ecosystem.

## Architecture

Five-tier system (bottom-up):

1. **Infrastructure** - CANN SDK, tools, official docs
2. **References** - Best practices embedded in skills (`skills/*/references/`)
3. **Skills** - Reusable capability modules (`skills/*/SKILL.md`)
4. **Agents** - Role definitions with responsibilities (`agents/*/AGENT.md`)
5. **Teams** - Multi-agent orchestration (`teams/*/`)

Skills are classified as: **Knowledge** (passive reference), **Debug & Test** (active diagnosis), **Tools** (utilities).

## Key Commands

```bash
# Initialize dev environment
python scripts/init_dev.py --type claude    # or opencode/both

# Run tests
./tests/run-tests.sh --fast                 # Unit tests only (~30s, no CLI needed)
./tests/run-tests.sh --category behavior    # Behavior tests (1-5 min)
./tests/run-tests.sh --integration          # Full integration (5-15 min)
./tests/run-tests.sh --test test-name       # Specific test
./tests/run-tests.sh --list                 # List all tests
```

## Configuration

`config.yaml` at root defines workspace paths, target repos (ops-math, ops-nn, ops-cv, ops-transformer), CANN toolkit location, and tool paths. This is read by `scripts/fusion_ops/`.

## Naming Conventions

- Universal skills: `cann-{name}` (kebab-case)
- Domain-specific: `{domain}-{name}` (e.g., `ascendc-*`)
- Python code follows PEP 8: `snake_case` files/functions, `PascalCase` classes, `UPPER_SNAKE` constants

## Module Structure

**Skills** (`skills/{skill-name}/`): SKILL.md with frontmatter (`name`, `description` with trigger keywords), optional `references/`, `scripts/`, `assets/` subdirectories.

**Agents** (`agents/{agent-name}/`): AGENT.md with frontmatter (`name`, `description`, `mode`: primary|subagent, `skills` list, `permission`). Four role categories: architect, developer, tester, reviewer.

**Teams** (`teams/{team-name}/`): Orchestrate multiple agents. Follow a 4-stage workflow: Design -> Development -> Validation -> Release, with checkpoint confirmations.

## Core Principles

1. **Trustworthy sources only** - Technical info must come from CANN official docs, community repos, or CANN installation files. Never fabricate APIs or parameters.
2. **Progressive disclosure** - SKILL.md/AGENT.md contain core content only; details go in `references/`.
3. **Concise output** - Conclusion first, structured format, one point per paragraph.

## Development Workflows

Two operator development paths:
- **Kernel direct invoke**: Quick prototyping via `teams/kernel-develop-agents/`
- **End-to-end operator**: Full custom operator via `teams/ascendc-ops-dev-team/`

## Standards

Full development standards (skill structure, agent creation, team config) in `docs/STANDARDS.md`.
