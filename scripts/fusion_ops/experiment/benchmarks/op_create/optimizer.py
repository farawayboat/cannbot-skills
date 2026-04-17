"""Experiment optimizer for the op_create benchmark.

Reads analysis.json, runs the optimizer agent to produce an optimization plan,
then classifies and executes the plan items:
  - auto_apply items: executed directly (idempotent file modifications)
  - needs_review items: written to reviews/ for human review

Usage (programmatic):
    from scripts.fusion_ops.experiment.benchmarks.op_create.optimizer import optimize_experiment
    result = optimize_experiment(experiment, analysis_path, dry_run=True)

Usage (CLI):
    python -m scripts.experiment optimize experiment.json [--dry-run] [--auto-only]
"""

from __future__ import annotations

import json
import os
import py_compile
import re
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

from scripts.fusion_ops.config import cfg

PROJECT_ROOT = cfg.project_root
OUTPUT_DIR = cfg.output_dir
LOGS_DIR = PROJECT_ROOT / "logs" / "optimizer"

# Files the optimizer agent should read for context
SYSTEM_CONFIG_FILES = [
    "scripts/fusion_ops/generate/expected_inputs.py",
    "scripts/fusion_ops/gate/check.py",
]

# Claude settings for optimizer agent
OPTIMIZER_MODEL = "claude-opus-4-6"
OPTIMIZER_TIMEOUT = 1800  # 30 minutes
OPTIMIZER_MAX_TURNS = 60
CLAUDE_ALLOWED_TOOLS = "Read,Write,Edit,Bash,Glob,Grep"


def optimize_experiment(
    experiment,
    analysis_path: Path,
    *,
    dry_run: bool = False,
    auto_only: bool = False,
    apply_reviewed: bool = False,
    ops: list | None = None,
    gen_results: dict | None = None,
    snapshot: FileSnapshot | None = None,
) -> dict:
    """Dispatch optimizer agent and execute its plan.

    Args:
        experiment: Experiment manifest object.
        analysis_path: Path to analysis.json.
        dry_run: If True, only generate plan without executing.
        auto_only: If True, skip needs_review items entirely.
        ops: Operator list for anti-overfit filter. If None, filter is skipped.
        gen_results: Generation results dict for anti-overfit filter.
        snapshot: FileSnapshot to capture files before modification.
            If provided, each auto_apply target is captured before write.

    Returns:
        Optimization record dict.
    """
    exp_dir = OUTPUT_DIR / "experiments" / experiment.experiment_id
    exp_dir.mkdir(parents=True, exist_ok=True)

    plan_path = exp_dir / "optimization_plan.json"

    # 1. If --apply-reviewed and plan already exists, reuse it (skip agent call)
    if apply_reviewed and plan_path.exists():
        print(f"  Reusing existing plan: {plan_path}")
        with open(plan_path) as f:
            plan = json.load(f)
    else:
        # Run optimizer agent
        print(f"  Running optimizer agent (backend: claude/opus)...")
        plan = _run_optimizer_agent(experiment, analysis_path)

        if not plan:
            print("  Optimizer agent produced no plan.")
            return {"status": "no_plan", "experiment_id": experiment.experiment_id}

        # Save plan with versioning (don't overwrite previous plans)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        versioned_plan_path = exp_dir / f"optimization_plan_{ts}.json"
        with open(versioned_plan_path, "w") as f:
            json.dump(plan, f, indent=2, ensure_ascii=False)
        # Also write latest as optimization_plan.json for easy access
        with open(plan_path, "w") as f:
            json.dump(plan, f, indent=2, ensure_ascii=False)
        print(f"  Plan written to {versioned_plan_path}")

    # 2a. Anti-overfit filter (only when ops and gen_results provided)
    downgraded = []
    if ops and gen_results:
        plan, downgraded = _anti_overfit_filter(plan, ops, gen_results)
        if downgraded:
            print(f"  Anti-overfit filter: {len(downgraded)} item(s) downgraded:")
            for d in downgraded:
                print(f"    ↓ Item {d.get('id', '?')} ({d.get('change_type')}): "
                      f"{d.get('downgrade_reason')}")

    # 2. Classify items
    items = plan.get("items", [])
    auto_items = [i for i in items if i.get("safety") == "auto_apply"]
    review_items = [i for i in items if i.get("safety") == "needs_review"]

    print(f"  Plan: {len(auto_items)} auto_apply, {len(review_items)} needs_review")

    applied = []
    skipped = []

    # 3. Execute auto_apply items
    if dry_run:
        print("  [dry-run] Skipping execution.")
        skipped = auto_items
    else:
        for item in auto_items:
            # Capture snapshot before modification
            if snapshot:
                target_file = _resolve_target_file(item)
                if target_file and target_file.exists():
                    snapshot.capture(target_file)

            success = _apply_item(item)
            if success:
                applied.append(item)
                print(f"    Applied: {item.get('change_type')} -> {item.get('target_file')}")
            else:
                skipped.append(item)
                print(f"    Skipped (failed): {item.get('change_type')} -> {item.get('target_file')}")

    # 3b. Execute needs_review items if --apply-reviewed
    if apply_reviewed and review_items and not dry_run:
        print(f"  Executing {len(review_items)} needs_review item(s)...")
        for item in review_items:
            if snapshot:
                target_file = _resolve_target_file(item)
                if target_file and target_file.exists():
                    snapshot.capture(target_file)

            success = _apply_item(item)
            if success:
                applied.append(item)
                print(f"    Applied (reviewed): {item.get('change_type')} -> {item.get('target_file')}")
            else:
                skipped.append(item)
                print(f"    Skipped (failed): {item.get('change_type')} -> {item.get('target_file')}")

    # 4. Write proposals for needs_review items (unless already applied)
    proposals_written = []
    if review_items and not auto_only and not apply_reviewed:
        proposals_written = _write_proposals(review_items, experiment.experiment_id)
        print(f"  Wrote {len(proposals_written)} proposal(s) to reviews/")

    # 5. Record
    record = {
        "experiment_id": experiment.experiment_id,
        "timestamp": datetime.now().isoformat(),
        "analysis_source": str(analysis_path),
        "dry_run": dry_run,
        "auto_only": auto_only,
        "total_items": len(items),
        "applied": [_item_summary(i) for i in applied],
        "skipped": [_item_summary(i) for i in skipped],
        "downgraded": [_item_summary(i) | {"reason": i.get("downgrade_reason", "")}
                       for i in downgraded],
        "proposals": [str(p) for p in proposals_written],
        "review_items_count": len(review_items),
        "status": "ok",
    }

    record_path = exp_dir / "optimization_record.json"
    with open(record_path, "w") as f:
        json.dump(record, f, indent=2, ensure_ascii=False)
    print(f"  Record written to {record_path}")

    return record


def _item_summary(item: dict) -> dict:
    """Compact summary of a plan item for the record."""
    return {
        "id": item.get("id"),
        "target_file": item.get("target_file"),
        "change_type": item.get("change_type"),
        "priority": item.get("priority"),
    }


def _resolve_target_file(item: dict) -> Path | None:
    """Resolve the actual file path an item will modify."""
    ct = item.get("change_type", "")
    if ct == "add_expected_input":
        return PROJECT_ROOT / "scripts" / "fusion_ops" / "generate" / "expected_inputs.py"
    elif ct in ("modify_prompt", "modify_knowledge_doc", "modify_agent_prompt"):
        rel = item.get("content", {}).get("file") or item.get("target_file", "")
        if rel:
            return PROJECT_ROOT / Path(rel)
    return None


def _run_optimizer_agent(experiment, analysis_path: Path) -> dict | None:
    """Invoke AI backend to run the optimizer agent.

    Builds a prompt that instructs the agent to:
    1. Read analysis.json
    2. Read relevant system config files
    3. Produce optimization_plan.json and optimization_report.md

    Returns the parsed optimization_plan.json, or None on failure.
    """
    exp_dir = OUTPUT_DIR / "experiments" / experiment.experiment_id
    prompt = _build_optimizer_prompt(experiment, analysis_path)

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = LOGS_DIR / f"optimizer_{experiment.experiment_id}_{ts}.log"

    # Always use Claude Opus 4.6 for optimization analysis,
    # regardless of the experiment's generation backend.
    result = _invoke_claude(prompt, log_path)

    if not result["success"]:
        print(f"  Optimizer agent failed: {result.get('output', '')[:200]}")
        return None

    # Read the plan file the agent should have written
    plan_path = exp_dir / "optimization_plan.json"
    if plan_path.exists():
        try:
            with open(plan_path) as f:
                plan = json.load(f)
        except json.JSONDecodeError as e:
            print(f"  Failed to parse optimization_plan.json: {e}")
            return None

        # Schema validation
        ok, warnings = _validate_plan_schema(plan)
        if warnings:
            for w in warnings:
                print(f"  SCHEMA WARNING: {w}")
        if not ok:
            print("  Plan has critical schema errors, aborting.")
            return None

        return plan
    else:
        print(f"  Agent did not produce {plan_path}")
        return None


def _build_optimizer_prompt(experiment, analysis_path: Path) -> str:
    """Build the task prompt for the optimizer agent."""
    system_prompt_path = PROJECT_ROOT / "agents" / "optimizer.md"
    analysis_abs = str(analysis_path.resolve()) if not analysis_path.is_absolute() else str(analysis_path)
    exp_dir = OUTPUT_DIR / "experiments" / experiment.experiment_id

    config_paths = "\n".join(
        f"- {PROJECT_ROOT / f}" for f in SYSTEM_CONFIG_FILES
    )

    # List relevant agent prompts — these are the actual files read by the session runner
    agent_prompts = [
        f"- {PROJECT_ROOT / 'teams' / 'ascendc-fusion-ops-team' / 'references' / 'guidelines' / 'spec-guidelines.md'} — Spec guidelines",
        f"- {PROJECT_ROOT / 'teams' / 'ascendc-fusion-ops-team' / 'references' / 'guidelines' / 'design-guidelines.md'} — Design guidelines",
        f"- {PROJECT_ROOT / 'agents' / 'implementer' / 'main.md'} — Implementer main prompt",
        f"- {PROJECT_ROOT / 'agents' / 'implementer' / '950.md'} — Implementer ascend950 prompt",
        f"- {PROJECT_ROOT / 'docs' / 'dispatch_templates.md'} — 调度模板（Task prompt 模板）",
    ]

    return f"""You are the Experiment Optimizer Agent.

Read your system prompt first:
- Read("{system_prompt_path}")

Then execute your workflow:

## Task Context

- Experiment ID: {experiment.experiment_id}
- Backend: {experiment.backend}
- Target SoC: {experiment.target_soc}
- Operators: {[op.op_name for op in experiment.operators]}

## Input Files

### Analysis Report (MUST read first)
- Read("{analysis_abs}")

### System Configuration Files (read as needed based on root causes)
{config_paths}

### Agent Prompts (read as needed)
{chr(10).join(agent_prompts)}

## Output Files

Write your outputs to:
1. `{exp_dir}/optimization_plan.json` — structured improvement plan (JSON)
2. `{exp_dir}/optimization_report.md` — human-readable analysis + recommendations

## Important

- Follow the workflow defined in your system prompt (agents/optimizer.md)
- Every improvement item MUST reference specific evidence from the analysis report
- auto_apply items must be idempotent (safe to execute multiple times)
- needs_review items must use old_text/new_text format (NOT unified diff)
- Write valid JSON to optimization_plan.json
- **CRITICAL**: Do NOT target scripts/generate/pipeline.py — it is the old runner and is NOT used by the current session-based flow. All prompt improvements must target agents/*.md or teams/ascendc-fusion-ops-team/references/dispatch-templates.md
"""


def _invoke_claude(prompt: str, log_path: Path) -> dict:
    """Invoke claude -p for the optimizer agent."""
    env = os.environ.copy()
    env.pop("CLAUDECODE", None)
    env.pop("CLAUDE_CODE_SESSION", None)

    cmd = [
        "claude", "-p", prompt,
        "--allowedTools", CLAUDE_ALLOWED_TOOLS,
        "--max-turns", str(OPTIMIZER_MAX_TURNS),
        "--model", OPTIMIZER_MODEL,
    ]

    start = time.time()
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=env, cwd=str(PROJECT_ROOT),
        )
        with open(log_path, "w") as log_f:
            log_f.write(f"# optimizer / {datetime.now().isoformat()}\n\n")
            output_chunks = []
            while True:
                if time.time() - start > OPTIMIZER_TIMEOUT:
                    proc.kill()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.terminate()
                    return {"success": False, "output": "TIMEOUT", "duration": time.time() - start}
                chunk = proc.stdout.read(4096)
                if not chunk:
                    break
                text = chunk.decode("utf-8", errors="replace")
                output_chunks.append(text)
                log_f.write(text)
                log_f.flush()

            if proc.poll() is None:
                try:
                    rem, _ = proc.communicate(timeout=30)
                    if rem:
                        text = rem.decode("utf-8", errors="replace")
                        output_chunks.append(text)
                        log_f.write(text)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

            exit_code = proc.returncode or 0
            duration = time.time() - start
            log_f.write(f"\n\n# Exit: {exit_code}  Duration: {duration:.1f}s\n")

        return {
            "success": exit_code == 0,
            "output": "".join(output_chunks),
            "duration": round(duration, 1),
        }
    except FileNotFoundError:
        return {"success": False, "output": "'claude' not found", "duration": 0}
    except Exception as e:
        return {"success": False, "output": f"EXCEPTION: {e}", "duration": 0}


def _invoke_glm(prompt: str, log_path: Path) -> dict:
    """Invoke opencode run (GLM backend) for the optimizer agent."""
    from scripts.fusion_ops.generate.pipeline import (
        OPENCODE_BIN, OPENCODE_MODEL, OPENCODE_AGENT, OPENCODE_FORMAT,
        OPENCODE_WORK_DIR,
    )

    cmd = [
        OPENCODE_BIN, "run", prompt,
        "--model", OPENCODE_MODEL,
        "--agent", OPENCODE_AGENT,
        "--format", OPENCODE_FORMAT,
    ]

    start = time.time()
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            cwd=OPENCODE_WORK_DIR,
        )
        with open(log_path, "w") as log_f:
            log_f.write(f"# optimizer (glm) / {datetime.now().isoformat()}\n\n")
            output_chunks = []
            while True:
                if time.time() - start > OPTIMIZER_TIMEOUT:
                    proc.kill()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.terminate()
                    return {"success": False, "output": "TIMEOUT", "duration": time.time() - start}
                chunk = proc.stdout.read(4096)
                if not chunk:
                    break
                text = chunk.decode("utf-8", errors="replace")
                output_chunks.append(text)
                log_f.write(text)
                log_f.flush()

            if proc.poll() is None:
                try:
                    rem, _ = proc.communicate(timeout=30)
                    if rem:
                        text = rem.decode("utf-8", errors="replace")
                        output_chunks.append(text)
                        log_f.write(text)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

            exit_code = proc.returncode or 0
            duration = time.time() - start
            log_f.write(f"\n\n# Exit: {exit_code}  Duration: {duration:.1f}s\n")

        return {
            "success": exit_code == 0,
            "output": "".join(output_chunks),
            "duration": round(duration, 1),
        }
    except FileNotFoundError:
        return {"success": False, "output": f"'{OPENCODE_BIN}' not found", "duration": 0}
    except Exception as e:
        return {"success": False, "output": f"EXCEPTION: {e}", "duration": 0}


# ---------------------------------------------------------------------------
# File snapshot / rollback
# ---------------------------------------------------------------------------


class FileSnapshot:
    """Memory-level file snapshot for sandbox validation rollback.

    Usage:
        snapshot = FileSnapshot()
        snapshot.capture(Path("some/file.py"))  # before modification
        # ... apply changes ...
        # if results are worse:
        snapshot.rollback_all()
        # if results are good:
        snapshot.discard()
    """

    def __init__(self):
        self.snapshots: dict[str, str] = {}

    def capture(self, filepath: Path):
        """Save current file content before modification."""
        resolved = str(filepath.resolve())
        if resolved not in self.snapshots:  # don't overwrite first snapshot
            self.snapshots[resolved] = filepath.read_text()

    def rollback_all(self) -> int:
        """Restore all files to their snapshot state. Returns count restored.

        On partial failure, successfully restored files are removed from
        snapshots but failed ones are retained for retry or manual recovery.
        """
        restored = []
        errors = []
        for path_str, content in self.snapshots.items():
            try:
                Path(path_str).write_text(content)
                restored.append(path_str)
            except OSError as e:
                errors.append((path_str, str(e)))
                print(f"    ROLLBACK ERROR: {path_str}: {e}")
        # Only clear successfully restored entries
        for path_str in restored:
            del self.snapshots[path_str]
        if errors:
            print(f"    WARNING: {len(errors)} file(s) failed to rollback, "
                  f"still in snapshot for manual recovery")
        return len(restored)

    def discard(self):
        """Accept modifications, clear snapshots."""
        self.snapshots.clear()

    @property
    def files(self) -> list[str]:
        """List of snapshotted file paths."""
        return list(self.snapshots.keys())


# ---------------------------------------------------------------------------
# Anti-overfit filter
# ---------------------------------------------------------------------------

# Domain knowledge patterns that should NOT appear in prompt modifications.
# These indicate the optimizer is hardcoding knowledge instead of fixing docs.
_DOMAIN_KNOWLEDGE_PATTERNS = [
    r'Vec::\w+',                       # AscendC Vec API names
    r'Pipe::\w+',                      # AscendC Pipeline API
    r'#include\s*[<"]',                # C++ includes
    r'(?:void|int|float)\s+\w+\s*\(', # C/C++ function signatures
    r'GM_ADDR\s',                      # AscendC memory type
    r'__aicore__',                     # AscendC kernel decorator
    r'DataCopy\s*[<(]',               # AscendC API call
    r'LocalTensor\s*[<(]',            # AscendC type
    r'GlobalTensor\s*[<(]',           # AscendC type
    r'SetBodyLength|SetTail',          # AscendC API
    r'_tiling\.h\b',                   # Tiling header reference
    r'atvoss/',                        # Framework internal path
]


def _contains_domain_knowledge(text: str) -> bool:
    """Detect domain-specific knowledge in prompt modification text.

    Returns True if text contains AscendC API names, code snippets,
    hardware-specific constants, or framework internals.

    Flow control instructions are OK:
    - "Read file X before writing code"
    - "Prohibited words: TODO, PLACEHOLDER"
    - "File listing must only contain operator files"
    """
    for pattern in _DOMAIN_KNOWLEDGE_PATTERNS:
        if re.search(pattern, text):
            return True
    return False


def _anti_overfit_filter(
    plan: dict,
    ops: list,
    gen_results: dict,
) -> tuple[dict, list[dict]]:
    """Downgrade auto_apply items that show overfitting risk.

    Pure rules, no AI judgment. Runs after optimizer agent produces plan,
    before any file modifications.

    Returns:
        (filtered_plan, downgraded_items) — plan is modified in place,
        downgraded_items is the list of items that were changed.
    """
    n = len(ops)
    op_names = {op.op_name for op in ops}
    actually_failed = {
        name for name, r in gen_results.items()
        if r.get("status") != "OK"
    }
    downgraded = []

    for item in plan.get("items", []):
        if item.get("safety") != "auto_apply":
            continue

        change_type = item.get("change_type", "")

        # Rule 0: Append-only operations are exempt (add_expected_input is low risk)
        if change_type == "add_expected_input":
            continue

        # Rule 1: Small sample — prompt modifications on < 10 operators are unreliable
        if n < 10 and change_type in ("modify_prompt", "modify_agent_prompt"):
            _downgrade(item, f"sample_size_too_small (n={n}, threshold=10)")
            downgraded.append(item)
            continue

        # Rule 2: Impact breadth — must affect >= 60% of operators
        claimed = set(item.get("expected_impact", {}).get("affected_operators", []))
        claimed_in_exp = claimed & op_names
        if len(claimed_in_exp) < n * 0.6:
            _downgrade(item, f"affects_only_{len(claimed_in_exp)}/{n}_operators (<60%)")
            downgraded.append(item)
            continue

        # Rule 3: Don't touch passing operators
        claimed_passing = claimed_in_exp - actually_failed
        if claimed_passing:
            _downgrade(item, f"claims_affect_passing_operators: {claimed_passing}")
            downgraded.append(item)
            continue

        # Rule 4: Diff size limit
        content = item.get("content", {})
        text_size = len(content.get("new_text", "")) + len(content.get("diff", ""))
        if text_size > 2000:
            _downgrade(item, f"diff_too_large ({text_size} chars, limit=2000)")
            downgraded.append(item)
            continue

        # Rule 5: Knowledge sinking — no domain knowledge in prompts
        if change_type in ("modify_prompt", "modify_agent_prompt"):
            new_text = content.get("new_text", "")
            if _contains_domain_knowledge(new_text):
                _downgrade(item, "domain_knowledge_in_prompt (should be in docs/knowledge/)")
                downgraded.append(item)
                continue

    return plan, downgraded


def _downgrade(item: dict, reason: str):
    """Downgrade an auto_apply item to needs_review with reason."""
    item["safety"] = "needs_review"
    item["downgrade_reason"] = reason


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def _validate_python_syntax(filepath: Path) -> tuple[bool, str]:
    """Check if a Python file has valid syntax. Returns (ok, error_msg)."""
    try:
        with tempfile.NamedTemporaryFile(suffix=".pyc", delete=True) as tmp:
            py_compile.compile(str(filepath), cfile=tmp.name, doraise=True)
        return True, ""
    except py_compile.PyCompileError as e:
        return False, str(e)


def _safe_write_python(filepath: Path, new_content: str, original_content: str) -> bool:
    """Write new content to a Python file with syntax rollback.

    Writes new_content, validates syntax. If invalid, rolls back to original_content.
    Returns True if the write was successful (valid syntax).
    """
    filepath.write_text(new_content)
    ok, err = _validate_python_syntax(filepath)
    if not ok:
        print(f"    ROLLBACK: syntax error after modification: {err[:200]}")
        filepath.write_text(original_content)
        return False
    return True


def _validate_plan_schema(plan: dict) -> tuple[bool, list[str]]:
    """Validate optimization_plan.json schema. Returns (ok, list_of_warnings)."""
    warnings = []

    if "items" not in plan:
        warnings.append("Missing 'items' array")
        return False, warnings

    items = plan["items"]
    if not isinstance(items, list):
        warnings.append("'items' is not a list")
        return False, warnings

    required_item_fields = {"id", "target_file", "change_type", "content", "safety", "priority"}
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            warnings.append(f"items[{i}]: not a dict")
            continue
        missing = required_item_fields - set(item.keys())
        if missing:
            warnings.append(f"items[{i}] (id={item.get('id', '?')}): missing fields: {missing}")

        # Validate safety value
        safety = item.get("safety", "")
        if safety not in ("auto_apply", "needs_review"):
            warnings.append(f"items[{i}]: invalid safety='{safety}', expected auto_apply|needs_review")

        # Validate change_type has matching content structure
        ct = item.get("change_type", "")
        content = item.get("content", {})
        if ct == "add_expected_input" and not content.get("stage"):
            warnings.append(f"items[{i}]: add_expected_input missing content.stage")
        if ct in ("modify_prompt", "modify_agent_prompt") and not content.get("new_text"):
            warnings.append(f"items[{i}]: {ct} missing content.new_text")

    return len(warnings) == 0, warnings


# ---------------------------------------------------------------------------
# Auto-apply executors
# ---------------------------------------------------------------------------

def _apply_item(item: dict) -> bool:
    """Execute a single improvement item.

    Returns True on success, False on failure.
    Unknown change_types are rejected (not applied).
    """
    change_type = item.get("change_type", "")
    try:
        if change_type == "add_expected_input":
            return _apply_add_expected_input(item)
        elif change_type == "modify_prompt":
            # Legacy: route to markdown handler for .md files, Python handler for .py
            file_rel = item.get("content", {}).get("file", "")
            if file_rel.endswith(".md"):
                return _apply_modify_markdown(item)
            return _apply_modify_prompt(item)
        elif change_type in ("modify_knowledge_doc", "modify_agent_prompt"):
            return _apply_modify_markdown(item)
        else:
            print(f"    Unknown change_type '{change_type}', skipping")
            return False
    except Exception as e:
        print(f"    Exception applying {change_type}: {e}")
        return False


def _apply_add_expected_input(item: dict) -> bool:
    """Append ExpectedInput entry(ies) to expected_inputs.py.

    Supports both single entry and batch entries:
      - content.entry: single dict   (original format)
      - content.entries: list[dict]   (batch format)

    Idempotent: skips if an entry with the same path_fragment already exists.
    """
    content = item.get("content", {})
    stage = content.get("stage")

    # Normalize to list
    entries = content.get("entries") or []
    if not entries and content.get("entry"):
        entries = [content["entry"]]
    if not stage or not entries:
        return False

    all_ok = True
    for entry in entries:
        ok = _apply_single_expected_input(stage, entry)
        if not ok:
            all_ok = False
    return all_ok


def _apply_single_expected_input(stage: str, entry: dict) -> bool:
    """Append one ExpectedInput entry to expected_inputs.py."""
    name = entry.get("name", "")
    path_fragment = entry.get("path_fragment", "")
    required = entry.get("required", True)
    condition = entry.get("condition")

    if not path_fragment:
        print(f"    add_expected_input: missing path_fragment")
        return False

    target = PROJECT_ROOT / "scripts" / "fusion_ops" / "generate" / "expected_inputs.py"
    original_text = target.read_text()

    # Idempotency check: verify path_fragment appears in the target stage's block
    # Use a more precise check than just "fragment in entire file"
    marker = f'    "{stage}": ['
    if marker not in original_text:
        print(f"    Stage '{stage}' not found in expected_inputs.py")
        return False

    stage_start = original_text.index(marker)
    # Find closing bracket for this stage block
    bracket_search_start = stage_start + len(marker)
    depth = 1
    pos = bracket_search_start
    in_string = False
    string_char = None
    while pos < len(original_text) and depth > 0:
        ch = original_text[pos]
        if in_string:
            if ch == '\\':
                pos += 1  # skip escaped char
            elif ch == string_char:
                in_string = False
        else:
            if ch in ('"', "'"):
                in_string = True
                string_char = ch
            elif ch == '[':
                depth += 1
            elif ch == ']':
                depth -= 1
        pos += 1

    stage_end = pos  # just after the closing ']'
    stage_block = original_text[stage_start:stage_end]

    # Check within this specific stage block
    if f'"{path_fragment}"' in stage_block:
        print(f"    Skipped (already in '{stage}'): {path_fragment}")
        return True

    # Build the new entry line
    parts = [f'ExpectedInput("{name}", "{path_fragment}"']
    if not required:
        parts.append(", required=False")
    if condition:
        parts.append(f', condition="{condition}"')
    parts.append(")")
    entry_line = "".join(parts)

    # Insert before the closing ']' of this stage
    insert_pos = stage_end - 1  # just before the ']'
    new_line = f"        {entry_line},\n"
    new_text = original_text[:insert_pos] + new_line + original_text[insert_pos:]

    # Validate syntax before committing
    return _safe_write_python(target, new_text, original_text)


def _apply_modify_prompt(item: dict) -> bool:
    """Modify a prompt in a Python file.

    Supports actions: append_line, insert_after, replace_line.
    Idempotent: skips if new_text already present in correct context.
    Validates syntax after modification; rolls back on failure.
    """
    content = item.get("content", {})
    file_rel = content.get("file", "")
    action = content.get("action", "")
    new_text = content.get("new_text", "")
    old_text = content.get("old_text", "")
    func_name = content.get("function", "")

    if not new_text:
        print(f"    modify_prompt: missing new_text")
        return False

    target = PROJECT_ROOT / Path(file_rel)
    if not target.exists():
        print(f"    modify_prompt: file not found: {target}")
        return False

    original_text = target.read_text()

    # Idempotency check: look for new_text in target scope
    check_text = new_text.strip()
    if check_text in original_text:
        print(f"    Skipped (already present): {check_text[:60]}...")
        return True

    text = original_text

    if action == "replace_line":
        if not old_text:
            print(f"    replace_line: missing old_text")
            return False
        if old_text not in text:
            print(f"    replace_line: old text not found: {old_text[:80]}...")
            return False
        text = text.replace(old_text, new_text, 1)

    elif action == "insert_after":
        if not old_text:
            print(f"    insert_after: missing old_text (anchor)")
            return False
        if old_text not in text:
            print(f"    insert_after: anchor text not found: {old_text[:80]}...")
            return False
        text = text.replace(old_text, old_text + "\n" + new_text, 1)

    elif action == "append_line":
        if func_name:
            # Find the function and insert before its return statement or at end
            func_match = re.search(
                rf'^(def {re.escape(func_name)}\(.*?\):)',
                text, re.MULTILINE,
            )
            if not func_match:
                print(f"    append_line: function '{func_name}' not found")
                return False

            # Find the function body end: next def at same indent level, or EOF
            func_start = func_match.start()
            # Find the last return statement in the function
            # Look for 'return ' at function body indent (4 spaces)
            lines = text[func_start:].split('\n')
            insert_idx = None
            for i, line in enumerate(lines[1:], 1):  # skip def line
                # Detect function boundary: non-empty line at col 0 that isn't a comment
                if i > 1 and line and not line[0].isspace() and not line.startswith('#'):
                    break
                # Find last return statement at indent level 4
                if line.strip().startswith('return '):
                    insert_idx = i

            if insert_idx is not None:
                # Insert new_text before the return statement
                abs_lines = text.split('\n')
                func_line_num = text[:func_start].count('\n')
                insert_line_num = func_line_num + insert_idx
                # Add proper indentation (match function body indent)
                indented_new = '\n'.join(
                    '    ' + l if l.strip() else l for l in new_text.split('\n')
                )
                abs_lines.insert(insert_line_num, indented_new)
                text = '\n'.join(abs_lines)
            else:
                print(f"    append_line: no return statement found in '{func_name}', "
                      f"falling back to insert_after last line")
                # Fallback: insert after the last non-empty line of the function
                text = text + "\n" + new_text + "\n"
        else:
            print(f"    append_line: no function specified, appending to file end")
            text = text + "\n" + new_text + "\n"

    else:
        print(f"    Unknown action '{action}'")
        return False

    # Validate syntax before committing
    if target.suffix == '.py':
        return _safe_write_python(target, text, original_text)
    else:
        target.write_text(text)
        return True


def _apply_modify_markdown(item: dict) -> bool:
    """Apply modifications to a Markdown file (knowledge doc or agent prompt).

    Supports two content formats:
    1. diff-based: content.diff (unified diff string) — apply patch
    2. replace-based: content.old_text + content.new_text — string replacement

    Idempotent: skips if new_text already present.
    """
    content = item.get("content", {})
    file_rel = content.get("file") or item.get("target_file", "")
    if not file_rel:
        print(f"    modify_markdown: missing file path")
        return False

    target = PROJECT_ROOT / Path(file_rel)
    if not target.exists():
        print(f"    modify_markdown: file not found: {target}")
        return False

    original_text = target.read_text()

    # Format 1: old_text → new_text replacement
    old_text = content.get("old_text", "")
    new_text = content.get("new_text", "")

    if old_text and new_text:
        # Idempotency: check if new_text is already in file
        if new_text.strip() in original_text:
            print(f"    Skipped (already present): {new_text[:60]}...")
            return True
        if old_text not in original_text:
            print(f"    modify_markdown: old_text not found: {old_text[:80]}...")
            return False
        result_text = original_text.replace(old_text, new_text, 1)
        target.write_text(result_text)
        return True

    # Format 2: insert_after
    action = content.get("action", "")
    anchor = content.get("anchor", "") or old_text

    if action == "insert_after" and anchor and new_text:
        if new_text.strip() in original_text:
            print(f"    Skipped (already present): {new_text[:60]}...")
            return True
        if anchor not in original_text:
            print(f"    modify_markdown: anchor not found: {anchor[:80]}...")
            return False
        result_text = original_text.replace(anchor, anchor + "\n" + new_text, 1)
        target.write_text(result_text)
        return True

    # Format 3: append to file
    if action == "append" and new_text:
        if new_text.strip() in original_text:
            print(f"    Skipped (already present): {new_text[:60]}...")
            return True
        target.write_text(original_text + "\n" + new_text + "\n")
        return True

    print(f"    modify_markdown: unsupported content format")
    return False


# ---------------------------------------------------------------------------
# Proposals writer
# ---------------------------------------------------------------------------

def _write_proposals(items: list[dict], experiment_id: str) -> list[Path]:
    """Write needs_review items as proposal files."""
    proposals_dir = PROJECT_ROOT / "reviews"
    proposals_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    proposal_path = proposals_dir / f"optimizer_{experiment_id}_{ts}.json"

    proposal = {
        "source": "optimizer",
        "experiment_id": experiment_id,
        "timestamp": datetime.now().isoformat(),
        "items": items,
    }

    with open(proposal_path, "w") as f:
        json.dump(proposal, f, indent=2, ensure_ascii=False)

    return [proposal_path]
