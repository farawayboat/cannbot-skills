#!/usr/bin/env python3
"""Run functional evaluation for a skill."""

import argparse
import json
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import subprocess
import time


def run_single_eval(
    eval_item: dict,
    skill_path: str,
    output_dir: str,
    timeout: int = 120,
) -> dict:
    """Run a single functional eval."""
    eval_id = eval_item["id"]
    prompt = eval_item["prompt"]
    expected = eval_item.get("expected_output", "")

    eval_dir = Path(output_dir) / f"eval-{eval_id}"
    eval_dir.mkdir(parents=True, exist_ok=True)

    # Save eval metadata
    metadata = {
        "eval_id": eval_id,
        "prompt": prompt,
        "expected_output": expected,
        "assertions": []
    }
    (eval_dir / "eval_metadata.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False))

    # Create output directory
    output_subdir = eval_dir / "with_skill" / "outputs"
    output_subdir.mkdir(parents=True, exist_ok=True)

    # Run claude with skill
    cmd = [
        "claude",
        "-p", prompt,
        "--print-only",
    ]

    # Find project root
    project_root = Path.cwd()
    for parent in [project_root, *project_root.parents]:
        if (parent / ".claude").is_dir():
            project_root = parent
            break

    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(project_root),
            env=env,
        )

        output_file = output_subdir / "output.txt"
        output_file.write_text(result.stdout)

        # Check if output seems reasonable
        passed = len(result.stdout) > 100  # Basic check

        return {
            "eval_id": eval_id,
            "passed": passed,
            "output_length": len(result.stdout),
            "return_code": result.returncode
        }
    except subprocess.TimeoutExpired:
        return {
            "eval_id": eval_id,
            "passed": False,
            "error": "timeout"
        }
    except Exception as e:
        return {
            "eval_id": eval_id,
            "passed": False,
            "error": str(e)
        }


def main():
    parser = argparse.ArgumentParser(description="Run functional evaluation for a skill")
    parser.add_argument("--evals", required=True, help="Path to evals.json file")
    parser.add_argument("--skill-path", required=True, help="Path to skill directory")
    parser.add_argument("--output", default=None, help="Output directory (default: <skill>-workspace/iteration-1)")
    parser.add_argument("--workers", type=int, default=3, help="Number of parallel workers")
    parser.add_argument("--timeout", type=int, default=120, help="Timeout per eval in seconds")
    args = parser.parse_args()

    # Load evals
    evals_path = Path(args.evals)
    evals_data = json.loads(evals_path.read_text(encoding='utf-8'))
    evals = evals_data.get("evals", [])

    skill_path = Path(args.skill_path)
    skill_name = skill_path.name

    # Determine output directory
    if args.output:
        output_dir = args.output
    else:
        workspace = skill_path.parent / f"{skill_name}-workspace"
        output_dir = workspace / "iteration-1"
        output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Running {len(evals)} functional evals for skill: {skill_name}")
    print(f"Output directory: {output_dir}")
    print("=" * 60)

    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {}
        for eval_item in evals:
            future = executor.submit(
                run_single_eval,
                eval_item,
                str(skill_path),
                str(output_dir),
                args.timeout,
            )
            futures[future] = eval_item

        for future in as_completed(futures):
            eval_item = futures[future]
            eval_id = eval_item["id"]
            try:
                result = future.result()
                results.append(result)
                status = "PASS" if result["passed"] else "FAIL"
                error_info = f" ({result.get('error', '')})" if "error" in result else ""
                print(f"  [{status}] eval-{eval_id}: {eval_item['prompt'][:40]}...{error_info}")
            except Exception as e:
                print(f"  [ERROR] eval-{eval_id}: {str(e)}")
                results.append({"eval_id": eval_id, "passed": False, "error": str(e)})

    # Summary
    passed = sum(1 for r in results if r["passed"])
    total = len(results)
    print("=" * 60)
    print(f"RESULT: {passed}/{total} passed ({100*passed//total}%)")

    # Save results
    results_file = Path(output_dir) / "func_eval_results.json"
    results_file.write_text(json.dumps({
        "summary": {"passed": passed, "total": total},
        "results": results
    }, indent=2, ensure_ascii=False))
    print(f"\nResults saved to: {results_file}")


if __name__ == "__main__":
    main()