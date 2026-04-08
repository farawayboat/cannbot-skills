"""Experiment history: version storage and comparison.

Provides:
  - create_run_id       — deterministic timestamped run identifier
  - capture_system_snapshot — git + key-file hashes for reproducibility
  - save_run            — persist run data, update index
  - load_index          — read experiments/index.json
  - compare_runs        — diff two run dirs (scores, regressions, changed files)
  - render_comparison_md — human-readable Markdown comparison table
"""

import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional

from scripts.fusion_ops.config import cfg

# Default experiments directory
DEFAULT_EXPERIMENTS_DIR: Path = cfg.output_dir / "experiments"

# Key files whose content hashes are captured in every snapshot
KEY_FILES = [
    "teams/ascendc-fusion-ops-team/CLAUDE.md",
    "agents/ascendc-fusion-ops/ascendc-fusion-ops-implementer.md",
    "docs/knowledge/compiled/pitfalls_950_regbase.md",
    "docs/knowledge/compiled/pitfalls_common.md",
    "docs/knowledge/compiled/hardware_950_regbase.md",
    "docs/knowledge/compiled/api_whitelist_index_950_regbase.md",
]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def create_run_id(experiment_id: str) -> str:
    """Return ``{experiment_id}_{YYYYMMDD_HHMMSS}`` using the current UTC time."""
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    return f"{experiment_id}_{ts}"


def capture_system_snapshot(project_root: Optional[Path] = None) -> dict:
    """Capture a reproducibility snapshot of the current environment.

    Returns a dict with:
      - git_commit  (short SHA or "unknown")
      - git_branch  (branch name or "unknown")
      - git_dirty   (bool — True if working tree has uncommitted changes)
      - key_files_hash  (dict: relative_path -> first-8-chars of SHA256, or "" if absent)
    """
    root = project_root or cfg.project_root

    git_commit = _git_output(["git", "rev-parse", "--short", "HEAD"], cwd=root)
    git_branch = _git_output(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=root)
    dirty_output = _git_output(["git", "status", "--porcelain"], cwd=root)
    git_dirty = bool(dirty_output)  # non-empty => dirty

    key_files_hash: dict[str, str] = {}
    for rel in KEY_FILES:
        path = root / rel
        if path.exists():
            digest = hashlib.sha256(path.read_bytes()).hexdigest()[:8]
            key_files_hash[rel] = digest
        else:
            key_files_hash[rel] = ""

    return {
        "git_commit": git_commit,
        "git_branch": git_branch,
        "git_dirty": git_dirty,
        "key_files_hash": key_files_hash,
    }


def save_run(run_data: dict, experiments_dir: Optional[Path] = None) -> Path:
    """Persist a run and update the experiments index.

    Creates:
      - ``experiments_dir/{run_id}/experiment_summary.json`` — scores & metadata
      - ``experiments_dir/{run_id}/system_snapshot.json``    — git + file hashes
    Appends to ``experiments_dir/index.json`` (creates if missing).

    Returns the run directory Path.
    """
    exp_dir = experiments_dir or DEFAULT_EXPERIMENTS_DIR
    exp_dir.mkdir(parents=True, exist_ok=True)

    run_id: str = run_data["run_id"]
    run_dir = exp_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    # Write experiment_summary.json (scores + high-level metadata)
    summary = {
        "experiment_id": run_data.get("experiment_id", ""),
        "run_id": run_id,
        "timestamp": run_data.get("timestamp", datetime.utcnow().isoformat()),
        "platform": run_data.get("platform", ""),
        "operator_count": run_data.get("operator_count", 0),
        "avg_score": run_data.get("avg_score", 0.0),
        "scores": run_data.get("operators", {}),
        "tags": run_data.get("tags", []),
    }
    (run_dir / "experiment_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False)
    )

    # Write system_snapshot.json
    snapshot = run_data.get("system_snapshot", {})
    (run_dir / "system_snapshot.json").write_text(
        json.dumps(snapshot, indent=2, ensure_ascii=False)
    )

    # Build index entry (lightweight, no deep nesting)
    index_entry = {
        "run_id": run_id,
        "experiment_id": run_data.get("experiment_id", ""),
        "timestamp": summary["timestamp"],
        "platform": summary["platform"],
        "operator_count": summary["operator_count"],
        "avg_score": summary["avg_score"],
        "git_commit": run_data.get("git_commit", snapshot.get("git_commit", "")),
        "tags": run_data.get("tags", []),
    }

    # Append to index
    _append_index(exp_dir, index_entry)

    return run_dir


def load_index(experiments_dir: Optional[Path] = None) -> dict:
    """Load experiments/index.json. Returns ``{"runs": []}`` if missing."""
    exp_dir = experiments_dir or DEFAULT_EXPERIMENTS_DIR
    index_path = exp_dir / "index.json"
    if not index_path.exists():
        return {"runs": []}
    with open(index_path) as f:
        return json.load(f)


def compare_runs(
    run_id_1: str,
    run_id_2: str,
    experiments_dir: Optional[Path] = None,
) -> dict:
    """Compare two experiment runs.

    Returns a diff dict containing:
      - run_id_1, run_id_2
      - avg_score_1, avg_score_2, score_delta
      - operator_deltas: {op_name: delta}
      - regressions: list of {op_name, score_before, score_after, delta}
      - changed_files: list of relative paths whose hashes differ
    """
    exp_dir = experiments_dir or DEFAULT_EXPERIMENTS_DIR

    summary1, snap1 = _load_run_data(exp_dir, run_id_1)
    summary2, snap2 = _load_run_data(exp_dir, run_id_2)

    avg1: float = summary1.get("avg_score", 0.0)
    avg2: float = summary2.get("avg_score", 0.0)

    scores1: dict = _extract_scores(summary1)
    scores2: dict = _extract_scores(summary2)

    # Per-operator deltas (only ops present in both runs)
    all_ops = set(scores1) | set(scores2)
    operator_deltas: dict[str, float] = {}
    regressions: list[dict] = []

    for op in all_ops:
        s1 = scores1.get(op)
        s2 = scores2.get(op)
        if s1 is None or s2 is None:
            continue
        # Extract numeric score if the value is a dict (e.g. {"score": 80})
        v1 = s1["score"] if isinstance(s1, dict) else s1
        v2 = s2["score"] if isinstance(s2, dict) else s2
        delta = v2 - v1
        operator_deltas[op] = delta
        if delta < 0:
            regressions.append({
                "op_name": op,
                "score_before": v1,
                "score_after": v2,
                "delta": delta,
            })

    # Changed key files
    hash1: dict = snap1.get("key_files_hash", {})
    hash2: dict = snap2.get("key_files_hash", {})
    changed_files = [
        path for path in (set(hash1) | set(hash2))
        if hash1.get(path, "") != hash2.get(path, "")
    ]

    return {
        "run_id_1": run_id_1,
        "run_id_2": run_id_2,
        "avg_score_1": avg1,
        "avg_score_2": avg2,
        "score_delta": round(avg2 - avg1, 4),
        "operator_deltas": operator_deltas,
        "regressions": regressions,
        "changed_files": sorted(changed_files),
    }


def render_comparison_md(diff: dict) -> str:
    """Render a Markdown report from a compare_runs diff dict."""
    lines: list[str] = []

    run1 = diff["run_id_1"]
    run2 = diff["run_id_2"]
    delta = diff["score_delta"]
    avg1 = diff.get("avg_score_1", "?")
    avg2 = diff.get("avg_score_2", "?")

    sign = "+" if delta >= 0 else ""
    lines += [
        f"# Run Comparison",
        "",
        f"| Field | Value |",
        f"|-------|-------|",
        f"| Run A | `{run1}` |",
        f"| Run B | `{run2}` |",
        f"| Avg Score A | {avg1} |",
        f"| Avg Score B | {avg2} |",
        f"| Score Delta | {sign}{delta} |",
        "",
    ]

    # Per-operator table
    op_deltas: dict = diff.get("operator_deltas", {})
    if op_deltas:
        lines += [
            "## Per-Operator Deltas",
            "",
            "| Operator | Delta |",
            "|----------|-------|",
        ]
        for op, d in sorted(op_deltas.items()):
            sign_op = "+" if d >= 0 else ""
            lines.append(f"| {op} | {sign_op}{d} |")
        lines.append("")

    # Regressions section
    regressions: list = diff.get("regressions", [])
    lines += ["## Regressions", ""]
    if regressions:
        lines += [
            "| Operator | Score Before | Score After | Delta |",
            "|----------|-------------|-------------|-------|",
        ]
        for reg in sorted(regressions, key=lambda r: r["delta"]):
            lines.append(
                f"| {reg['op_name']} | {reg['score_before']} | {reg['score_after']} | {reg['delta']} |"
            )
    else:
        lines.append("No regressions.")
    lines.append("")

    # Changed files section
    changed: list = diff.get("changed_files", [])
    lines += ["## Changed Key Files", ""]
    if changed:
        for path in changed:
            lines.append(f"- `{path}`")
    else:
        lines.append("No key-file changes detected.")
    lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _git_output(cmd: list[str], cwd: Path) -> str:
    """Run a git command and return stripped stdout, or 'unknown' on failure."""
    try:
        result = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.stdout.strip()
    except Exception:
        return "unknown"


def _append_index(exp_dir: Path, entry: dict) -> None:
    """Append an entry to index.json (create if missing)."""
    index_path = exp_dir / "index.json"
    if index_path.exists():
        with open(index_path) as f:
            index = json.load(f)
    else:
        index = {"runs": []}
    index["runs"].append(entry)
    with open(index_path, "w") as f:
        json.dump(index, f, indent=2, ensure_ascii=False)


def _load_run_data(exp_dir: Path, run_id: str) -> tuple[dict, dict]:
    """Load (experiment_summary, system_snapshot) for a run.

    Raises FileNotFoundError if experiment_summary.json is missing.
    """
    run_dir = exp_dir / run_id
    summary_path = run_dir / "experiment_summary.json"
    snap_path = run_dir / "system_snapshot.json"

    if not summary_path.exists():
        raise FileNotFoundError(f"No experiment_summary.json for run {run_id!r} in {exp_dir}")

    with open(summary_path) as f:
        summary = json.load(f)

    snapshot: dict = {}
    if snap_path.exists():
        with open(snap_path) as f:
            snapshot = json.load(f)

    return summary, snapshot


def _extract_scores(summary: dict) -> dict:
    """Extract op_name -> score mapping from a summary dict.

    Handles both ``{"scores": {...}}`` (report.py style) and
    ``{"operators": {...}}`` (raw run_data style).
    """
    scores = summary.get("scores") or summary.get("operators") or {}
    return scores
