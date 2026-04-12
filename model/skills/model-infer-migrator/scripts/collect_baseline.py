#!/usr/bin/env python3
"""Collect baseline performance data from ModelRunner inference logs.

Parses prefill/decode timing from the framework's log output, collects
environment information (NPU model, CANN/torch/torch_npu versions), and
writes baseline_metadata.json.

Usage:
    python3 collect_baseline.py \
        --log-file log_0.log \
        --model-name qwen3-0.6b \
        --output ./baseline/baseline_metadata.json
"""

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime


def parse_args():
    parser = argparse.ArgumentParser(
        description="Collect baseline performance data from ModelRunner logs."
    )
    parser.add_argument(
        "--log-file", required=True, help="Path to the inference log file."
    )
    parser.add_argument(
        "--output",
        default="./baseline/baseline_metadata.json",
        help="Output path for baseline_metadata.json.",
    )
    parser.add_argument(
        "--model-name", default="", help="Model name (auto-read from YAML if --yaml-file given)."
    )
    parser.add_argument(
        "--model-source", default="", help="Model source HF link (optional)."
    )
    parser.add_argument(
        "--yaml-file", default="", help="YAML config path. If given, model_name is read from it automatically."
    )
    args = parser.parse_args()

    # Auto-read model_name from YAML if provided
    if args.yaml_file and not args.model_name:
        try:
            import yaml
            with open(args.yaml_file, "r") as f:
                cfg = yaml.safe_load(f)
            args.model_name = cfg.get("model_name", "")
        except Exception:
            pass

    if not args.model_name:
        parser.error("--model-name is required (or provide --yaml-file to auto-detect)")

    return args


# ---------------------------------------------------------------------------
# Log parsing
# ---------------------------------------------------------------------------

def parse_log(log_path, model_name):
    """Parse ModelRunner log to extract prefill/decode timings and output text.

    The framework runs warmup first (model_generate with warm_up=True), then
    the formal inference (model_generate without warm_up).  Both phases emit
    per-step timing lines of the form:

        {model_name} inference time cost of prefill is {X} ms
        {model_name} inference time cost of decode is {X} ms

    Only the formal phase emits the average line:

        {model_name} average inference time cost is {X} ms

    Strategy: collect all prefill and decode timing entries.  The *last*
    prefill entry belongs to the formal phase (warmup has its own prefill,
    formal has its own).  For decode, the formal phase's entries come after
    the formal prefill.  We locate the formal prefill and take everything
    after it as formal decode entries.

    Returns (prefill_ms, decode_avg_ms, output_text).
    """

    # Escape model_name for regex safety
    name_pat = re.escape(model_name)

    pat_prefill = re.compile(
        rf"{name_pat}\s+inference time cost of prefill is\s+([\d.]+)\s*ms"
    )
    pat_decode = re.compile(
        rf"{name_pat}\s+inference time cost of decode is\s+([\d.]+)\s*ms"
    )
    pat_avg = re.compile(
        rf"{name_pat}\s+average inference time cost is\s+([\d.]+)\s*ms"
    )
    # Two variants produced by detokenize_outputs:
    #   "Inference decode result for batch 0: \n..."
    #   "Inference decode result: \n..."
    pat_result = re.compile(
        r"Inference decode result(?:\s+for batch \d+)?:\s*$"
    )

    prefill_times = []   # (line_index, ms)
    decode_times = []    # (line_index, ms)
    avg_time = None
    output_text = ""

    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
        lines = f.readlines()

    for idx, line in enumerate(lines):
        m = pat_prefill.search(line)
        if m:
            prefill_times.append((idx, float(m.group(1))))
            continue

        m = pat_decode.search(line)
        if m:
            decode_times.append((idx, float(m.group(1))))
            continue

        m = pat_avg.search(line)
        if m:
            avg_time = float(m.group(1))
            continue

        if pat_result.search(line):
            # The output text is on the next line(s).  Grab the next
            # non-empty line as the output text.
            for subsequent in lines[idx + 1:]:
                stripped = subsequent.strip()
                if stripped:
                    output_text = stripped
                    break

    # --- Determine formal-phase prefill ---
    # The last prefill entry is from the formal run (warmup runs first).
    prefill_ms = None
    formal_prefill_line = -1
    if prefill_times:
        formal_prefill_line, prefill_ms = prefill_times[-1]

    # --- Determine formal-phase decode avg ---
    decode_avg_ms = avg_time  # prefer the framework's own average

    if decode_avg_ms is None and formal_prefill_line >= 0:
        # Fallback: manually average formal-phase decode entries
        formal_decode = [
            ms for (li, ms) in decode_times if li > formal_prefill_line
        ]
        if formal_decode:
            decode_avg_ms = sum(formal_decode) / len(formal_decode)

    return prefill_ms, decode_avg_ms, output_text


# ---------------------------------------------------------------------------
# Environment collection
# ---------------------------------------------------------------------------

def _run_cmd(cmd):
    """Run a shell command and return stripped stdout, or empty string."""
    try:
        result = subprocess.run(
            cmd, shell=True, capture_output=True, text=True, timeout=30
        )
        return result.stdout.strip()
    except Exception:
        return ""


def get_npu_info():
    """Parse npu-smi info to extract NPU model and card count."""
    raw = _run_cmd("npu-smi info")
    if not raw:
        return "unknown", 0

    # NPU model: look for "Ascend XXX" or "Atlas XXX" in the Name column
    model_pat = re.compile(r"((?:Ascend|Atlas)\s+\S+)")
    models = model_pat.findall(raw)
    npu_model = models[0] if models else "unknown"

    # Card count: count unique NPU IDs.  npu-smi info prints a table whose
    # rows start with "  <npu_id>  " after the header.  We count lines
    # matching the NPU-ID column pattern.
    id_pat = re.compile(r"^\s+(\d+)\s+", re.MULTILINE)
    npu_ids = set(id_pat.findall(raw))
    num_cards = len(npu_ids) if npu_ids else 0

    return npu_model, num_cards


def get_cann_version():
    """Get CANN toolkit version."""
    # Try the toolkit version file first
    version_paths = [
        "/usr/local/Ascend/ascend-toolkit/latest/version.cfg",
        "/usr/local/Ascend/ascend-toolkit/latest/ascend_toolkit_install.info",
    ]
    for vp in version_paths:
        if os.path.isfile(vp):
            try:
                with open(vp, "r") as f:
                    content = f.read()
                # Look for version pattern like 8.5.0 or similar
                m = re.search(r"(\d+\.\d+\.\d+(?:\.\w+)?)", content)
                if m:
                    return m.group(1)
            except Exception:
                pass

    # Fallback: parse output of a known binary
    raw = _run_cmd(
        "cat /usr/local/Ascend/ascend-toolkit/latest/version.cfg 2>/dev/null"
    )
    if raw:
        m = re.search(r"(\d+\.\d+\.\d+(?:\.\w+)?)", raw)
        if m:
            return m.group(1)

    return "unknown"


def get_python_pkg_version(pkg_name):
    """Get version of an installed Python package."""
    try:
        # Use importlib.metadata (Python 3.8+)
        from importlib.metadata import version
        return version(pkg_name)
    except Exception:
        pass

    # Fallback: pip show
    raw = _run_cmd(f"pip3 show {pkg_name} 2>/dev/null")
    m = re.search(r"Version:\s*(\S+)", raw)
    return m.group(1) if m else "unknown"


def collect_environment():
    """Collect environment information."""
    npu_model, num_cards = get_npu_info()
    return {
        "npu_model": npu_model,
        "num_cards": num_cards,
        "cann_version": get_cann_version(),
        "pytorch_version": get_python_pkg_version("torch"),
        "torch_npu_version": get_python_pkg_version("torch_npu"),
        "exe_mode": "eager",
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    args = parse_args()

    if not os.path.isfile(args.log_file):
        print(f"ERROR: log file not found: {args.log_file}", file=sys.stderr)
        sys.exit(1)

    prefill_ms, decode_avg_ms, output_text = parse_log(
        args.log_file, args.model_name
    )

    if prefill_ms is None:
        print(
            "WARNING: no prefill timing found in log, setting to null.",
            file=sys.stderr,
        )
    if decode_avg_ms is None:
        print(
            "WARNING: no decode average timing found in log, setting to null.",
            file=sys.stderr,
        )

    metadata = {
        "timestamp": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "environment": collect_environment(),
        "model_config": {
            "model_name": args.model_name,
            "model_source": args.model_source,
        },
        "performance": {
            "prefill_ms": prefill_ms,
            "decode_avg_ms": decode_avg_ms,
            "output_text": output_text,
        },
    }

    output_dir = os.path.dirname(args.output)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)

    print(f"Baseline metadata written to {args.output}")


if __name__ == "__main__":
    main()
