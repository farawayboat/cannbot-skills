# Regbase Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Migrate ascendc-agent's regbase operator development workflow into opencann-skills as a self-contained component (1 Skill + 9 Agents + 1 Team + Python toolchain).

**Architecture:** Copy-and-adapt migration. Python scripts are copied then import-patched. Knowledge files are copied verbatim. Agent prompts are reformatted to opencann-skills YAML frontmatter convention. One new Team orchestrates the full 5-stage workflow with 6 programmatic gates.

**Tech Stack:** Python 3.8+, YAML frontmatter in Markdown, Bash

**Spec:** `docs/superpowers/specs/2026-03-25-regbase-migration-design.md`

**Source:** `/mnt/workspace/code/ascendc-agent`
**Target:** `/mnt/workspace/code/opencann-skills`

---

## Task 1: Create scripts/regbase_harness/ directory and copy Python files

**Files:**
- Create: `scripts/regbase_harness/__init__.py`
- Create: `scripts/regbase_harness/gate/__init__.py`
- Create: `scripts/regbase_harness/generate/__init__.py`
- Copy: All files listed in spec Section "Python Toolchain"

- [ ] **Step 1: Create directory structure**

```bash
cd /mnt/workspace/code/opencann-skills
mkdir -p scripts/regbase_harness/gate
mkdir -p scripts/regbase_harness/generate
mkdir -p scripts/regbase_harness/data
touch scripts/regbase_harness/__init__.py  # root __init__ is new (empty)
cp /mnt/workspace/code/ascendc-agent/scripts/gate/__init__.py scripts/regbase_harness/gate/__init__.py  # source is empty
cp /mnt/workspace/code/ascendc-agent/scripts/generate/__init__.py scripts/regbase_harness/generate/__init__.py  # source has imports
```

- [ ] **Step 2: Copy root-level Python scripts**

```bash
SRC=/mnt/workspace/code/ascendc-agent
DST=/mnt/workspace/code/opencann-skills/scripts/regbase_harness

cp "$SRC/scripts/config.py" "$DST/config.py"
cp "$SRC/config.example.yaml" "$DST/config.example.yaml"
cp "$SRC/scripts/env_check.py" "$DST/env_check.py"
cp "$SRC/scripts/knowledge_match.py" "$DST/knowledge_match.py"
cp "$SRC/scripts/validate_op.py" "$DST/validate_op.py"
cp "$SRC/scripts/precision_test.py" "$DST/precision_test.py"
```

- [ ] **Step 3: Copy gate/ scripts**

```bash
for f in check.py contracts.py completeness.py cross_stage.py build_verify.py compile_test.py lint_operator.py test_integrity.py; do
  cp "$SRC/scripts/gate/$f" "$DST/gate/$f"
done
```

- [ ] **Step 4: Copy generate/ scripts**

```bash
for f in skeleton.py golden.py smoke_cases.py unit_tests.py test_cases.py expected_inputs.py input_tracer.py pipeline.py; do
  cp "$SRC/scripts/generate/$f" "$DST/generate/$f"
done
```

- [ ] **Step 5: Copy data files**

```bash
cp "$SRC/scripts/data/operator_catalog.json" "$DST/data/operator_catalog.json"
```

- [ ] **Step 6: Verify file count**

```bash
find scripts/regbase_harness/ -type f | wc -l
```

Expected: ~26 files

- [ ] **Step 7: Commit**

```bash
git add scripts/regbase_harness/
git commit -m "feat(regbase): copy Python toolchain from ascendc-agent

Phase 0.1-0.2: Raw copy of gate/, generate/, config, knowledge_match,
validate_op, precision_test, and operator_catalog data.
Imports not yet adjusted."
```

---

## Task 2: Fix Python imports and config paths

**Files:**
- Modify: `scripts/regbase_harness/config.py` (PROJECT_ROOT)
- Modify: `scripts/regbase_harness/gate/check.py` (imports)
- Modify: All scripts with `from scripts.xxx` imports

- [ ] **Step 1: Fix config.py PROJECT_ROOT**

In `scripts/regbase_harness/config.py`, change:
```python
PROJECT_ROOT = Path(__file__).resolve().parent.parent
```
to:
```python
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent  # opencann-skills root
```

Also update the default knowledge path references to point to `skills/ascendc-regbase-dev/references/`.

- [ ] **Step 2: Find all absolute imports that need fixing**

```bash
cd /mnt/workspace/code/opencann-skills
grep -rn "from scripts\." scripts/regbase_harness/ | grep -v __pycache__
```

- [ ] **Step 3: Rewrite each import to relative**

For each file found in Step 2, replace:
- `from scripts.config import cfg` → `from .config import cfg` (for root-level scripts)
- `from scripts.config import cfg` → `from ..config import cfg` (for gate/ and generate/ scripts)
- `from scripts.gate.xxx import` → `from .xxx import` (within gate/)
- `from scripts.generate.xxx import` → `from .xxx import` (within generate/)

- [ ] **Step 4: Update knowledge_match.py default platform-dir**

Change the default `--platform-dir` argument to: `skills/ascendc-regbase-dev/references/`

- [ ] **Step 5: Update validate_op.py api_whitelist path**

Change the api_whitelist search path to: `skills/ascendc-regbase-dev/references/regbase/api_whitelist.md`

- [ ] **Step 6: Verify syntax — no import errors**

```bash
cd /mnt/workspace/code/opencann-skills
python -c "import ast; import pathlib; [ast.parse(p.read_text()) for p in pathlib.Path('scripts/regbase_harness').rglob('*.py')]"
```

Expected: No SyntaxError

- [ ] **Step 7: Commit**

```bash
git add scripts/regbase_harness/
git commit -m "feat(regbase): fix imports and config paths for regbase_harness

Phase 0.3: Rewrite all absolute imports to relative.
PROJECT_ROOT now resolves to opencann-skills root.
Default knowledge/whitelist paths point to ascendc-regbase-dev skill."
```

---

## Task 3: Create Skill knowledge base (references/)

**Files:**
- Create: `skills/ascendc-regbase-dev/references/` (all knowledge files)

- [ ] **Step 1: Create directory structure**

```bash
cd /mnt/workspace/code/opencann-skills
mkdir -p skills/ascendc-regbase-dev/references/regbase
```

- [ ] **Step 2: Copy platform-independent knowledge files**

```bash
SRC=/mnt/workspace/code/ascendc-agent/docs/knowledge
DST=/mnt/workspace/code/opencann-skills/skills/ascendc-regbase-dev/references

cp "$SRC/INDEX.md" "$DST/"
cp "$SRC/operator_classification.md" "$DST/"
cp "$SRC/ascendc_programming_guide.md" "$DST/"
cp "$SRC/process_cards.md" "$DST/"
cp "$SRC/requirements_question_checklist.md" "$DST/"
```

- [ ] **Step 3: Copy 950 platform-level knowledge files**

```bash
SRC950=/mnt/workspace/code/ascendc-agent/docs/knowledge/950

cp "$SRC950/hardware_spec.md" "$DST/"
cp "$SRC950/tiling_strategies.md" "$DST/"
cp "$SRC950/tiling_pattern_reduction.md" "$DST/"
cp "$SRC950/tiling_pattern_norm.md" "$DST/"
cp "$SRC950/tiling_pattern_loss.md" "$DST/"
cp "$SRC950/tiling_pattern_interpolation.md" "$DST/"
cp "$SRC950/tiling_pattern_index.md" "$DST/"
cp "$SRC950/tiling_checklist.md" "$DST/"
cp "$SRC950/coding_conventions.md" "$DST/"
cp "$SRC950/op_structure_guide_regbase.md" "$DST/"
cp "$SRC950/api_reference_host.md" "$DST/"
cp "$SRC950/performance_patterns.md" "$DST/"
cp "$SRC950/reduction_optimization.md" "$DST/"
cp "$SRC950/ops_math_build_guide.md" "$DST/"
```

- [ ] **Step 4: Copy regbase-specific knowledge files**

```bash
SRCR=/mnt/workspace/code/ascendc-agent/docs/knowledge/950/regbase
DSTR="$DST/regbase"

cp "$SRCR/api_reference.md" "$DSTR/"
cp "$SRCR/api_whitelist.md" "$DSTR/"
cp "$SRCR/kernel_code_patterns.md" "$DSTR/"
cp "$SRCR/tiling_manual.md" "$DSTR/"
cp "$SRCR/pitfalls_api.md" "$DSTR/"
cp "$SRCR/pitfalls_tiling.md" "$DSTR/"
cp "$SRCR/pitfalls_dtype.md" "$DSTR/"
cp "$SRCR/pitfalls_runtime.md" "$DSTR/"
cp "$SRCR/pitfalls_structure.md" "$DSTR/"
```

- [ ] **Step 5: Verify file count**

```bash
find skills/ascendc-regbase-dev/references/ -type f | wc -l
```

Expected: 28 files

- [ ] **Step 6: Commit**

```bash
git add skills/ascendc-regbase-dev/references/
git commit -m "feat(regbase): migrate knowledge base to skill references

Phase 1.3: Copy 28 knowledge files from ascendc-agent.
Platform-independent at root, regbase-specific under regbase/."
```

---

## Task 4: Write SKILL.md

**Files:**
- Create: `skills/ascendc-regbase-dev/SKILL.md`

- [ ] **Step 1: Write SKILL.md with 4 modes**

Create `skills/ascendc-regbase-dev/SKILL.md` with content:

```markdown
---
name: ascendc-regbase-dev
description: |
  Ascend950 regbase算子开发Harness工具集。包含4种模式：
  gate-check（程序化阶段门控）、validate-op（23项结构验证）、
  knowledge-route（精准知识路由）、skeleton-gen（骨架生成）。
  触发条件：算子开发流程中的门控检查、结构验证、知识路由、骨架生成。
---

# ascendc-regbase-dev

Ascend950 regbase模式算子开发的程序化Harness工具集。

## 模式1: gate-check（阶段门控）

**触发词**: "gate check", "阶段验证", "门控"

执行阶段转换时的程序化门控检查，返回确定性的 PASS/FAIL 结果。

**用法**:
\`\`\`bash
python scripts/regbase_harness/gate/check.py --stage={stage_name} [--spec {spec.json}] [--design {design.md}] [--repo {repo_path}]
\`\`\`

**stage 可选值**:
- `post_spec` — spec.json Schema 验证
- `post_design` — design.md vs spec.json 一致性
- `post_plan` — implementation_plan.md 完整性
- `post_compile` — 编译产物 (.o) 验证
- `post_implement` — 实现完整性检查
- `pre_test` — 测试环境验证

**返回**: exit 0 (PASS) / exit 1 (FAIL) + 错误详情到 stdout

## 模式2: validate-op（结构验证）

**触发词**: "验证算子", "结构检查", "跨文件一致性"

对算子目录执行 23 项跨文件一致性检查，可自动修复部分问题。

**用法**:
\`\`\`bash
python scripts/regbase_harness/validate_op.py {op_directory_path} [--fix]
\`\`\`

**返回**: 23 项检查结果报告 + 自动修复记录

## 模式3: knowledge-route（知识路由）

**触发词**: "知识匹配", "加载知识", 在调度子 Agent 前使用

从 spec.json/design.md 中提取关键词，匹配知识库中的相关章节，返回 Read() 指令列表。

**用法**:
\`\`\`bash
python scripts/regbase_harness/knowledge_match.py \
  --spec {spec.json} \
  --design {design.md} \
  --platform-dir skills/ascendc-regbase-dev/references/ \
  --agent {agent_name} \
  --top 5 \
  --format read_instructions
\`\`\`

**返回**: Top-N 匹配的知识章节文件路径 + 行范围，格式为 Read() 指令

## 模式4: skeleton-gen（骨架生成）

**触发词**: "生成骨架", "skeleton", "初始化算子目录"

根据 spec.json 和 design.md 生成算子骨架代码、golden 参考实现和冒烟测试用例。

**用法**:
\`\`\`bash
python scripts/regbase_harness/generate/pipeline.py \
  --spec {spec.json} \
  --design {design.md} \
  --target {ops_repo_path}
\`\`\`

**返回**: 生成的文件清单

## 知识库

本 Skill 的 `references/` 目录包含完整的 Ascend950 regbase 领域知识库：

- **根目录**: 平台无关知识（算子分类、编程指南、tiling 策略等）
- **regbase/**: regbase 专属知识（API 参考、白名单、pitfalls 系列、内核代码模式）

知识库通过 knowledge-route 模式进行精准路由，不需要全量加载。
```

- [ ] **Step 2: Verify SKILL.md YAML frontmatter is valid**

```bash
head -10 skills/ascendc-regbase-dev/SKILL.md
```

Expected: Valid YAML between `---` delimiters with `name` and `description` fields

- [ ] **Step 3: Commit**

```bash
git add skills/ascendc-regbase-dev/SKILL.md
git commit -m "feat(regbase): write SKILL.md with 4 operational modes

Phase 1.2: gate-check, validate-op, knowledge-route, skeleton-gen."
```

---

## Task 5: Verify knowledge_match.py works with new paths

**Files:**
- Test: `scripts/regbase_harness/knowledge_match.py`

- [ ] **Step 1: Run knowledge_match.py with --help**

```bash
cd /mnt/workspace/code/opencann-skills
python -m scripts.regbase_harness.knowledge_match --help
```

Expected: Usage/help text without import errors. This works because `regbase_harness` (underscore) is a valid Python package name.

- [ ] **Step 2: Verify references/ files have @keywords metadata**

```bash
grep -l "@keywords" skills/ascendc-regbase-dev/references/*.md skills/ascendc-regbase-dev/references/regbase/*.md 2>/dev/null | wc -l
```

Expected: Multiple files contain @keywords tags

- [ ] **Step 3: Commit (no changes — verification only)**

If any fixes were needed, commit them:
```bash
git add -A && git commit -m "fix(regbase): adjust knowledge_match paths for verification"
```

---

## Task 6: Migrate 9 Agents to agents/regbase/

**Files:**
- Create: `agents/regbase/` directory with 9 subdirectories
- Create: 9 agent `.md` files with YAML frontmatter
- Create: `agents/regbase/ascendc-regbase-op-implementer/references/` (5 files)

- [ ] **Step 1: Create directory structure**

```bash
cd /mnt/workspace/code/opencann-skills
mkdir -p agents/regbase/ascendc-regbase-req-analyst
mkdir -p agents/regbase/ascendc-regbase-op-designer
mkdir -p agents/regbase/ascendc-regbase-plan-writer
mkdir -p agents/regbase/ascendc-regbase-op-implementer/references
mkdir -p agents/regbase/ascendc-regbase-op-validator
mkdir -p agents/regbase/ascendc-regbase-spec-reviewer
mkdir -p agents/regbase/ascendc-regbase-cross-reviewer
mkdir -p agents/regbase/ascendc-regbase-compile-debugger
mkdir -p agents/regbase/ascendc-regbase-precision-debugger
```

- [ ] **Step 2: Migrate each agent**

For each agent, the migration process is:
1. Read source prompt from ascendc-agent
2. Prepend opencann-skills YAML frontmatter (`name`, `description`, `mode: subagent`, `permission`)
3. Replace all knowledge paths: `docs/knowledge/950/` → `skills/ascendc-regbase-dev/references/`
4. Replace `docs/knowledge/950/regbase/` → `skills/ascendc-regbase-dev/references/regbase/`
5. Write to target `agents/regbase/{name}/{name}.md`

**Agent mapping** (source → target):

| Source | Target |
|--------|--------|
| `ascendc-agent/agents/requirements_analyst.md` | `agents/regbase/ascendc-regbase-req-analyst/ascendc-regbase-req-analyst.md` |
| `ascendc-agent/agents/designer.md` | `agents/regbase/ascendc-regbase-op-designer/ascendc-regbase-op-designer.md` |
| `ascendc-agent/agents/plan_writer.md` | `agents/regbase/ascendc-regbase-plan-writer/ascendc-regbase-plan-writer.md` |
| `ascendc-agent/agents/implementer/main.md` | `agents/regbase/ascendc-regbase-op-implementer/ascendc-regbase-op-implementer.md` |
| `ascendc-agent/agents/validator.md` | `agents/regbase/ascendc-regbase-op-validator/ascendc-regbase-op-validator.md` |
| `ascendc-agent/agents/spec_reviewer.md` | `agents/regbase/ascendc-regbase-spec-reviewer/ascendc-regbase-spec-reviewer.md` |
| `ascendc-agent/agents/cross_reviewer.md` | `agents/regbase/ascendc-regbase-cross-reviewer/ascendc-regbase-cross-reviewer.md` |
| `ascendc-agent/agents/compile_debugger.md` | `agents/regbase/ascendc-regbase-compile-debugger/ascendc-regbase-compile-debugger.md` |
| `ascendc-agent/agents/precision_debugger.md` | `agents/regbase/ascendc-regbase-precision-debugger/ascendc-regbase-precision-debugger.md` |

**YAML frontmatter template** to prepend to each agent:

```yaml
---
name: ascendc-regbase-{role}
description: {one-line description from source agent}
mode: subagent
permission:
  edit: allow
  bash: allow
---
```

**Critical**: Do NOT add a `skills:` field. Agents must not hold any Skills.

- [ ] **Step 3: Copy implementer references**

```bash
SRC=/mnt/workspace/code/ascendc-agent/agents/implementer
DST=/mnt/workspace/code/opencann-skills/agents/regbase/ascendc-regbase-op-implementer/references

cp "$SRC/950_regbase.md" "$DST/"
cp "$SRC/pattern_foreach.md" "$DST/"
cp "$SRC/pattern_norm.md" "$DST/"
cp "$SRC/pattern_index.md" "$DST/"
cp "$SRC/pattern_loss_dag.md" "$DST/"
```

- [ ] **Step 4: Verify all agents have correct frontmatter**

```bash
for f in agents/regbase/*/ascendc-regbase-*.md; do
  echo "=== $f ==="
  head -8 "$f"
  echo ""
done
```

Expected: Each file starts with `---`, has `name:`, `mode: subagent`, and NO `skills:` field.

- [ ] **Step 5: Verify no old paths remain**

```bash
grep -rn "docs/knowledge/" agents/regbase/ | grep -v "ascendc-regbase-dev/references"
```

Expected: No output (all paths rewritten)

- [ ] **Step 6: Commit**

```bash
git add agents/regbase/
git commit -m "feat(regbase): migrate 9 agents with YAML frontmatter

Phase 2: All agents use mode: subagent, no skills.
Knowledge paths rewritten to skills/ascendc-regbase-dev/references/.
Implementer includes 5 pattern reference files."
```

---

## Task 7: Create Team AGENTS.md

**Files:**
- Create: `teams/ascendc-regbase-dev-team/AGENTS.md`

- [ ] **Step 1: Create directory**

```bash
mkdir -p teams/ascendc-regbase-dev-team/references
```

- [ ] **Step 2: Write AGENTS.md**

Create `teams/ascendc-regbase-dev-team/AGENTS.md` containing:
- YAML frontmatter: `name: ascendc-regbase-dev-team`, `mode: primary`, `skills: [ascendc-regbase-dev]`, `permission: external_directory: allow`
- Full 5-stage workflow with 6 gate checkpoints as specified in the design spec (Section "Team Design")
- Subagent dispatch instructions for all 9 agents
- Knowledge routing protocol: Team calls Skill → gets paths → writes into Task prompt
- Error recovery strategies for compilation and precision loops
- State management: output/{op}/ directory structure

Source reference: `ascendc-agent/CLAUDE.md` (MasterAgent prompt) + `ascendc-agent/docs/workflows/new_operator.md` + `ascendc-agent/docs/dispatch_templates.md`

The AGENTS.md should be a self-contained document that a Primary Agent can follow without needing to read any other file except the Skill and Agent definitions.

- [ ] **Step 3: Verify YAML frontmatter**

```bash
head -10 teams/ascendc-regbase-dev-team/AGENTS.md
```

Expected: Valid YAML with `mode: primary`, `skills: [ascendc-regbase-dev]`

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-regbase-dev-team/AGENTS.md
git commit -m "feat(regbase): write Team AGENTS.md with 5-stage workflow

Phase 3.2: Primary agent with 6 programmatic gates,
9 subagent dispatch, knowledge routing protocol."
```

---

## Task 8: Write Team references (dispatch templates, error handling, state mgmt)

**Files:**
- Create: `teams/ascendc-regbase-dev-team/references/new-operator-workflow.md`
- Create: `teams/ascendc-regbase-dev-team/references/dispatch-templates.md`
- Create: `teams/ascendc-regbase-dev-team/references/error-handling.md`
- Create: `teams/ascendc-regbase-dev-team/references/state-management.md`

- [ ] **Step 1: Write new-operator-workflow.md**

Adapt from `ascendc-agent/docs/workflows/new_operator.md`. Replace all agent names with regbase-prefixed names. Replace all knowledge paths. Remove references to DAG/910b modes.

- [ ] **Step 2: Write dispatch-templates.md**

Adapt from `ascendc-agent/docs/dispatch_templates.md`. Each template defines the Task prompt for one Subagent dispatch, including:
- Required file paths to pass
- Knowledge route output insertion point
- PLATFORM_DIR = `skills/ascendc-regbase-dev/references/`
- Expected output file

- [ ] **Step 3: Write error-handling.md**

Document:
- Compilation error recovery (max 10 rounds, escalation rules)
- Precision error recovery (max 10 rounds, lightweight summary protocol)
- API whitelist fast-fail (Grep confirm → op_issues.json → stop)
- Repeated pattern detection (2 consecutive identical fixes → escalate)

- [ ] **Step 4: Write state-management.md**

Document the output/{op}/ directory structure, file lifecycle (which step produces each file, immutability after gates), and op_issues.json shared read/write protocol.

- [ ] **Step 5: Commit**

```bash
git add teams/ascendc-regbase-dev-team/references/
git commit -m "feat(regbase): write Team reference documents

Phase 3.3: workflow, dispatch templates, error handling, state management."
```

---

## Task 9: Write quickstart.md and init.sh

**Files:**
- Create: `teams/ascendc-regbase-dev-team/quickstart.md`
- Create: `teams/ascendc-regbase-dev-team/init.sh`

- [ ] **Step 1: Write quickstart.md**

A brief getting-started guide covering:
1. Prerequisites (CANN 9.0+, ops-* repos, Python 3.8+, pyyaml)
2. Configuration (`cp scripts/regbase_harness/config.example.yaml config.yaml`, edit paths)
3. Start development (`cd teams/ascendc-regbase-dev-team && claude` or `opencode`)
4. Example first prompt: "帮我在 ascend950 上实现一个 leaky_relu 算子，支持 fp16/fp32"

- [ ] **Step 2: Write init.sh**

A setup script that:
1. Checks Python 3.8+ available
2. Checks pyyaml installed (`pip install pyyaml` if missing)
3. Copies config.example.yaml to project root if config.yaml doesn't exist
4. Runs env_check.py to verify CANN/repos

```bash
#!/bin/bash
set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "=== ascendc-regbase-dev-team init ==="

# Check Python
python3 -c "import sys; assert sys.version_info >= (3, 8)" 2>/dev/null || {
    echo "ERROR: Python 3.8+ required"; exit 1
}

# Check pyyaml
python3 -c "import yaml" 2>/dev/null || {
    echo "Installing pyyaml..."; pip install pyyaml
}

# Config
HARNESS="$ROOT_DIR/scripts/regbase_harness"
if [ ! -f "$ROOT_DIR/config.yaml" ]; then
    cp "$HARNESS/config.example.yaml" "$ROOT_DIR/config.yaml"
    echo "Created config.yaml from template. Please edit workspace paths."
fi

# Env check
python3 "$HARNESS/env_check.py" || echo "WARNING: Environment check found issues."

echo "=== Init complete ==="
```

- [ ] **Step 3: Make init.sh executable**

```bash
chmod +x teams/ascendc-regbase-dev-team/init.sh
```

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-regbase-dev-team/quickstart.md teams/ascendc-regbase-dev-team/init.sh
git commit -m "feat(regbase): add quickstart guide and init script

Phase 3.4: Setup instructions and initialization automation."
```

---

## Task 10: Final verification

**Files:** None (verification only)

- [ ] **Step 1: Verify zero modifications to existing files**

```bash
cd /mnt/workspace/code/opencann-skills
git diff HEAD~10 --name-only -- agents/ascendc-* skills/ascendc-api-* skills/ascendc-code-* skills/ascendc-custom-* skills/ascendc-docs-* skills/ascendc-env-* skills/ascendc-kernel-* skills/ascendc-npu-* skills/ascendc-performance-* skills/ascendc-precision-* skills/ascendc-runtime-* skills/ascendc-st-* skills/ascendc-task-* skills/ascendc-tiling-* skills/ascendc-ut-* skills/cann-* teams/ascendc-ops-* teams/kernel-* teams/ops-* AGENTS.md README.md
```

Expected: No output (no existing files modified)

- [ ] **Step 2: Verify complete file tree**

```bash
echo "=== Skill ===" && find skills/ascendc-regbase-dev/ -type f | wc -l
echo "=== Agents ===" && find agents/regbase/ -type f | wc -l
echo "=== Team ===" && find teams/ascendc-regbase-dev-team/ -type f | wc -l
echo "=== Scripts ===" && find scripts/regbase_harness/ -type f | wc -l
```

Expected: Skill ~29, Agents ~14, Team ~7, Scripts ~26 → Total ~76

- [ ] **Step 3: Verify no Skill-Subagent nesting**

```bash
grep -rn "^skills:" agents/regbase/
```

Expected: No output (no agent has a skills field)

- [ ] **Step 4: Verify Team only references ascendc-regbase-dev Skill**

```bash
grep "skills:" teams/ascendc-regbase-dev-team/AGENTS.md
```

Expected: Only `ascendc-regbase-dev` listed

- [ ] **Step 5: Final commit (if any fixes needed)**

```bash
git add -A && git status
# Only commit if there are changes
git diff --cached --quiet || git commit -m "fix(regbase): final verification fixes"
```
