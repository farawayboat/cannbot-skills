#!/usr/bin/env python3
"""Run a single pytest case and extract its tiling key from plog.

Usage:
    python tilingkey_single.py \
        --op-path /path/to/operator \
        --case-id case00000
        [--log-dir /path/to/logs]

Output:
    stdout: case ID and tiling key value
    log file: {log_dir}/{op_name}_{case_id}.log
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys


PLOG_DIR = os.path.expanduser("~/ascend/log/debug/plog")


def parse_args():
    parser = argparse.ArgumentParser(description="Extract tiling key for single case")
    parser.add_argument("--op-path", required=True, help="Operator source directory")
    parser.add_argument("--case-id", required=True, help="Test case ID (e.g. case00000)")
    parser.add_argument("--log-dir", default=None, help="Output directory for per-case log")
    return parser.parse_args()


def deduce_op_name(op_path):
    """Deduce operator name from directory name."""
    return os.path.basename(os.path.abspath(op_path))


def find_test_file(op_path):
    """Find S6_test_*.py file in tests/whitebox/."""
    whitebox = os.path.join(op_path, "tests", "whitebox")
    candidates = glob.glob(os.path.join(whitebox, "S6_test_*.py"))
    if not candidates:
        print("ERROR: no S6_test_*.py found in tests/whitebox/")
        sys.exit(1)
    return candidates[0]


def clear_plog():
    """Remove all plog log files to ensure clean capture."""
    if not os.path.exists(PLOG_DIR):
        return
    for f in glob.glob(os.path.join(PLOG_DIR, "plog-*.log")):
        try:
            os.remove(f)
        except OSError:
            pass


def check_npu():
    """Check if NPU is available."""
    result = subprocess.run(
        ["python3", "-c", "import torch_npu; print(torch_npu.npu.is_available())"],
        capture_output=True, text=True, timeout=30,
    )
    if "True" in result.stdout:
        return True
    result = subprocess.run(
        ["python3", "-c", "import torch; print(torch.npu.is_available())"],
        capture_output=True, text=True, timeout=30,
    )
    return "True" in result.stdout


def run_single_case(test_file, case_id, op_path):
    """Run a single pytest case with logging enabled. Returns stdout+stderr."""
    env = os.environ.copy()
    env["ASCEND_GLOBAL_LOG_LEVEL"] = "1"
    result = subprocess.run(
        ["python3", "-m", "pytest", test_file, "-q", "--tb=short", "-k", case_id],
        cwd=op_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return result


def extract_key_from_plog():
    """Extract first 'Tiling Key: N' from the latest plog file."""
    files = sorted(
        glob.glob(os.path.join(PLOG_DIR, "plog-*.log")),
        key=os.path.getmtime,
        reverse=True,
    )
    pattern = re.compile(r"Tiling Key:\s*(\d+)")
    for fpath in files:
        try:
            with open(fpath, errors="ignore") as f:
                for line in f:
                    m = pattern.search(line)
                    if m:
                        return m.group(1), fpath
        except OSError:
            continue
    return "NOT_FOUND", None


def save_log(log_dir, op_name, case_id, plog_path):
    """Copy plog to {log_dir}/{op_name}_{case_id}.log."""
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, f"{op_name}_{case_id}.log")
    if plog_path and os.path.exists(plog_path):
        with open(plog_path, errors="ignore") as src:
            with open(log_path, "w") as dst:
                dst.write(src.read())
    return log_path


def main():
    args = parse_args()
    op_name = deduce_op_name(args.op_path)
    log_dir = args.log_dir or os.path.join(args.op_path, "tests", "whitebox", "tilingkey_logs")

    if not check_npu():
        print(f"SKIPPED: NPU unavailable")
        sys.exit(0)

    test_file = find_test_file(args.op_path)
    clear_plog()

    result = run_single_case(test_file, args.case_id, args.op_path)
    key, plog_path = extract_key_from_plog()
    log_path = save_log(log_dir, op_name, args.case_id, plog_path)

    print(f"{args.case_id} | tiling_key={key}")
    print(f"Log saved: {log_path}")

    if key == "NOT_FOUND":
        sys.exit(1)


if __name__ == "__main__":
    main()
