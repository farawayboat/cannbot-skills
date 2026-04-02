# Prompt System Overhaul V2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rewrite 8 agent prompts as self-contained system prompts with inline shared sections, add consistency lint, simplify dispatch, and update init.sh for Claude Code agent registration.

**Architecture:** Each agent gets a single `ascendc-fusion-ops-*.md` file containing the full S1-S8 structure with shared behavior/discipline sections copied inline. A lint test ensures shared sections stay in sync. Dispatch templates are merged into workflow files. init.sh creates symlinks for Claude Code native agent loading.

**Spec:** `docs/superpowers/specs/2026-04-02-prompt-system-overhaul-v2-design.md`

**Key paths:**
- Current agent prompts: `agents/ascendc-fusion-ops/*.md` (8 files, 98-1168 lines each)
- New agent prompts: `agents/ascendc-fusion-ops/ascendc-fusion-ops-*.md` (8 self-contained files)
- Dispatch templates: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md` (904 lines, to be deleted)
- Workflows: `teams/ascendc-ascendc-fusion-ops-team/references/workflows/`
- MasterAgent: `teams/ascendc-ascendc-fusion-ops-team/CLAUDE.md` (226 lines)
- Init script: `teams/ascendc-ascendc-fusion-ops-team/references/setup/init.sh` (126 lines)
- Tests: `tests/fusion_ops/`

**Execution order:** Lint first (validates all subsequent work), then architect (smallest agent, sets pattern), then remaining agents in ascending size, then dispatch/workflow/CLAUDE.md updates last.

---

### Task 1: Write consistency lint test

**Files:**
- Create: `tests/fusion_ops/test_agent_consistency.py`

- [ ] **Step 1: Write the test file**

```python
#!/usr/bin/env python3
"""Check shared sections (S2, S3) are identical across all fusion-ops agent prompts.

Usage:
    pytest tests/fusion_ops/test_agent_consistency.py -v
    python tests/fusion_ops/test_agent_consistency.py --fix   # sync from first file
"""

import re
import sys
from glob import glob
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
AGENTS_DIR = PROJECT_ROOT / "agents" / "fusion-ops"
AGENT_GLOB = "ascendc-fusion-ops-*.md"

SHARED_SECTIONS = ["S2. 行为准则", "S3. 通用纪律"]


def extract_section(content: str, section_header: str) -> str:
    """Extract content of a ## section by header prefix."""
    pattern = rf"(## {re.escape(section_header)}.*?)(?=\n## |\Z)"
    match = re.search(pattern, content, re.DOTALL)
    if not match:
        return ""
    return match.group(1).strip()


def get_agent_files() -> list[Path]:
    files = sorted(AGENTS_DIR.glob(AGENT_GLOB))
    assert len(files) >= 2, f"Expected >=2 agent files, found {len(files)}"
    return files


@pytest.mark.parametrize("section", SHARED_SECTIONS)
def test_shared_section_consistent(section):
    """All agent files must have identical content for shared sections."""
    files = get_agent_files()
    baseline_file = files[0]
    baseline = extract_section(baseline_file.read_text(), section)
    assert baseline, f"{baseline_file.name} is missing section '{section}'"

    for f in files[1:]:
        content = extract_section(f.read_text(), section)
        assert content == baseline, (
            f"{f.name} has different '{section}' than {baseline_file.name}"
        )


def fix_shared_sections():
    """Sync shared sections from first agent file to all others."""
    files = get_agent_files()
    baseline_file = files[0]
    baseline_content = baseline_file.read_text()

    for section in SHARED_SECTIONS:
        baseline_section = extract_section(baseline_content, section)
        if not baseline_section:
            print(f"WARNING: {baseline_file.name} missing '{section}', skipping")
            continue

        for f in files[1:]:
            original = f.read_text()
            current = extract_section(original, section)
            if current == baseline_section:
                continue
            if not current:
                print(f"WARNING: {f.name} missing '{section}', skipping")
                continue
            updated = original.replace(current, baseline_section)
            f.write_text(updated)
            print(f"FIXED: {f.name} '{section}'")


if __name__ == "__main__":
    if "--fix" in sys.argv:
        fix_shared_sections()
    else:
        pytest.main([__file__, "-v"])
```

- [ ] **Step 2: Verify test can run (should find 0 agent files and skip)**

```bash
cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_agent_consistency.py -v 2>&1 | tail -5
```

Expected: tests skipped or error about <2 agent files (none exist yet).

- [ ] **Step 3: Commit**

```bash
git add tests/fusion_ops/test_agent_consistency.py
git commit -m "test: add agent prompt shared section consistency check"
```

---

### Task 2: Rewrite architect.md (smallest agent — sets the pattern)

This is the first agent rewrite. It sets the S1-S8 template that all subsequent tasks follow.

**Files:**
- Read: `agents/ascendc-fusion-ops/architect.md` (98 lines — current)
- Create: `agents/ascendc-fusion-ops/ascendc-fusion-ops-architect.md`

- [ ] **Step 1: Read current architect.md**

Read `agents/ascendc-fusion-ops/architect.md` in full. Note existing content to preserve in S5 (workflow) and S6 (output format).

- [ ] **Step 2: Write ascendc-fusion-ops-architect.md with full S1-S8 structure**

Structure:
- **Frontmatter**: `name: ascendc-fusion-ops-architect`, `description`, `disallowedTools: Edit, Write, NotebookEdit, Bash`
- **S1**: Role (系统变更审查者) + boundaries (❌ 不修改代码, ❌ 不修改 spec/design, ❌ 不执行编译/测试) + invocation context
- **S2**: Copy the shared behavior section verbatim from spec Module 3 (输出风格 + 如实汇报 + 结构化证据 + 错误处理 + 代码约束 + 模型校准)
- **S3**: Copy the shared discipline section verbatim from spec Module 3 (HARD-GATE + Red Flags + 思维拦截表 + op_issues 协议)
- **S4**: Shared resource protocol (Path-Only, 启动步骤, PLATFORM_DIR, knowledge_match.py). Agent supplement: "本 Agent 不使用知识检索协议（系统变更审查不涉及平台知识文件）"
- **S5**: Restructure current review dimensions into workflow steps (from existing architect.md)
- **S6**: Define JSON output format for `reviews/review_N.json` (formalize the currently informal output)
- **S7**: Agent-specific discipline — HARD-GATE (must Read all changed files before reviewing), Red Flags (scope creep), Rationalizations table (≥3 entries)
- **S8**: Not needed for architect

- [ ] **Step 3: Verify S1-S7 structure present**

Read the file, confirm all 7 required sections exist with `## S1.` through `## S7.` headings.

- [ ] **Step 4: Commit**

```bash
git add agents/ascendc-fusion-ops/ascendc-fusion-ops-architect.md
git commit -m "feat(prompts): add self-contained ascendc-fusion-ops-architect.md (S1-S7)"
```

---

### Task 3: Rewrite cross-reviewer.md (238 lines)

**Files:**
- Read: `agents/ascendc-fusion-ops/cross-reviewer.md`
- Create: `agents/ascendc-fusion-ops/ascendc-fusion-ops-cross-reviewer.md`

- [ ] **Step 1: Read current file, write ascendc-fusion-ops-cross-reviewer.md**

- **Frontmatter**: `disallowedTools: Edit, Write, NotebookEdit`
- **S1**: Role + boundaries from existing section 1
- **S2**: Copy shared behavior verbatim from ascendc-fusion-ops-architect.md S2
- **S3**: Copy shared discipline verbatim from ascendc-fusion-ops-architect.md S3
- **S4**: Shared resource protocol + agent supplement (knowledge_match.py `--agent cross_reviewer`)
- **S5**: Preserve existing sections 3-5 (审查方法论, design_review mode, code_review mode) as-is
- **S6**: Preserve existing JSON output format
- **S7**: Restructure existing discipline/rationalizations

- [ ] **Step 2: Run lint to verify S2/S3 match architect**

```bash
python -m pytest tests/fusion_ops/test_agent_consistency.py -v
```

Expected: PASS (S2 and S3 identical to architect).

- [ ] **Step 3: Commit**

```bash
git add agents/ascendc-fusion-ops/ascendc-fusion-ops-cross-reviewer.md
git commit -m "feat(prompts): add self-contained ascendc-fusion-ops-cross-reviewer.md"
```

---

### Task 4: Rewrite spec-reviewer.md (349 lines)

**Files:**
- Read: `agents/ascendc-fusion-ops/spec-reviewer.md`
- Create: `agents/ascendc-fusion-ops/ascendc-fusion-ops-spec-reviewer.md`

- [ ] **Step 1: Read current file, write ascendc-fusion-ops-spec-reviewer.md**

- **Frontmatter**: `disallowedTools: Edit, Write, NotebookEdit, Bash`
- **S1-S4**: Same pattern as Tasks 2-3. S2/S3 copied from architect.
- **S5**: Preserve 审查模式 (phase1_lite vs full) and 8-check workflow — core logic unchanged
- **S6**: Preserve `spec_review.json` output format
- **S7**: Restructure existing HARD-GATE, Red Flags, Rationalizations
- **S8**: Add condition: `review_mode == "phase1_lite"` → only Check 3, 7, 8

- [ ] **Step 2: Run lint**

- [ ] **Step 3: Commit**

```bash
git add agents/ascendc-fusion-ops/ascendc-fusion-ops-spec-reviewer.md
git commit -m "feat(prompts): add self-contained ascendc-fusion-ops-spec-reviewer.md"
```

---

### Task 5: Rewrite compile-debugger.md (347 lines)

**Files:**
- Read: `agents/ascendc-fusion-ops/compile-debugger.md`
- Create: `agents/ascendc-fusion-ops/ascendc-fusion-ops-compile-debugger.md`

- [ ] **Step 1: Read current file, write ascendc-fusion-ops-compile-debugger.md**

- **Frontmatter**: no disallowedTools (needs Edit/Write/Bash to fix code)
- **S1-S4**: Same pattern. S2/S3 from architect.
- **S5**: Preserve diagnostic protocol, decision tree, error classification, phase parameters — don't change logic, only restructure headings
- **S6**: Preserve `debug_report.md` output format
- **S7**: Restructure existing HARD-GATE and Red Flags + add Rationalizations

- [ ] **Step 2: Diff S5 against original to verify no logic lost**

- [ ] **Step 3: Run lint, commit**

```bash
git add agents/ascendc-fusion-ops/ascendc-fusion-ops-compile-debugger.md
git commit -m "feat(prompts): add self-contained ascendc-fusion-ops-compile-debugger.md"
```

---

### Task 6: Rewrite precision-debugger.md (406 lines)

**Files:**
- Read: `agents/ascendc-fusion-ops/precision-debugger.md`
- Create: `agents/ascendc-fusion-ops/ascendc-fusion-ops-precision-debugger.md`

- [ ] **Step 1: Read current file, write ascendc-fusion-ops-precision-debugger.md**

- **Frontmatter**: no disallowedTools
- **S5**: Preserve diagnostic protocol, 6 precision error categories, failure_origin classification — don't change logic
- **S6**: Preserve `precision_debug_report.md` format
- **S7**: Restructure existing HARD-GATE and Red Flags

- [ ] **Step 2: Run lint, commit**

```bash
git add agents/ascendc-fusion-ops/ascendc-fusion-ops-precision-debugger.md
git commit -m "feat(prompts): add self-contained ascendc-fusion-ops-precision-debugger.md"
```

---

### Task 7: Rewrite validator.md (559 lines)

**Files:**
- Read: `agents/ascendc-fusion-ops/validator.md`
- Create: `agents/ascendc-fusion-ops/ascendc-fusion-ops-validator.md`

- [ ] **Step 1: Read current file, write ascendc-fusion-ops-validator.md**

- **Frontmatter**: `disallowedTools: Edit, Write, NotebookEdit`
- **S5**: Preserve 5-phase verification flow and 40+ cross-file checks — don't change logic
- **S6**: Preserve validation report format
- **S7**: Restructure existing constraints

- [ ] **Step 2: Run lint, commit**

```bash
git add agents/ascendc-fusion-ops/ascendc-fusion-ops-validator.md
git commit -m "feat(prompts): add self-contained ascendc-fusion-ops-validator.md"
```

---

### Task 8: Rewrite implementer/main.md (786 lines)

**Files:**
- Read: `agents/ascendc-fusion-ops/implementer/main.md`
- Create: `agents/ascendc-fusion-ops/ascendc-fusion-ops-implementer.md`

- [ ] **Step 1: Read current file, write ascendc-fusion-ops-implementer.md**

- **Frontmatter**: no disallowedTools
- **S5**: Preserve 单 Task 执行模式 and 执行流程
- **S6**: Preserve 返回格式
- **S7**: Move 4 CRITICAL RULES here as HARD-GATEs + add Rationalizations
- **S8**: Preserve conditional module loading (platform + pattern modules) exactly as-is

- [ ] **Step 2: Verify S8 lists all modules**

Check S8 lists: 910b.md, 950-regbase.md, 950-dag.md, dual-platform.md, and all pattern-*.md files with their trigger conditions.

- [ ] **Step 3: Run lint, commit**

```bash
git add agents/ascendc-fusion-ops/ascendc-fusion-ops-implementer.md
git commit -m "feat(prompts): add self-contained ascendc-fusion-ops-implementer.md"
```

---

### Task 9: Rewrite tester.md (1168 lines — largest)

**Files:**
- Read: `agents/ascendc-fusion-ops/tester.md`
- Create: `agents/ascendc-fusion-ops/ascendc-fusion-ops-tester.md`

- [ ] **Step 1: Read current file in full, identify duplicated sections**

Map which parts are: duplicated resource/knowledge protocol (to remove), core workflow (to keep in S5), output format (S6).

- [ ] **Step 2: Write ascendc-fusion-ops-tester.md**

- **S5**: Preserve test method selection, execution phases (Pre-flight/Post-verify/Provenance), Phase 1-4 workflow. Tighten structure.
- **S6**: Preserve `precision_report.json` format
- **S7**: Restructure constraints into HARD-GATE/Red Flags/Rationalizations

- [ ] **Step 3: Verify line count reduction**

New file should be significantly shorter than 1168 lines (duplicated protocol removed). If not, something wasn't properly deduplicated.

- [ ] **Step 4: Run lint, commit**

```bash
git add agents/ascendc-fusion-ops/ascendc-fusion-ops-tester.md
git commit -m "feat(prompts): add self-contained ascendc-fusion-ops-tester.md"
```

---

### Task 10: Smoke test — verify M1 milestone (architect + validator)

This is the first verification checkpoint. Two agents are ready: one read-only with disallowedTools (architect), one read-only without Bash (validator).

- [ ] **Step 1: Run full lint suite**

```bash
python -m pytest tests/fusion_ops/test_agent_consistency.py -v
```

Expected: all PASS, S2/S3 consistent across all 8 files.

- [ ] **Step 2: Verify all 8 files have S1-S7 headers**

```bash
for f in agents/ascendc-fusion-ops/ascendc-fusion-ops-*.md; do
    echo "=== $(basename $f) ==="
    grep -c "^## S[1-8]\." "$f"
done
```

Expected: each file has 7 or 8 matches (S8 optional).

- [ ] **Step 3: Verify frontmatter format**

```bash
for f in agents/ascendc-fusion-ops/ascendc-fusion-ops-*.md; do
    head -5 "$f"
    echo "---"
done
```

Expected: each file starts with `---\nname: ascendc-fusion-ops-*\ndescription: ...`.

- [ ] **Step 4: Commit (no changes expected, just verification)**

---

### Task 11: Delete old agent files

**Files:**
- Delete: `agents/ascendc-fusion-ops/architect.md`
- Delete: `agents/ascendc-fusion-ops/compile-debugger.md`
- Delete: `agents/ascendc-fusion-ops/cross-reviewer.md`
- Delete: `agents/ascendc-fusion-ops/spec-reviewer.md`
- Delete: `agents/ascendc-fusion-ops/precision-debugger.md`
- Delete: `agents/ascendc-fusion-ops/tester.md`
- Delete: `agents/ascendc-fusion-ops/validator.md`
- Delete: `agents/ascendc-fusion-ops/implementer/main.md`

- [ ] **Step 1: Delete old files**

```bash
git rm agents/ascendc-fusion-ops/architect.md agents/ascendc-fusion-ops/compile-debugger.md \
  agents/ascendc-fusion-ops/cross-reviewer.md agents/ascendc-fusion-ops/spec-reviewer.md \
  agents/ascendc-fusion-ops/precision-debugger.md agents/ascendc-fusion-ops/tester.md \
  agents/ascendc-fusion-ops/validator.md agents/ascendc-fusion-ops/implementer/main.md
```

- [ ] **Step 2: Verify implementer/ conditional modules still exist**

```bash
ls agents/ascendc-fusion-ops/implementer/
```

Expected: 910b.md, 950-regbase.md, 950-dag.md, dual-platform.md, pattern-*.md still present.

- [ ] **Step 3: Commit**

```bash
git commit -m "chore: remove old agent prompts replaced by ascendc-fusion-ops-*.md"
```

---

### Task 12: Merge dispatch-templates into workflow files

**Files:**
- Read: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md` (904 lines)
- Modify: `teams/ascendc-ascendc-fusion-ops-team/references/workflows/new_operator.md`
- Modify: `teams/ascendc-ascendc-fusion-ops-team/references/workflows/modify_operator.md`

- [ ] **Step 1: Read dispatch-templates.md, map each template to workflow Step**

Map sections to target:
- 资料搜集模板 (5 templates) → new_operator.md Step 2.1
- Phase 1 实现 → new_operator.md Step 3a
- Phase 2 实现 → new_operator.md Step 3b
- Review chain → new_operator.md Step 4
- Validation → new_operator.md Step 4
- Testing → new_operator.md Step 5
- Precision debug loop → new_operator.md Step 6

- [ ] **Step 2: Read new_operator.md, embed dispatch info at each Step**

For each Step, replace "参考 dispatch-templates.md" with inline dispatch info:
```markdown
**调度**：ascendc-fusion-ops-{agent}
**传入**：{list of params from template}
**完成判定**：{how to check output}
```

Keep template variable placeholders (`{op_name}`, `{PLATFORM_DIR}`, etc.) intact.

- [ ] **Step 3: Update modify_operator.md similarly**

- [ ] **Step 4: Verify no remaining references to dispatch-templates.md**

```bash
grep -r "dispatch-templates.md" teams/ascendc-ascendc-fusion-ops-team/
```

Expected: no matches (except possibly this plan file).

- [ ] **Step 5: Commit (keep dispatch-templates.md for now)**

```bash
git add teams/ascendc-ascendc-fusion-ops-team/references/workflows/
git commit -m "refactor: embed dispatch info into workflow files"
```

---

### Task 13: Update CLAUDE.md — add dispatch behavior + interactive markers

**Files:**
- Modify: `teams/ascendc-ascendc-fusion-ops-team/CLAUDE.md`

- [ ] **Step 1: Read current CLAUDE.md**

- [ ] **Step 2: Add 调度行为准则 section**

Insert after "关键规则" section, content from spec Module 7:
- 调度前（confirm platform, artifacts exist）
- 调度时（platform-specific method, pass paths only）
- 子 Agent 返回后（check output, handle FAIL）
- 错误处理（max 2 retries）

- [ ] **Step 3: Add `<!-- INTERACTIVE_ONLY_BEGIN/END -->` markers**

Wrap interactive-only content:
- "每个 Agent 完成后展示摘要，确认后再调用下一个" passage
- AskUserQuestion references
- Model tier table (if interactive-only)

- [ ] **Step 4: Update dispatch-templates references**

Replace references to `dispatch-templates.md` with "参考当前 Step 的 workflow 文件中的调度信息".

- [ ] **Step 5: Add Claude Code dispatch instructions**

Add a note explaining subagent_type usage:
```markdown
### Claude Code 调度方式
运行 `init.sh` 后，子 Agent 已注册到 `.claude/agents/`，使用 subagent_type 调度：
Agent(subagent_type="ascendc-fusion-ops-{name}", prompt="任务上下文")
```

- [ ] **Step 6: Commit**

```bash
git add teams/ascendc-ascendc-fusion-ops-team/CLAUDE.md
git commit -m "feat: add dispatch behavior rules and interactive markers to CLAUDE.md"
```

---

### Task 14: Write gen_agent_md.py and regenerate agent.md

**Files:**
- Create: `scripts/fusion_ops/gen_agent_md.py`
- Modify: `teams/ascendc-ascendc-fusion-ops-team/agent.md` (regenerated)

- [ ] **Step 1: Read CLAUDE.md and agent.md, catalog differences**

Identify every difference — these become the transformation rules:
- `<!-- INTERACTIVE_ONLY_BEGIN -->` ... `<!-- INTERACTIVE_ONLY_END -->` blocks → delete
- Add headless mode header

- [ ] **Step 2: Write gen_agent_md.py**

```python
#!/usr/bin/env python3
"""Generate agent.md from CLAUDE.md by removing interactive-only content."""
import re
from pathlib import Path

TEAM_DIR = Path(__file__).resolve().parent.parent.parent / "teams" / "ascendc-ascendc-fusion-ops-team"

def generate():
    source = (TEAM_DIR / "CLAUDE.md").read_text()
    # Remove INTERACTIVE_ONLY blocks
    output = re.sub(
        r"<!-- INTERACTIVE_ONLY_BEGIN -->.*?<!-- INTERACTIVE_ONLY_END -->\n?",
        "", source, flags=re.DOTALL,
    )
    # Replace title with headless variant
    output = output.replace(
        "# Ascend C 算子开发多智能体系统",
        "# Ascend C 算子开发多智能体系统（Headless 模式）\n\n"
        "> **全自动模式**：本会话为无人值守运行，使用默认值，不需要用户确认。",
        1,
    )
    header = "<!-- Auto-generated from CLAUDE.md by gen_agent_md.py. Do not edit manually. -->\n"
    (TEAM_DIR / "agent.md").write_text(header + output)
    print(f"Generated {TEAM_DIR / 'agent.md'}")

if __name__ == "__main__":
    generate()
```

- [ ] **Step 3: Run and diff**

```bash
python scripts/fusion_ops/gen_agent_md.py
git diff teams/ascendc-ascendc-fusion-ops-team/agent.md
```

Verify differences are only the expected transformations.

- [ ] **Step 4: Commit**

```bash
git add scripts/fusion_ops/gen_agent_md.py teams/ascendc-ascendc-fusion-ops-team/agent.md
git commit -m "feat: add gen_agent_md.py for CLAUDE.md → agent.md sync"
```

---

### Task 15: Update init.sh — add Agent registration

**Files:**
- Modify: `teams/ascendc-ascendc-fusion-ops-team/references/setup/init.sh`

- [ ] **Step 1: Read current init.sh**

- [ ] **Step 2: Add Agent registration block before the final success message**

```bash
# --- 3. Agent 注册（Claude Code 专用）---
echo ""
echo "注册 Agent..."
CLAUDE_AGENTS_DIR="$PROJ_ROOT/.claude/agents"
AGENT_SOURCE_DIR="$PROJ_ROOT/agents/ascendc-fusion-ops"

mkdir -p "$CLAUDE_AGENTS_DIR"
LINKED=0
for agent_file in "$AGENT_SOURCE_DIR"/ascendc-fusion-ops-*.md; do
    [ -f "$agent_file" ] || continue
    target="$CLAUDE_AGENTS_DIR/$(basename "$agent_file")"
    ln -sf "$agent_file" "$target"
    echo "  linked $(basename "$agent_file")"
    LINKED=$((LINKED + 1))
done
echo "  $LINKED agents registered to .claude/agents/"
```

- [ ] **Step 3: Test init.sh (dry run check)**

```bash
bash -n teams/ascendc-ascendc-fusion-ops-team/references/setup/init.sh
```

Expected: no syntax errors.

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-ascendc-fusion-ops-team/references/setup/init.sh
git commit -m "feat: add Agent registration to init.sh for Claude Code"
```

---

### Task 16: Delete dispatch-templates.md and final verification

**Files:**
- Delete: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md`

- [ ] **Step 1: Verify no remaining references**

```bash
grep -r "dispatch-templates" teams/ascendc-ascendc-fusion-ops-team/ agents/ --include="*.md" | grep -v "superpowers"
```

Expected: no matches.

- [ ] **Step 2: Delete**

```bash
git rm teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md
```

- [ ] **Step 3: Run full test suite**

```bash
./tests/run-tests.sh --fast
```

Expected: all tests pass including new agent consistency test.

- [ ] **Step 4: Final commit**

```bash
git commit -m "chore: remove dispatch-templates.md, prompt overhaul complete"
```
