# ascendc-ascendc-fusion-ops-team Migration Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Migrate all functionality from `ascendc-agent` into `opencann-skills` as `ascendc-ascendc-fusion-ops-team`, replacing the regbase-only subset.

**Architecture:** Direct copy with path reference updates. Source repo at `/mnt/workspace/code/ascendc-agent`, target at `/mnt/workspace/code/opencann-skills` on branch `feat/ascendc-ascendc-fusion-ops-team`. All content copied as-is; only internal path references adjusted to match new directory layout.

**Tech Stack:** Bash (file operations), sed (path replacements), Python (scripts), Markdown (docs/agents)

**Spec:** `docs/superpowers/specs/2026-04-01-ascendc-fusion-ops-team-migration-design.md`

**Key design decisions:**
- `config.yaml` lives in the **team directory** (`teams/ascendc-ascendc-fusion-ops-team/config.yaml`)
- `output/` lives at **repo root** (`output/`) — runtime artifact directory, gitignored
- `REPO_ROOT` = opencann-skills repo root; `TEAM_DIR` = `REPO_ROOT/teams/ascendc-ascendc-fusion-ops-team`
- `config.py` resolves `TEAM_DIR` for config/data, `REPO_ROOT` for everything else

---

### Task 0: Create backup branch and save reference files

Before any destructive operations, create a safety net and preserve reference material.

- [ ] **Step 1: Create backup branch**

```bash
cd /mnt/workspace/code/opencann-skills
git branch backup-pre-fusion-migration
```

- [ ] **Step 2: Save regbase quickstart as reference (will be deleted in Task 1)**

```bash
cp teams/ascendc-regbase-dev-team/quickstart.md /tmp/regbase-quickstart-reference.md
```

---

### Task 1: Delete regbase-specific directories and replaced skills

Remove the directories that will be replaced by fusion-ops equivalents.

**Files:**
- Delete: `teams/ascendc-regbase-dev-team/`
- Delete: `agents/regbase/`
- Delete: `skills/ascendc-regbase-dev/`
- Delete: `scripts/regbase_harness/`
- Delete: `skills/cann-simulator/` (replaced by `skills/cannsim/`)
- Delete: `skills/cann-profiling-onboard/` (replaced by `skills/ascendc-perf-tuning/`)
- Delete: `skills/ascendc-precision-debug/` (replaced by `skills/ascendc-precision-verify/`)

- [ ] **Step 1: Delete all directories**

```bash
cd /mnt/workspace/code/opencann-skills
rm -rf teams/ascendc-regbase-dev-team
rm -rf agents/regbase
rm -rf skills/ascendc-regbase-dev
rm -rf scripts/regbase_harness
rm -rf skills/cann-simulator
rm -rf skills/cann-profiling-onboard
rm -rf skills/ascendc-precision-debug
```

- [ ] **Step 2: Verify deletions**

```bash
ls teams/ agents/ skills/ scripts/
```
Expected: no regbase-related directories remain.

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "chore: remove regbase-specific directories (replaced by fusion-ops)"
```

---

### Task 2: Copy team core files

Copy ascendc-agent root files into `teams/ascendc-ascendc-fusion-ops-team/`.

**Files:**
- Create: `teams/ascendc-ascendc-fusion-ops-team/CLAUDE.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/agent.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/ARCHITECTURE.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/README.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/config.example.yaml`
- Create: `teams/ascendc-ascendc-fusion-ops-team/configure.sh`
- Create: `teams/ascendc-ascendc-fusion-ops-team/requirements.txt`
- Create: `teams/ascendc-ascendc-fusion-ops-team/quickstart.md` (new)
- Create: `teams/ascendc-ascendc-fusion-ops-team/init.sh` (new)
- Create: `teams/ascendc-ascendc-fusion-ops-team/docs/setup_guide.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/docs/_index.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/data/operator_catalog.json`
- Create: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/references/workflows/` (5 files)

- [ ] **Step 1: Create directory structure**

```bash
SRC=/mnt/workspace/code/ascendc-agent
DST=/mnt/workspace/code/opencann-skills/teams/ascendc-ascendc-fusion-ops-team
mkdir -p $DST/docs $DST/data $DST/references/workflows
```

- [ ] **Step 2: Copy root-level team files**

```bash
cp $SRC/CLAUDE.md $DST/CLAUDE.md
cp $SRC/agent.md $DST/agent.md
cp $SRC/ARCHITECTURE.md $DST/ARCHITECTURE.md
cp $SRC/README.md $DST/README.md
cp $SRC/config.example.yaml $DST/config.example.yaml
cp $SRC/configure.sh $DST/configure.sh
cp $SRC/requirements.txt $DST/requirements.txt
```

- [ ] **Step 3: Copy team-private docs and data**

```bash
cp $SRC/docs/setup_guide.md $DST/docs/setup_guide.md
cp $SRC/docs/_index.md $DST/docs/_index.md 2>/dev/null || true
cp $SRC/docs/operator_catalog.json $DST/data/operator_catalog.json
cp $SRC/docs/dispatch_templates.md $DST/references/dispatch-templates.md
cp $SRC/docs/workflows/*.md $DST/references/workflows/
```

- [ ] **Step 4: Create quickstart.md**

Write a new quickstart.md covering all 3 platforms (regbase/dag/membase) with the standard input template format. Reference `/tmp/regbase-quickstart-reference.md` for style. Include:
- Minimal prerequisites (CANN 9.0+, ops-* repos, Python 3.8+)
- Launch command only (`cd teams/ascendc-ascendc-fusion-ops-team && claude`)
- Standard input template with `kernel_mode` field supporting: `regbase`, `dag`, `membase`
- Examples for each platform
- Agent auto-handles all config

- [ ] **Step 5: Create init.sh**

Adapt from `$SRC/configure.sh` — auto-detect environment, install dependencies, create config.yaml **in the team directory**.

- [ ] **Step 6: Commit**

```bash
cd /mnt/workspace/code/opencann-skills
git add teams/ascendc-ascendc-fusion-ops-team/
git commit -m "feat(fusion-ops): add team core files from ascendc-agent"
```

---

### Task 3: Copy agent prompt files

Copy all 20 agent prompts to `agents/ascendc-fusion-ops/`, converting filenames from snake_case to kebab-case.

**Files:**
- Create: `agents/ascendc-fusion-ops/` (10 top-level + 10 implementer variants)

- [ ] **Step 1: Create directories and copy files**

```bash
SRC=/mnt/workspace/code/ascendc-agent/agents
DST=/mnt/workspace/code/opencann-skills/agents/ascendc-fusion-ops
mkdir -p $DST/implementer

# Top-level agents (snake_case -> kebab-case)
cp $SRC/requirements_analyst.md $DST/requirements-analyst.md
cp $SRC/designer.md $DST/designer.md
cp $SRC/plan_writer.md $DST/plan-writer.md
cp $SRC/validator.md $DST/validator.md
cp $SRC/tester.md $DST/tester.md
cp $SRC/spec_reviewer.md $DST/spec-reviewer.md
cp $SRC/compile_debugger.md $DST/compile-debugger.md
cp $SRC/precision_debugger.md $DST/precision-debugger.md
cp $SRC/cross_reviewer.md $DST/cross-reviewer.md
cp $SRC/architect.md $DST/architect.md

# Implementer variants
cp $SRC/implementer/main.md $DST/implementer/main.md
cp $SRC/implementer/910b.md $DST/implementer/910b.md
cp $SRC/implementer/950_regbase.md $DST/implementer/950-regbase.md
cp $SRC/implementer/950_dag.md $DST/implementer/950-dag.md
cp $SRC/implementer/dual_platform.md $DST/implementer/dual-platform.md
cp $SRC/implementer/pattern_activation_membase.md $DST/implementer/pattern-activation-membase.md
cp $SRC/implementer/pattern_foreach.md $DST/implementer/pattern-foreach.md
cp $SRC/implementer/pattern_index.md $DST/implementer/pattern-index.md
cp $SRC/implementer/pattern_loss_dag.md $DST/implementer/pattern-loss-dag.md
cp $SRC/implementer/pattern_norm.md $DST/implementer/pattern-norm.md
```

- [ ] **Step 2: Verify file count**

```bash
find $DST -type f | wc -l
```
Expected: 20

- [ ] **Step 3: Commit**

```bash
cd /mnt/workspace/code/opencann-skills
git add agents/ascendc-fusion-ops/
git commit -m "feat(fusion-ops): add 20 agent prompt files"
```

---

### Task 4: Copy knowledge base

Copy all 63 knowledge files to `docs/knowledge/`, preserving the 950/910b/root structure.

**Files:**
- Create: `docs/knowledge/` (full tree: 950/, 950/regbase/, 950/dag/, 910b/, root-level, reference_patterns/)

Note: `reference_patterns/` contains C++ `.h` files — copy as-is, no path updates.

- [ ] **Step 1: Copy knowledge tree**

```bash
SRC=/mnt/workspace/code/ascendc-agent/docs/knowledge
DST=/mnt/workspace/code/opencann-skills/docs/knowledge
mkdir -p $DST/950/regbase $DST/950/dag $DST/910b $DST/reference_patterns
cp -r $SRC/950/* $DST/950/
cp -r $SRC/910b/* $DST/910b/
cp $SRC/*.md $DST/
cp $SRC/reference_patterns/* $DST/reference_patterns/
```

- [ ] **Step 2: Verify file count**

```bash
find $DST -type f | wc -l
```
Expected: 63

- [ ] **Step 3: Commit**

```bash
cd /mnt/workspace/code/opencann-skills
git add docs/knowledge/
git commit -m "feat(fusion-ops): add complete knowledge base (950/regbase, 950/dag, 910b)"
```

---

### Task 5: Copy CANN official documentation

Copy 102 CANN doc files to shared `docs/`.

**Files:**
- Create: `docs/ascendc_dev_guide/` (34 files)
- Create: `docs/op_dev_tool_guide/` (68 files)

- [ ] **Step 1: Copy doc trees**

```bash
SRC=/mnt/workspace/code/ascendc-agent/docs
DST=/mnt/workspace/code/opencann-skills/docs
cp -r $SRC/ascendc_dev_guide $DST/
cp -r $SRC/op_dev_tool_guide $DST/
```

- [ ] **Step 2: Verify**

```bash
find $DST/ascendc_dev_guide -type f | wc -l
find $DST/op_dev_tool_guide -type f | wc -l
```
Expected: 34 + 68

- [ ] **Step 3: Commit**

```bash
cd /mnt/workspace/code/opencann-skills
git add docs/ascendc_dev_guide/ docs/op_dev_tool_guide/
git commit -m "feat(fusion-ops): add CANN official documentation (102 files)"
```

---

### Task 6: Copy scripts

Copy all Python scripts to `scripts/fusion_ops/`.

**Files:**
- Create: `scripts/fusion_ops/__init__.py` (new, empty package init)
- Create: `scripts/fusion_ops/` (config.py, env_check.py, knowledge_match.py, validate_op.py, precision_test.py)
- Create: `scripts/fusion_ops/gate/` (9 files incl. __init__.py)
- Create: `scripts/fusion_ops/generate/` (9 files incl. __init__.py)
- Create: `scripts/fusion_ops/benchmark_compare/` (11 files)
- Create: `scripts/fusion_ops/experiment/` (16 files incl. JSON configs)
- Create: `scripts/fusion_ops/log_analyzer/` (4 top-level + extractors/)
- Create: `scripts/fusion_ops/log_analyzer/extractors/` (5 files)
- Create: `scripts/fusion_ops/maintenance/` (4 files)
- Create: `scripts/fusion_ops/common/` (2 files)

- [ ] **Step 1: Copy script tree and create package inits**

```bash
SRC=/mnt/workspace/code/ascendc-agent/scripts
DST=/mnt/workspace/code/opencann-skills/scripts/fusion_ops
mkdir -p $DST
# Copy everything except __pycache__ and data/ (duplicate catalog)
rsync -a --exclude='__pycache__' --exclude='data/' $SRC/ $DST/
# Create package __init__.py for fusion_ops
touch $DST/__init__.py
# Ensure scripts/ root also has __init__.py (needed for import chain)
touch /mnt/workspace/code/opencann-skills/scripts/__init__.py
```

- [ ] **Step 2: Verify**

```bash
find $DST -type f -not -name "*.pyc" -not -path "*__pycache__*" | wc -l
```

- [ ] **Step 3: Commit**

```bash
cd /mnt/workspace/code/opencann-skills
git add scripts/
git commit -m "feat(fusion-ops): add all scripts (gate, generate, experiment, benchmark, log_analyzer)"
```

---

### Task 7: Copy skills from ascendc-agent

Copy 9 skills from `.claude/skills/` to `skills/`, with new names per spec.

**Files:**
- Create: `skills/ascendc-whitebox-design/` (from ascendc-whitebox-design)
- Create: `skills/cannsim/` (from cannsim)
- Create: `skills/ascendc-compile/` (from compile)
- Create: `skills/ascendc-ttk/` (from ttk)
- Create: `skills/ascendc-perf-tuning/` (from perf-tuning)
- Create: `skills/ascendc-precision-verify/` (from precision-verify-and-debug)
- Create: `skills/gitcode/` (from gitcode)
- Create: `skills/ascendc-log-analyze/` (from log-analyze)
- Create: `skills/skill-creator/` (from skill-creator)

- [ ] **Step 1: Copy skills with new names**

```bash
SRC=/mnt/workspace/code/ascendc-agent/.claude/skills
DST=/mnt/workspace/code/opencann-skills/skills

cp -r $SRC/ascendc-whitebox-design $DST/ascendc-whitebox-design
cp -r $SRC/cannsim $DST/cannsim
cp -r $SRC/compile $DST/ascendc-compile
cp -r $SRC/ttk $DST/ascendc-ttk
cp -r $SRC/perf-tuning $DST/ascendc-perf-tuning
cp -r $SRC/precision-verify-and-debug $DST/ascendc-precision-verify
cp -r $SRC/gitcode $DST/gitcode
cp -r $SRC/log-analyze $DST/ascendc-log-analyze
cp -r $SRC/skill-creator $DST/skill-creator
```

- [ ] **Step 2: Remove __pycache__ from copied skills**

```bash
find $DST -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
```

- [ ] **Step 3: Commit**

```bash
cd /mnt/workspace/code/opencann-skills
git add skills/ascendc-whitebox-design skills/cannsim skills/ascendc-compile skills/ascendc-ttk skills/ascendc-perf-tuning skills/ascendc-precision-verify skills/gitcode skills/ascendc-log-analyze skills/skill-creator
git commit -m "feat(fusion-ops): add 9 skills from ascendc-agent (override existing)"
```

---

### Task 8: Copy test files

**Files:**
- Create: `tests/fusion_ops/test_config.py`
- Create: `tests/fusion_ops/test_knowledge_match.py`

- [ ] **Step 1: Copy tests**

```bash
SRC=/mnt/workspace/code/ascendc-agent/tests
DST=/mnt/workspace/code/opencann-skills/tests/fusion_ops
mkdir -p $DST
cp $SRC/test_config.py $DST/
cp $SRC/test_knowledge_match.py $DST/
```

- [ ] **Step 2: Commit**

```bash
cd /mnt/workspace/code/opencann-skills
git add tests/fusion_ops/
git commit -m "feat(fusion-ops): add test files"
```

---

### Task 9: Fix config.py — config.yaml resolution to team directory

**CRITICAL**: This must be done BEFORE any import rewriting or verification, because `config.py` is the foundational module imported by all other scripts.

**Files:**
- Modify: `scripts/fusion_ops/config.py`

- [ ] **Step 1: Read config.py and understand current path resolution**

```bash
head -30 /mnt/workspace/code/opencann-skills/scripts/fusion_ops/config.py
```

Current logic:
```python
PROJECT_ROOT = Path(__file__).resolve().parent.parent  # was ascendc-agent root
_CONFIG_PATH = PROJECT_ROOT / "config.yaml"
_EXAMPLE_PATH = PROJECT_ROOT / "config.example.yaml"
```

- [ ] **Step 2: Update path resolution**

Change to:
```python
REPO_ROOT = Path(__file__).resolve().parent.parent.parent  # opencann-skills root
TEAM_DIR = REPO_ROOT / "teams" / "ascendc-ascendc-fusion-ops-team"
PROJECT_ROOT = REPO_ROOT  # backward compat for scripts that use PROJECT_ROOT
_CONFIG_PATH = TEAM_DIR / "config.yaml"
_EXAMPLE_PATH = TEAM_DIR / "config.example.yaml"
```

Also update any references to `PROJECT_ROOT / "docs/operator_catalog.json"` → `TEAM_DIR / "data/operator_catalog.json"`.

Keep `PROJECT_ROOT / "docs/knowledge/"` unchanged (knowledge is at repo root).
Keep `PROJECT_ROOT / "output/"` unchanged (output is at repo root).

- [ ] **Step 3: Fix precision_test.py AGENT_DIR and sys.path**

```bash
head -30 /mnt/workspace/code/opencann-skills/scripts/fusion_ops/precision_test.py
```

Change:
```python
AGENT_DIR = Path(__file__).resolve().parent.parent  # wrong after migration
sys.path.insert(0, str(AGENT_DIR))
```
To:
```python
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
TEAM_DIR = REPO_ROOT / "teams" / "ascendc-ascendc-fusion-ops-team"
sys.path.insert(0, str(REPO_ROOT))
```

Also update ALL hardcoded path strings in precision_test.py:
- `{AGENT_DIR}/agents/tester.md` → `{REPO_ROOT}/agents/ascendc-fusion-ops/tester.md`
- `{AGENT_DIR}/.claude/skills/ttk/references/` → `{REPO_ROOT}/skills/ascendc-ttk/references/`
- `{AGENT_DIR}/.claude/skills/cannsim/` → `{REPO_ROOT}/skills/cannsim/`
- `{AGENT_DIR}/docs/knowledge/` → `{REPO_ROOT}/docs/knowledge/`
- Any other `{AGENT_DIR}/` references → appropriate `{REPO_ROOT}/` or `{TEAM_DIR}/` path

- [ ] **Step 4: Fix benchmark_compare/cli.py PROJECT_ROOT**

Change `.parent.parent.parent` to `.parent.parent.parent.parent` (or use the same REPO_ROOT/TEAM_DIR pattern).

- [ ] **Step 5: Fix configure.sh config.yaml output path**

Ensure `configure.sh` writes config.yaml to `SCRIPT_DIR` (which is now the team directory). Verify the printed instructions reference the correct config.py path (`scripts/fusion_ops/config.py`).

- [ ] **Step 6: Verify config resolution**

```bash
cd /mnt/workspace/code/opencann-skills
python3 -c "
from pathlib import Path
import sys
sys.path.insert(0, '.')
# Simulate what config.py will do
f = Path('scripts/fusion_ops/config.py').resolve()
repo_root = f.parent.parent.parent
team_dir = repo_root / 'teams' / 'ascendc-ascendc-fusion-ops-team'
print(f'REPO_ROOT: {repo_root}')
print(f'TEAM_DIR: {team_dir}')
print(f'config.yaml at: {team_dir / \"config.yaml\"}')
print(f'knowledge at: {repo_root / \"docs/knowledge\"}')
"
```

- [ ] **Step 7: Commit**

```bash
git add scripts/fusion_ops/config.py scripts/fusion_ops/precision_test.py scripts/fusion_ops/benchmark_compare/cli.py teams/ascendc-ascendc-fusion-ops-team/configure.sh
git commit -m "fix(fusion-ops): fix config.yaml resolution — reads from team directory"
```

---

### Task 10: Rewrite Python imports and path strings in scripts

**IMPORTANT**: Task 9 must be complete before this task.

**Files:**
- Modify: all `.py` files in `scripts/fusion_ops/`
- Modify: all `.py` files in `tests/fusion_ops/`

- [ ] **Step 1: Rewrite absolute imports (82+ occurrences)**

```bash
cd /mnt/workspace/code/opencann-skills
# from scripts.X -> from scripts.fusion_ops.X
find scripts/fusion_ops -name "*.py" -exec sed -i 's/from scripts\./from scripts.fusion_ops./g' {} +
find scripts/fusion_ops -name "*.py" -exec sed -i 's/import scripts\./import scripts.fusion_ops./g' {} +
```

- [ ] **Step 2: Verify no old imports remain**

```bash
grep -rn "from scripts\." scripts/fusion_ops/ --include="*.py" | grep -v "from scripts\.fusion_ops\."
grep -rn "import scripts\." scripts/fusion_ops/ --include="*.py" | grep -v "import scripts\.fusion_ops\."
```
Expected: no matches.

- [ ] **Step 3: Fix hardcoded path strings in Python files**

```bash
cd /mnt/workspace/code/opencann-skills
# docs/operator_catalog.json -> team-relative
find scripts/fusion_ops -name "*.py" -exec sed -i 's|docs/operator_catalog\.json|teams/ascendc-ascendc-fusion-ops-team/data/operator_catalog.json|g' {} +
# docs/dispatch_templates.md -> team-relative
find scripts/fusion_ops -name "*.py" -exec sed -i 's|docs/dispatch_templates\.md|teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md|g' {} +
# scripts/data/operator_catalog.json -> team data (if any refs exist)
find scripts/fusion_ops -name "*.py" -exec sed -i 's|scripts/data/operator_catalog\.json|teams/ascendc-ascendc-fusion-ops-team/data/operator_catalog.json|g' {} +
```

- [ ] **Step 4: Scan for remaining hardcoded path strings that need manual fixing**

```bash
# Find string paths referencing old locations (excluding import statements)
grep -rn '"scripts/gate\|"scripts/generate\|"scripts/experiment\|"scripts/benchmark\|"scripts/log_analyzer\|"scripts/maintenance\|"scripts/common\|"agents/\|"\.claude/skills/' scripts/fusion_ops/ --include="*.py"
```

For each match: update `"scripts/X"` → `"scripts/fusion_ops/X"`, `"agents/X.md"` → `"agents/ascendc-fusion-ops/X.md"`, `".claude/skills/X/"` → `"skills/X/"`.

- [ ] **Step 5: Fix test files**

```bash
find tests/fusion_ops -name "*.py" -exec sed -i 's/from scripts\./from scripts.fusion_ops./g' {} +
find tests/fusion_ops -name "*.py" -exec sed -i 's/import scripts\./import scripts.fusion_ops./g' {} +
```

Fix `tests/fusion_ops/test_config.py` — change `.parent.parent` to `.parent.parent.parent` for PROJECT_ROOT.
Fix `tests/fusion_ops/test_config.py` — change `PROJECT_ROOT / "scripts"` to `PROJECT_ROOT / "scripts" / "fusion_ops"` so test scanning only covers fusion_ops scripts.

- [ ] **Step 6: Verify imports work**

```bash
cd /mnt/workspace/code/opencann-skills
python3 -c "import scripts.fusion_ops.config; print('config OK')"
python3 -c "import scripts.fusion_ops.gate; print('gate OK')"
python3 -c "import scripts.fusion_ops.generate; print('generate OK')"
```

- [ ] **Step 7: Commit**

```bash
git add scripts/fusion_ops/ tests/fusion_ops/
git commit -m "fix(fusion-ops): rewrite Python imports and path strings"
```

---

### Task 11: Update path references in CLAUDE.md and agent.md

**Files:**
- Modify: `teams/ascendc-ascendc-fusion-ops-team/CLAUDE.md`
- Modify: `teams/ascendc-ascendc-fusion-ops-team/agent.md`

- [ ] **Step 1: Read CLAUDE.md and identify all path references**

Read the file, grep for: `agents/`, `docs/`, `scripts/`, `.claude/skills/`, `output/`, `config.yaml`.

- [ ] **Step 2: Apply path substitutions in CLAUDE.md**

Full replacement table:

| Old | New |
|-----|-----|
| `agents/requirements_analyst` | `agents/ascendc-fusion-ops/requirements-analyst` |
| `agents/designer` | `agents/ascendc-fusion-ops/designer` |
| `agents/plan_writer` | `agents/ascendc-fusion-ops/plan-writer` |
| `agents/implementer/` | `agents/ascendc-fusion-ops/implementer/` |
| `agents/validator` | `agents/ascendc-fusion-ops/validator` |
| `agents/tester` | `agents/ascendc-fusion-ops/tester` |
| `agents/spec_reviewer` | `agents/ascendc-fusion-ops/spec-reviewer` |
| `agents/compile_debugger` | `agents/ascendc-fusion-ops/compile-debugger` |
| `agents/precision_debugger` | `agents/ascendc-fusion-ops/precision-debugger` |
| `agents/cross_reviewer` | `agents/ascendc-fusion-ops/cross-reviewer` |
| `agents/architect` | `agents/ascendc-fusion-ops/architect` |
| `docs/dispatch_templates.md` | `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md` |
| `docs/workflows/new_operator.md` | `teams/ascendc-ascendc-fusion-ops-team/references/workflows/new_operator.md` |
| `docs/workflows/modify_operator.md` | `teams/ascendc-ascendc-fusion-ops-team/references/workflows/modify_operator.md` |
| `docs/workflows/experiment.md` | `teams/ascendc-ascendc-fusion-ops-team/references/workflows/experiment.md` |
| `docs/workflows/change_review.md` | `teams/ascendc-ascendc-fusion-ops-team/references/workflows/change_review.md` |
| `docs/workflows/session_recovery.md` | `teams/ascendc-ascendc-fusion-ops-team/references/workflows/session_recovery.md` |
| `docs/operator_catalog.json` | `teams/ascendc-ascendc-fusion-ops-team/data/operator_catalog.json` |
| `docs/setup_guide.md` | `teams/ascendc-ascendc-fusion-ops-team/docs/setup_guide.md` |
| `scripts/config.py` | `scripts/fusion_ops/config.py` |
| `scripts/knowledge_match.py` | `scripts/fusion_ops/knowledge_match.py` |
| `scripts/validate_op.py` | `scripts/fusion_ops/validate_op.py` |
| `scripts/precision_test.py` | `scripts/fusion_ops/precision_test.py` |
| `scripts/gate/` | `scripts/fusion_ops/gate/` |
| `scripts/generate/` | `scripts/fusion_ops/generate/` |
| `scripts/experiment/` | `scripts/fusion_ops/experiment/` |
| `scripts/benchmark_compare/` | `scripts/fusion_ops/benchmark_compare/` |
| `scripts/log_analyzer/` | `scripts/fusion_ops/log_analyzer/` |
| `scripts/maintenance/` | `scripts/fusion_ops/maintenance/` |
| `scripts/common/` | `scripts/fusion_ops/common/` |
| `scripts/env_check.py` | `scripts/fusion_ops/env_check.py` |
| `scripts/hooks/` | `scripts/fusion_ops/hooks/` (note: may not exist yet) |
| `.claude/skills/cannsim/` | `skills/cannsim/` |
| `.claude/skills/compile/` | `skills/ascendc-compile/` |
| `.claude/skills/ttk/` | `skills/ascendc-ttk/` |
| `.claude/skills/perf-tuning/` | `skills/ascendc-perf-tuning/` |
| `.claude/skills/precision-verify-and-debug/` | `skills/ascendc-precision-verify/` |
| `.claude/skills/gitcode/` | `skills/gitcode/` |
| `.claude/skills/log-analyze/` | `skills/ascendc-log-analyze/` |
| `.claude/skills/ascendc-whitebox-design/` | `skills/ascendc-whitebox-design/` |
| `.claude/skills/skill-creator/` | `skills/skill-creator/` |

Note: `docs/knowledge/` stays unchanged. `output/` stays at repo root (unchanged).

- [ ] **Step 3: Apply same substitutions to agent.md**

- [ ] **Step 4: Verify no old paths remain**

```bash
cd /mnt/workspace/code/opencann-skills
grep -nE "agents/(requirements_analyst|designer|plan_writer|validator|tester|spec_reviewer|compile_debugger|precision_debugger|cross_reviewer|architect)\.md|docs/dispatch_templates|docs/workflows/|docs/operator_catalog|docs/setup_guide|scripts/(config|knowledge_match|validate_op|precision_test|env_check)\.py|scripts/(gate|generate|experiment|benchmark_compare|log_analyzer|maintenance|common|hooks)/|\.claude/skills/" teams/ascendc-ascendc-fusion-ops-team/CLAUDE.md teams/ascendc-ascendc-fusion-ops-team/agent.md
```
Expected: no matches.

- [ ] **Step 5: Commit**

```bash
git add teams/ascendc-ascendc-fusion-ops-team/CLAUDE.md teams/ascendc-ascendc-fusion-ops-team/agent.md
git commit -m "fix(fusion-ops): update all path references in CLAUDE.md and agent.md"
```

---

### Task 12: Update path references in dispatch-templates.md

**Files:**
- Modify: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md`

- [ ] **Step 1: Read and identify all path references**

This file contains Task() dispatch templates. Grep for: `agents/`, `scripts/`, `docs/`, `.claude/skills/`.

- [ ] **Step 2: Apply substitutions**

Same mapping as Task 11 plus agent filename renames (snake_case → kebab-case in Read commands):
- `Read agents/designer.md` → `Read agents/ascendc-fusion-ops/designer.md`
- `Read agents/implementer/main.md` → `Read agents/ascendc-fusion-ops/implementer/main.md`
- `950_regbase.md` → `950-regbase.md`, `950_dag.md` → `950-dag.md`, etc.
- All `.claude/skills/` → corresponding `skills/` paths

- [ ] **Step 3: Verify no old paths remain**

```bash
grep -nE "agents/(requirements_analyst|designer|plan_writer|validator|tester|spec_reviewer|compile_debugger|precision_debugger|cross_reviewer|architect|implementer/(950_|dual_|pattern_))|scripts/(config|gate|generate|validate_op|precision_test|knowledge_match)\.py|scripts/(gate|generate)/|\.claude/skills/" teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md
```

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md
git commit -m "fix(fusion-ops): update path references in dispatch-templates.md"
```

---

### Task 13: Update path references in all 20 agent prompt files

**Files:**
- Modify: all files in `agents/ascendc-fusion-ops/`

- [ ] **Step 1: Identify path patterns**

```bash
grep -rn "scripts/\|docs/dispatch\|docs/workflows\|docs/operator_catalog\|docs/setup_guide\|agents/\|\.claude/skills/" agents/ascendc-fusion-ops/ --include="*.md"
```

- [ ] **Step 2: Apply substitutions across all agent files**

Same mapping as Task 11. Key patterns in agent prompts:
- `scripts/validate_op.py` → `scripts/fusion_ops/validate_op.py`
- `scripts/precision_test.py` → `scripts/fusion_ops/precision_test.py`
- `scripts/gate/` → `scripts/fusion_ops/gate/`
- `scripts/generate/` → `scripts/fusion_ops/generate/`
- `scripts/knowledge_match.py` → `scripts/fusion_ops/knowledge_match.py`
- `docs/dispatch_templates.md` → `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md`
- Cross-agent references: `agents/designer.md` → `agents/ascendc-fusion-ops/designer.md`
- `.claude/skills/` → `skills/`
- `docs/operator_catalog.json` → `teams/ascendc-ascendc-fusion-ops-team/data/operator_catalog.json`

Note: `docs/knowledge/{PLATFORM_DIR}/` stays unchanged.

- [ ] **Step 3: Verify no old paths remain**

```bash
grep -rn "scripts/(config|gate|generate|validate_op|precision_test|knowledge_match|experiment|benchmark|log_analyzer|maintenance|common)\b" agents/ascendc-fusion-ops/ --include="*.md" | grep -v fusion_ops
grep -rn "docs/dispatch_templates\|docs/workflows/\|docs/operator_catalog\|docs/setup_guide\|\.claude/skills/" agents/ascendc-fusion-ops/
```

- [ ] **Step 4: Commit**

```bash
git add agents/ascendc-fusion-ops/
git commit -m "fix(fusion-ops): update path references in all agent prompts"
```

---

### Task 14: Update path references in skill files

**Files:**
- Modify: SKILL.md and scripts in all 9 newly copied skills

Known high-count files:
- `skills/gitcode/SKILL.md` — 6 self-references to `.claude/skills/gitcode/scripts/gitcode.sh` → `skills/gitcode/scripts/gitcode.sh`
- `skills/ascendc-ttk/SKILL.md` — 4 self-references to `.claude/skills/ttk/scripts/` → `skills/ascendc-ttk/scripts/`
- `skills/ascendc-perf-tuning/SKILL.md` — self-references to `skills/perf-tuning/scripts/` → `skills/ascendc-perf-tuning/scripts/`
- `skills/cannsim/SKILL.md` — reference to `scripts/gate/test_integrity.py` → `scripts/fusion_ops/gate/test_integrity.py`
- `skills/ascendc-compile/SKILL.md` — may reference `config.yaml` path

- [ ] **Step 1: Find all path references in skill .md files**

```bash
grep -rn "scripts/\|docs/\|agents/\|\.claude/skills/\|config\.yaml" skills/ascendc-whitebox-design/ skills/cannsim/ skills/ascendc-compile/ skills/ascendc-ttk/ skills/ascendc-perf-tuning/ skills/ascendc-precision-verify/ skills/gitcode/ skills/ascendc-log-analyze/ skills/skill-creator/ --include="*.md"
```

- [ ] **Step 2: Update self-references (skill directory renames)**

```bash
# gitcode: .claude/skills/gitcode/ -> skills/gitcode/
find skills/gitcode -name "*.md" -exec sed -i 's|\.claude/skills/gitcode/|skills/gitcode/|g' {} +

# ttk -> ascendc-ttk: .claude/skills/ttk/ -> skills/ascendc-ttk/
find skills/ascendc-ttk -name "*.md" -exec sed -i 's|\.claude/skills/ttk/|skills/ascendc-ttk/|g' {} +

# perf-tuning -> ascendc-perf-tuning
find skills/ascendc-perf-tuning -name "*.md" -exec sed -i 's|skills/perf-tuning/|skills/ascendc-perf-tuning/|g' {} +
find skills/ascendc-perf-tuning -name "*.md" -exec sed -i 's|\.claude/skills/perf-tuning/|skills/ascendc-perf-tuning/|g' {} +

# cannsim
find skills/cannsim -name "*.md" -exec sed -i 's|\.claude/skills/cannsim/|skills/cannsim/|g' {} +

# compile -> ascendc-compile
find skills/ascendc-compile -name "*.md" -exec sed -i 's|\.claude/skills/compile/|skills/ascendc-compile/|g' {} +

# precision-verify
find skills/ascendc-precision-verify -name "*.md" -exec sed -i 's|\.claude/skills/precision-verify-and-debug/|skills/ascendc-precision-verify/|g' {} +

# whitebox-design
find skills/ascendc-whitebox-design -name "*.md" -exec sed -i 's|\.claude/skills/ascendc-whitebox-design/|skills/ascendc-whitebox-design/|g' {} +

# log-analyze
find skills/ascendc-log-analyze -name "*.md" -exec sed -i 's|\.claude/skills/log-analyze/|skills/ascendc-log-analyze/|g' {} +

# skill-creator
find skills/skill-creator -name "*.md" -exec sed -i 's|\.claude/skills/skill-creator/|skills/skill-creator/|g' {} +
```

- [ ] **Step 3: Update external references in skills**

```bash
# scripts/ -> scripts/fusion_ops/ in all skill .md files
for d in skills/ascendc-whitebox-design skills/cannsim skills/ascendc-compile skills/ascendc-ttk skills/ascendc-perf-tuning skills/ascendc-precision-verify skills/gitcode skills/ascendc-log-analyze skills/skill-creator; do
  find $d -name "*.md" -exec sed -i 's|scripts/gate/|scripts/fusion_ops/gate/|g' {} +
  find $d -name "*.md" -exec sed -i 's|scripts/generate/|scripts/fusion_ops/generate/|g' {} +
  find $d -name "*.md" -exec sed -i 's|scripts/precision_test\.py|scripts/fusion_ops/precision_test.py|g' {} +
  find $d -name "*.md" -exec sed -i 's|scripts/validate_op\.py|scripts/fusion_ops/validate_op.py|g' {} +
  find $d -name "*.md" -exec sed -i 's|scripts/config\.py|scripts/fusion_ops/config.py|g' {} +
done
```

- [ ] **Step 4: Update shell scripts in skills**

```bash
grep -rn "scripts/\|docs/\|config\.yaml\|\.claude/" skills/cannsim/ skills/ascendc-ttk/ skills/ascendc-compile/ skills/gitcode/ --include="*.sh"
```

Update any hardcoded paths. Key: `config.yaml` in compile skill should reference `teams/ascendc-ascendc-fusion-ops-team/config.yaml`.

- [ ] **Step 5: Verify no old paths remain**

```bash
grep -rn "\.claude/skills/" skills/ascendc-whitebox-design/ skills/cannsim/ skills/ascendc-compile/ skills/ascendc-ttk/ skills/ascendc-perf-tuning/ skills/ascendc-precision-verify/ skills/gitcode/ skills/ascendc-log-analyze/ skills/skill-creator/
```
Expected: no matches.

- [ ] **Step 6: Commit**

```bash
git add skills/
git commit -m "fix(fusion-ops): update path references in all skill files"
```

---

### Task 15: Update path references in workflow files and knowledge files

**Files:**
- Modify: `teams/ascendc-ascendc-fusion-ops-team/references/workflows/*.md` (5 files)
- Modify: knowledge `.md` files with script path references

- [ ] **Step 1: Update workflow files**

```bash
grep -rn "agents/\|scripts/\|docs/\|\.claude/" teams/ascendc-ascendc-fusion-ops-team/references/workflows/
```

Apply same mapping as Task 11.

- [ ] **Step 2: Check knowledge files for script path references**

```bash
grep -rn "scripts/" docs/knowledge/ --include="*.md"
```

Update any `scripts/gate/`, `scripts/generate/` etc. to `scripts/fusion_ops/` equivalents.

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-ascendc-fusion-ops-team/references/workflows/ docs/knowledge/
git commit -m "fix(fusion-ops): update path references in workflows and knowledge files"
```

---

### Task 16: Update ARCHITECTURE.md, setup_guide.md, and README.md

**Files:**
- Modify: `teams/ascendc-ascendc-fusion-ops-team/ARCHITECTURE.md`
- Modify: `teams/ascendc-ascendc-fusion-ops-team/docs/setup_guide.md`
- Modify: `teams/ascendc-ascendc-fusion-ops-team/README.md`

- [ ] **Step 1: Update ARCHITECTURE.md**

This file describes the system layout. Update all directory references to the new structure:
- `agents/` → `agents/ascendc-fusion-ops/`
- `scripts/` → `scripts/fusion_ops/`
- `docs/dispatch_templates.md` → `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md`
- `.claude/skills/` → `skills/`
- etc.

- [ ] **Step 2: Update setup_guide.md**

Update script paths and config.yaml location references.

- [ ] **Step 3: Update README.md**

Update directory layout description and getting-started instructions.

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-ascendc-fusion-ops-team/
git commit -m "fix(fusion-ops): update ARCHITECTURE.md, setup_guide.md, README.md"
```

---

### Task 17: Update opencann-skills root files and .gitignore

**Files:**
- Modify: `AGENTS.md` (root)
- Modify: `.gitignore`

- [ ] **Step 1: Update root AGENTS.md**

Add `ascendc-ascendc-fusion-ops-team` to the team roster. Remove references to `ascendc-regbase-dev-team`.

- [ ] **Step 2: Update root CLAUDE.md if it exists**

```bash
grep -n "regbase" /mnt/workspace/code/opencann-skills/CLAUDE.md 2>/dev/null
```

Replace `scripts/regbase_harness/` → `scripts/fusion_ops/` and any other stale references.

- [ ] **Step 3: Check cross-team references**

```bash
grep -rn "regbase\|ascendc-regbase" teams/ascendc-kernel-dev-team/ teams/ascendc-ops-dev-team/ 2>/dev/null
```

Update any references to deleted directories.

- [ ] **Step 4: Update .gitignore**

Add patterns from ascendc-agent's .gitignore that are missing:

```
# Fusion-ops runtime artifacts
output/
config.yaml
*.bin
kernel_meta/
reviews/
.state/
```

- [ ] **Step 5: Commit**

```bash
git add AGENTS.md .gitignore
git add CLAUDE.md 2>/dev/null || true
git commit -m "fix(fusion-ops): update root files and .gitignore"
```

---

### Task 18: Final verification

- [ ] **Step 1: Check for any remaining old-style path references**

```bash
cd /mnt/workspace/code/opencann-skills

# Old agent paths (snake_case, no fusion-ops prefix)
grep -rn "agents/requirements_analyst\|agents/designer\.md\|agents/plan_writer\|agents/spec_reviewer\|agents/compile_debugger\|agents/precision_debugger\|agents/cross_reviewer\|agents/architect\.md" --include="*.md" --include="*.py" . | grep -v "docs/superpowers/"

# Old script paths (no fusion_ops prefix)
grep -rn "scripts/config\.py\|scripts/gate/\|scripts/generate/\|scripts/validate_op\.py\|scripts/precision_test\.py\|scripts/knowledge_match\.py" --include="*.md" --include="*.py" . | grep -v "docs/superpowers/" | grep -v "scripts/fusion_ops/"

# Old skill paths
grep -rn "\.claude/skills/" --include="*.md" --include="*.py" . | grep -v "docs/superpowers/"

# Old doc paths
grep -rn "docs/dispatch_templates\.md\|docs/workflows/" --include="*.md" --include="*.py" . | grep -v "docs/superpowers/" | grep -v "teams/ascendc-ascendc-fusion-ops-team/"

# Stale regbase references
grep -rn "regbase_harness\|ascendc-regbase-dev-team\|agents/regbase/" --include="*.md" --include="*.py" . | grep -v "docs/superpowers/"
```

Expected: no matches (all old paths updated).

- [ ] **Step 2: Verify directory structure**

```bash
echo "=== Teams ===" && ls teams/
echo "=== Agents ===" && ls agents/
echo "=== Agents/fusion-ops ===" && ls agents/ascendc-fusion-ops/
echo "=== Agents/fusion-ops/implementer ===" && ls agents/ascendc-fusion-ops/implementer/
echo "=== Skills ===" && ls skills/
echo "=== Scripts ===" && ls scripts/
echo "=== Docs ===" && ls docs/
echo "=== Knowledge ===" && ls docs/knowledge/
echo "=== Tests ===" && ls tests/
```

- [ ] **Step 3: Verify file counts**

```bash
echo "Agents: $(find agents/ascendc-fusion-ops -type f | wc -l) (expected: 20)"
echo "Knowledge: $(find docs/knowledge -type f | wc -l) (expected: 63)"
echo "Scripts: $(find scripts/fusion_ops -type f -not -name '*.pyc' -not -path '*__pycache__*' | wc -l)"
echo "Skills (new): $(ls -d skills/ascendc-whitebox-design skills/cannsim skills/ascendc-compile skills/ascendc-ttk skills/ascendc-perf-tuning skills/ascendc-precision-verify skills/gitcode skills/ascendc-log-analyze skills/skill-creator 2>/dev/null | wc -l) (expected: 9)"
echo "CANN docs: $(find docs/ascendc_dev_guide docs/op_dev_tool_guide -type f | wc -l) (expected: ~102)"
```

- [ ] **Step 4: Test Python imports**

```bash
cd /mnt/workspace/code/opencann-skills
python3 -c "
import sys; sys.path.insert(0, '.')
from scripts.fusion_ops.config import cfg
print('config loaded from:', cfg._CONFIG_PATH if hasattr(cfg, '_CONFIG_PATH') else 'OK')
from scripts.fusion_ops.gate import check
print('gate.check imported OK')
from scripts.fusion_ops.generate import skeleton
print('generate.skeleton imported OK')
print('All imports OK')
" 2>&1
```

- [ ] **Step 5: Final commit if any fixes needed**

```bash
git status
# Only commit if there are changes
git diff --cached --quiet && git diff --quiet || (git add -A && git commit -m "fix(fusion-ops): final verification fixes")
```
