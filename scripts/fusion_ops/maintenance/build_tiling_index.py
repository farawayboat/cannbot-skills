#!/usr/bin/env python3
"""
Scan ops-* repositories and build a structured tiling index.

Usage:
    python scripts/maintenance/build_tiling_index.py [--output data/tiling_index.json]

The index groups operators by tiling pattern and identifies:
- Which tiling framework each operator uses
- Benchmark reference operators per pattern
- Matching signals (keywords, function names)
"""

import json
import os
import re
import sys
from pathlib import Path
from collections import defaultdict

from scripts.fusion_ops.config import cfg

# Repos to scan
REPOS = [
    ("ops-math", str(cfg.workspace_root / "ops-math")),
    ("ops-nn", str(cfg.workspace_root / "ops-nn")),
    ("ops-cv", str(cfg.workspace_root / "ops-cv")),
    ("ops-transformer", str(cfg.workspace_root / "ops-transformer")),
]

# Pattern detection signals in tiling files
FRAMEWORK_SIGNALS = {
    "atvoss_reduce": [
        r"Tiling4ReduceOp",
        r"atvoss/reduce/reduce_tiling",
        r"ReduceOpCompileInfo",
        r"ReduceTilingKey",
    ],
    "ElewiseBaseTiling": [
        r"ElewiseBaseTiling",
        r"atvoss/elewise/elewise_tiling",
        r"elewise_base_struct",
    ],
    "BroadcastBaseTiling": [
        r"BroadcastBaseTiling",
        r"atvoss/broadcast/broadcast_tiling",
        r"broadcast_base_struct",
    ],
}

# Category-to-pattern heuristics
CATEGORY_PATTERN_MAP = {
    "math": "elementwise",
    "activation": "elementwise",
    "conversion": "elementwise",
    "random": "custom",
    "loss": "loss",
    "norm": "normalization",
    "index": "index_scatter",
    "image": "interpolation",
    "matmul": "custom",
    "conv": "custom",
    "attention": "custom",
    "moe": "custom",
    "posembedding": "custom",
    "objdetect": "custom",
}

# Benchmark operators per pattern (manually curated)
BENCHMARK_OPS = {
    "reduction": "reduce_sum_v2",
    "normalization": "rms_norm",
    "loss": "smooth_l1_loss_v2",
    "index_scatter": "gather_elements_v3",
    "interpolation": "upsample_nearest3d",
    "elementwise": "abs",
    "broadcast": "add",
}


def detect_tiling_framework(tiling_content: str) -> str:
    """Detect which tiling framework is used based on file content."""
    for framework, signals in FRAMEWORK_SIGNALS.items():
        for signal in signals:
            if re.search(signal, tiling_content):
                return framework
    return "custom"


def detect_pattern_from_code(tiling_content: str, category: str) -> str:
    """Detect tiling pattern from code content and category."""
    # Code-based detection (highest priority)
    if re.search(r"Tiling4ReduceOp|ReduceOp|ReduceSumOp|ReduceMaxOp", tiling_content):
        # Check if it's a loss (has both elewise and reduce)
        if re.search(r"ElewiseBaseTiling", tiling_content):
            return "loss"
        return "reduction"
    if re.search(r"ElewiseBaseTiling", tiling_content):
        return "elementwise"
    if re.search(r"BroadcastBaseTiling", tiling_content):
        return "broadcast"

    # Category-based fallback
    return CATEGORY_PATTERN_MAP.get(category, "custom")


def has_workspace(tiling_content: str) -> bool:
    """Check if operator uses workspace."""
    return bool(re.search(r"GetWorkspaceSizes|SetWorkspace|WORKSPACE", tiling_content))


def has_multi_pass(tiling_content: str) -> bool:
    """Check if operator uses multi-pass tiling."""
    return bool(re.search(
        r"(two.?pass|split|SPLIT|multi.?pass|ubLoop|ub_loop|colBuffer)", tiling_content
    ))


def get_tilingkey_scheme(tiling_content: str) -> str:
    """Detect TilingKey encoding scheme."""
    if re.search(r"GET_TPL_TILING_KEY", tiling_content):
        # Count parameters
        match = re.search(r"GET_TPL_TILING_KEY\(([^)]+)\)", tiling_content)
        if match:
            params = match.group(1).split(",")
            return f"GET_TPL_TILING_KEY({len(params)}-param)"
    if re.search(r"SetTilingKey", tiling_content):
        return "SetTilingKey(manual)"
    return "unknown"


def detect_platforms(op_dir: Path) -> list:
    """Detect which platforms are supported."""
    platforms = []
    if (op_dir / "op_host" / "arch35").exists():
        platforms.append("ascend950")
    if (op_dir / "op_host" / "pipeline").exists():
        platforms.append("ascend910b")
    # Some operators have tiling directly in op_host/ without arch35/pipeline subdirs
    if not platforms:
        tiling_files = list(op_dir.glob("op_host/*tiling*.cpp"))
        if tiling_files:
            for f in tiling_files:
                if "arch35" in f.name:
                    platforms.append("ascend950")
                elif "pipeline" in f.name:
                    platforms.append("ascend910b")
            if not platforms:
                platforms.append("unknown")
    return platforms


def find_tiling_file(op_dir: Path) -> Path | None:
    """Find the primary tiling file for an operator."""
    # Prefer arch35 tiling
    arch35_files = list(op_dir.glob("op_host/arch35/*tiling*arch35*.cpp"))
    if arch35_files:
        return arch35_files[0]

    # Fall back to pipeline tiling
    pipeline_files = list(op_dir.glob("op_host/pipeline/*tiling*pipeline*.cpp"))
    if pipeline_files:
        return pipeline_files[0]

    # Fall back to any tiling file in op_host/
    tiling_files = list(op_dir.glob("op_host/*tiling*.cpp"))
    if tiling_files:
        return tiling_files[0]

    return None


def scan_operator(op_dir: Path, repo_name: str, category: str) -> dict | None:
    """Scan a single operator directory and extract tiling metadata."""
    op_name = op_dir.name

    # Must have op_host directory
    if not (op_dir / "op_host").exists():
        return None

    tiling_file = find_tiling_file(op_dir)
    if tiling_file is None:
        return None

    try:
        tiling_content = tiling_file.read_text(errors="ignore")
    except Exception:
        return None

    framework = detect_tiling_framework(tiling_content)
    pattern_type = detect_pattern_from_code(tiling_content, category)
    platforms = detect_platforms(op_dir)

    return {
        "op_name": op_name,
        "repo": repo_name,
        "category": category,
        "pattern_type": pattern_type,
        "tiling_framework": framework,
        "custom_tiling": framework == "custom",
        "multi_pass": has_multi_pass(tiling_content),
        "has_workspace": has_workspace(tiling_content),
        "platforms": platforms,
        "tilingkey_scheme": get_tilingkey_scheme(tiling_content),
        "tiling_file": str(tiling_file.relative_to(cfg.workspace_root)),
    }


def scan_all_repos() -> list:
    """Scan all repos and collect operator tiling metadata."""
    operators = []

    for repo_name, repo_path in REPOS:
        repo_dir = Path(repo_path)
        if not repo_dir.exists():
            print(f"  Warning: {repo_path} does not exist, skipping")
            continue

        # Scan each category directory
        for category_dir in sorted(repo_dir.iterdir()):
            if not category_dir.is_dir():
                continue
            if category_dir.name in ("CMakeLists.txt", "common", "examples", "tests", "op_host", "op_kernel"):
                continue

            category = category_dir.name

            # Scan each operator in this category
            for op_dir in sorted(category_dir.iterdir()):
                if not op_dir.is_dir():
                    continue
                if op_dir.name.startswith(".") or op_dir.name == "CMakeLists.txt":
                    continue
                if op_dir.name in ("common", "examples", "tests"):
                    continue

                result = scan_operator(op_dir, repo_name, category)
                if result:
                    operators.append(result)

    return operators


def build_pattern_index(operators: list) -> dict:
    """Group operators by pattern and build the final index."""
    by_pattern = defaultdict(list)
    for op in operators:
        by_pattern[op["pattern_type"]].append(op)

    index = {
        "metadata": {
            "total_operators": len(operators),
            "patterns": list(by_pattern.keys()),
            "generated_by": "scripts/fusion_ops/maintenance/build_tiling_index.py",
        },
        "patterns": {},
    }

    for pattern, ops in sorted(by_pattern.items()):
        benchmark = BENCHMARK_OPS.get(pattern)
        benchmark_op = None
        if benchmark:
            for op in ops:
                if op["op_name"] == benchmark:
                    benchmark_op = op
                    break

        index["patterns"][pattern] = {
            "count": len(ops),
            "benchmark_op": benchmark_op,
            "matching_signals": _get_matching_signals(pattern),
            "operators": [
                {
                    "op_name": op["op_name"],
                    "repo": op["repo"],
                    "category": op["category"],
                    "tiling_framework": op["tiling_framework"],
                    "platforms": op["platforms"],
                    "tiling_file": op["tiling_file"],
                }
                for op in ops
            ],
        }

    return index


def _get_matching_signals(pattern: str) -> dict:
    """Return matching signals for a pattern type."""
    signals = {
        "reduction": {
            "keywords": ["reduce", "sum", "max", "min", "mean", "prod", "dot", "l2_loss"],
            "functions": ["Tiling4ReduceOp", "ReduceSumOp", "ReduceMaxOp", "ReduceMinOp"],
        },
        "normalization": {
            "keywords": ["norm", "layer_norm", "batch_norm", "group_norm", "rms_norm", "instance_norm"],
            "functions": ["numRow", "numCol", "blockFactor", "colFoldFactor"],
        },
        "index_scatter": {
            "keywords": ["gather", "scatter", "index", "masked", "put"],
            "functions": ["CalcStride", "indexDtype", "xStrideArr"],
        },
        "loss": {
            "keywords": ["loss", "entropy", "kl_div", "margin"],
            "functions": ["ElewiseBaseTiling", "Tiling4ReduceOp", "reduction"],
        },
        "interpolation": {
            "keywords": ["upsample", "resize", "bicubic", "bilinear", "nearest", "grid_sample"],
            "functions": ["scaleH", "scaleW", "alignCorners", "FindBest"],
        },
        "elementwise": {
            "keywords": ["abs", "exp", "log", "sqrt", "neg", "relu", "sigmoid", "tanh", "cast"],
            "functions": ["ElewiseBaseTiling", "DoTiling"],
        },
        "broadcast": {
            "keywords": ["add", "sub", "mul", "div", "pow", "maximum", "minimum"],
            "functions": ["BroadcastBaseTiling"],
        },
    }
    return signals.get(pattern, {"keywords": [], "functions": []})


def main():
    output_path = "data/tiling_index.json"
    if len(sys.argv) > 2 and sys.argv[1] == "--output":
        output_path = sys.argv[2]

    print("Scanning ops-* repositories...")
    operators = scan_all_repos()
    print(f"  Found {len(operators)} operators with tiling implementations")

    print("Building pattern index...")
    index = build_pattern_index(operators)

    # Write output
    full_path = cfg.project_root / output_path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    with open(full_path, "w") as f:
        json.dump(index, f, indent=2, ensure_ascii=False)

    print(f"Index written to {full_path}")

    # Print summary
    print("\nPattern summary:")
    for pattern, data in sorted(index["patterns"].items()):
        benchmark = data["benchmark_op"]["op_name"] if data["benchmark_op"] else "none"
        print(f"  {pattern:20s}: {data['count']:3d} operators (benchmark: {benchmark})")


if __name__ == "__main__":
    main()
