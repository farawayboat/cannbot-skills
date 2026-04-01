#!/usr/bin/env python3
"""
Batch Whitebox Test Generation Orchestrator

For each operator in config.yaml:
  1. Spawn an independent `claude -p` process for generation (6-step workflow)
  2. Spawn an independent `claude -p` process for evaluation (reverse check + david comparison)

Each process has its own context window — no cross-contamination.

Usage:
    python run_batch.py                     # run all operators in config.yaml
    python run_batch.py --only op1,op2      # run specific operators
    python run_batch.py --phase generate    # only run generation phase
    python run_batch.py --phase evaluate    # only run evaluation phase
    python run_batch.py --config other.yaml # use a different config file
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

try:
    import yaml
except ImportError:
    yaml = None


def load_config(path: Path) -> dict:
    """Load config.yaml (with or without PyYAML)."""
    text = path.read_text()
    if yaml:
        return yaml.safe_load(text)
    # Fallback: minimal YAML subset parser for simple configs
    return _parse_simple_yaml(text)


def _parse_simple_yaml(text: str) -> dict:
    """Bare-minimum YAML parser — handles the config.yaml structure only."""
    import re

    config = {"global": {}, "operators": []}
    current_section = None
    current_op = None

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if stripped == "global:":
            current_section = "global"
            current_op = None
            continue
        if stripped == "operators:":
            current_section = "operators"
            current_op = None
            continue

        if current_section == "global":
            m = re.match(r"(\w+):\s*(.+)", stripped)
            if m:
                key, val = m.group(1), m.group(2).strip()
                try:
                    val = int(val)
                except ValueError:
                    pass
                config["global"][key] = val

        elif current_section == "operators":
            if stripped.startswith("- name:"):
                current_op = {"name": stripped.split(":", 1)[1].strip()}
                config["operators"].append(current_op)
            elif current_op and ":" in stripped:
                m = re.match(r"(\w+):\s*(.*)", stripped)
                if m:
                    key, val = m.group(1), m.group(2).strip()
                    if val.startswith('"') and val.endswith('"'):
                        val = val[1:-1]
                    current_op[key] = val

    return config


def render_prompt(template_path: Path, variables: dict) -> str:
    """Replace {{VAR}} placeholders in a template."""
    text = template_path.read_text()
    for key, val in variables.items():
        text = text.replace(f"{{{{{key}}}}}", str(val))
    return text


def run_claude(prompt: str, log_path: Path, timeout: int = 1800) -> tuple[int, str]:
    """
    Run `claude -p` in a subprocess.
    Returns (return_code, last_line_containing_BATCH_RESULT_or_EVAL_RESULT).
    """
    log_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        "claude", "-p", prompt,
        "--allowedTools",
        "Read,Write,Edit,Bash,Glob,Grep,Agent,WebSearch,WebFetch",
        "--add-dir", "/mnt/workspace/code",
    ]

    print(f"    Launching claude process (timeout={timeout}s)...")
    print(f"    Log: {log_path}")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(log_path.parent),
        )
        # Write both stdout and stderr to log
        with open(log_path, "w") as f:
            f.write("=== STDOUT ===\n")
            f.write(result.stdout or "")
            f.write("\n=== STDERR ===\n")
            f.write(result.stderr or "")

        # Extract result line
        result_line = ""
        for line in (result.stdout or "").splitlines():
            if "BATCH_RESULT:" in line or "EVAL_RESULT:" in line:
                result_line = line.strip()

        return result.returncode, result_line

    except subprocess.TimeoutExpired:
        with open(log_path, "w") as f:
            f.write(f"TIMEOUT after {timeout}s\n")
        return -1, f"TIMEOUT after {timeout}s"
    except FileNotFoundError:
        with open(log_path, "w") as f:
            f.write("ERROR: 'claude' command not found. Is Claude Code CLI installed?\n")
        return -2, "ERROR: claude not found"


def check_artifacts(output_dir: Path, op_name: str) -> list[str]:
    """Check which required artifacts are present.

    Supports both old naming (dimensions.json/params.json) and
    new naming (param_def.json/cases.json) from updated skill prompts.
    """
    # Each tuple: (display_name, [acceptable_file_names])
    required = [
        ("dimensions", ["dimensions.json", "param_def.json"]),
        ("params", ["params.json", "cases.json"]),
        ("test_design", ["test_design.md"]),
        ("verification_report", ["verification_report.json"]),
        ("review_report", ["review_report.json"]),
    ]
    has_test_py = any(output_dir.glob("test_*.py"))

    missing = []
    for display, candidates in required:
        if not any((output_dir / c).exists() for c in candidates):
            missing.append(display)
    if not has_test_py:
        missing.append(f"test_{op_name}.py")
    return missing


# ---------------------------------------------------------------------------
# Phases
# ---------------------------------------------------------------------------

def phase_generate(op: dict, g: dict, batch_dir: Path) -> dict:
    """Run generation phase for one operator."""
    op_name = op["name"]
    source = op["source"]
    # Resolve relative source paths
    if not os.path.isabs(source):
        source = os.path.join(g.get("ops_root", ""), source)

    output_dir = Path(g["output_dir"]) / op_name
    output_dir.mkdir(parents=True, exist_ok=True)

    prompt = render_prompt(
        batch_dir / "prompts" / "generate.txt",
        {
            "OP_NAME": op_name,
            "OP_SOURCE": source,
            "PLATFORM": op.get("platform", g.get("platform", "ascend950")),
            "COVERAGE": op.get("coverage", g.get("coverage", "medium")),
            "OUTPUT_DIR": str(output_dir),
            "SKILL_DIR": g["skill_dir"],
        },
    )

    log_dir = Path(g["output_dir"]) / "_logs"
    log_path = log_dir / f"{op_name}_generate.log"

    timeout = int(g.get("timeout_generate", 1800))
    rc, result_line = run_claude(prompt, log_path, timeout)

    missing = check_artifacts(output_dir, op_name)

    return {
        "op": op_name,
        "phase": "generate",
        "return_code": rc,
        "result_line": result_line,
        "missing_artifacts": missing,
        "status": "success" if rc == 0 and not missing else "fail",
        "output_dir": str(output_dir),
    }


def phase_evaluate(op: dict, g: dict, batch_dir: Path) -> dict:
    """Run evaluation phase for one operator."""
    op_name = op["name"]
    source = op["source"]
    if not os.path.isabs(source):
        source = os.path.join(g.get("ops_root", ""), source)

    output_dir = Path(g["output_dir"]) / op_name

    # Resolve david CSV path
    david_csv = op.get("david_csv", "")
    if david_csv and not os.path.isabs(david_csv):
        david_csv = os.path.join(g.get("david_dir", ""), david_csv)
    if david_csv and not os.path.exists(david_csv):
        david_csv = ""  # file doesn't exist, skip comparison

    prompt = render_prompt(
        batch_dir / "prompts" / "evaluate.txt",
        {
            "OP_NAME": op_name,
            "OP_SOURCE": source,
            "OUTPUT_DIR": str(output_dir),
            "DAVID_CSV": david_csv or "",
            "PLATFORM": op.get("platform", g.get("platform", "ascend950")),
            "SKILL_DIR": g["skill_dir"],
        },
    )

    log_dir = Path(g["output_dir"]) / "_logs"
    log_path = log_dir / f"{op_name}_evaluate.log"

    timeout = int(g.get("timeout_evaluate", 600))
    rc, result_line = run_claude(prompt, log_path, timeout)

    has_report = (output_dir / "evaluation_report.md").exists()

    return {
        "op": op_name,
        "phase": "evaluate",
        "return_code": rc,
        "result_line": result_line,
        "has_report": has_report,
        "status": "success" if rc == 0 and has_report else "fail",
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Batch Whitebox Test Generation")
    parser.add_argument("--config", default="config.yaml", help="Config file path")
    parser.add_argument("--only", default="", help="Comma-separated operator names to run")
    parser.add_argument(
        "--phase",
        choices=["all", "generate", "evaluate"],
        default="all",
        help="Which phase to run",
    )
    parser.add_argument(
        "--run-dir",
        default="",
        help="Use existing run directory instead of creating new one (e.g. 20260326_103925)",
    )
    args = parser.parse_args()

    batch_dir = Path(__file__).parent
    config_path = batch_dir / args.config
    if not config_path.exists():
        print(f"Error: config file not found: {config_path}")
        sys.exit(1)

    config = load_config(config_path)
    g = config["global"]
    operators = config["operators"]

    # Filter operators if --only specified
    if args.only:
        only_set = set(args.only.split(","))
        operators = [op for op in operators if op["name"] in only_set]
        if not operators:
            print(f"Error: no matching operators for --only={args.only}")
            sys.exit(1)

    # Determine run directory
    if args.run_dir:
        # Use existing run directory
        run_dir = Path(g["output_dir"]) / args.run_dir
        if not run_dir.exists():
            print(f"Error: run directory not found: {run_dir}")
            sys.exit(1)
        run_timestamp = args.run_dir
    else:
        # Create new timestamped run directory
        run_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        run_dir = Path(g["output_dir"]) / run_timestamp
        run_dir.mkdir(parents=True, exist_ok=True)
    # Override output_dir so all phases write into the run folder
    g["output_dir"] = str(run_dir)

    summary = {
        "timestamp": run_timestamp,
        "config": str(config_path),
        "phase": args.phase,
        "operators": [],
    }

    total = len(operators)
    print(f"\n{'='*60}")
    print(f"  Batch Whitebox Test Generation")
    print(f"  Operators: {total}")
    print(f"  Phase: {args.phase}")
    print(f"  Output: {g['output_dir']}")
    print(f"{'='*60}\n")

    for idx, op in enumerate(operators, 1):
        op_name = op["name"]
        print(f"[{idx}/{total}] === {op_name} ===")

        op_result = {"name": op_name}

        # --- Generate ---
        if args.phase in ("all", "generate"):
            print(f"  Phase 1: Generate")
            t0 = time.time()
            gen_result = phase_generate(op, g, batch_dir)
            elapsed = time.time() - t0
            gen_result["elapsed_seconds"] = round(elapsed, 1)
            op_result["generate"] = gen_result

            status_icon = "OK" if gen_result["status"] == "success" else "FAIL"
            print(f"    [{status_icon}] {gen_result['result_line'] or gen_result['status']} ({elapsed:.0f}s)")
            if gen_result["missing_artifacts"]:
                print(f"    Missing: {', '.join(gen_result['missing_artifacts'])}")

        # --- Evaluate ---
        if args.phase in ("all", "evaluate"):
            output_dir = Path(g["output_dir"]) / op_name
            has_params = (output_dir / "params.json").exists() or (output_dir / "cases.json").exists()
            if not has_params:
                print(f"  Phase 2: Evaluate — SKIP (no params.json/cases.json)")
                op_result["evaluate"] = {"status": "skipped", "reason": "no params.json"}
            else:
                print(f"  Phase 2: Evaluate")
                t0 = time.time()
                eval_result = phase_evaluate(op, g, batch_dir)
                elapsed = time.time() - t0
                eval_result["elapsed_seconds"] = round(elapsed, 1)
                op_result["evaluate"] = eval_result

                status_icon = "OK" if eval_result["status"] == "success" else "FAIL"
                print(f"    [{status_icon}] {eval_result['result_line'] or eval_result['status']} ({elapsed:.0f}s)")

        summary["operators"].append(op_result)
        print()

    # --- Write summary ---
    summary_path = Path(g["output_dir"]) / "summary.json"
    with open(summary_path, "w") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    # --- Print final report ---
    print(f"{'='*60}")
    print(f"  BATCH COMPLETE")
    print(f"{'='*60}")

    for op_result in summary["operators"]:
        name = op_result["name"]
        gen_status = op_result.get("generate", {}).get("status", "skipped")
        eval_status = op_result.get("evaluate", {}).get("status", "skipped")
        eval_line = op_result.get("evaluate", {}).get("result_line", "")
        print(f"  {name}: generate={gen_status}, evaluate={eval_status}")
        if eval_line:
            print(f"    {eval_line}")

    print(f"\n  Summary: {summary_path}")
    print(f"  Output:  {g['output_dir']}/")
    print()


if __name__ == "__main__":
    main()
