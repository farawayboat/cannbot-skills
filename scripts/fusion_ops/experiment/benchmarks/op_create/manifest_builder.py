"""Build op_create manifests from operator_catalog.json with filter criteria."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any


DEFAULT_TEST_MATRICES: dict[str, dict[str, Any]] = {
    "elementwise": {
        "shapes": [[1, 256], [4, 1024], [16, 4096], [64, 8192]],
        "dtypes": ["fp16", "fp32"],
    },
    "reduction": {
        "shapes": [[4, 1024], [16, 4096], [1, 8, 256, 256]],
        "dtypes": ["fp16", "fp32"],
    },
    "normalization": {
        "shapes": [[4, 1024], [16, 4096], [2, 16, 1024]],
        "dtypes": ["fp16", "fp32"],
    },
    "advanced": {
        "shapes": [[4, 1024], [16, 4096]],
        "dtypes": ["fp32"],
    },
}

_PATTERN_TO_MATRIX = {
    "elementwise": "elementwise",
    "activation": "elementwise",
    "broadcast": "elementwise",
    "conversion": "elementwise",
    "foreach": "elementwise",
    "reduction": "reduction",
    "normalization": "normalization",
    "attention": "advanced",
    "convolution": "advanced",
    "index_scatter": "advanced",
    "moe": "advanced",
    "pooling": "advanced",
    "rnn": "advanced",
}

_DEFAULT_CATALOG_PATH = (
    Path(__file__).resolve().parent.parent.parent.parent.parent.parent
    / "teams"
    / "ascendc-fusion-ops-team"
    / "references"
    / "operator_catalog.json"
)


def load_catalog(path: str | Path | None = None) -> dict:
    """Load operator_catalog.json."""

    resolved = Path(path) if path is not None else _DEFAULT_CATALOG_PATH
    with open(resolved, encoding="utf-8") as fh:
        return json.load(fh)


def filter_catalog(
    catalog: dict,
    *,
    platform: str | None = None,
    patterns: list[str] | None = None,
    repos: list[str] | None = None,
    complexity_range: tuple[int, int] | None = None,
) -> list[dict]:
    """Filter the operator catalog and return matching operator entries."""

    operators: dict[str, dict] = catalog.get("operators", {})
    results: list[dict] = []
    platform_lower = platform.lower() if platform else None

    for op_name, info in operators.items():
        if platform_lower is not None:
            socs = [soc.lower() for soc in info.get("target_socs", [])]
            if platform_lower not in socs:
                continue

        if patterns is not None and info.get("pattern_type") not in patterns:
            continue

        if repos is not None and info.get("repo") not in repos:
            continue

        if complexity_range is not None:
            c_min, c_max = complexity_range
            complexity = info.get("complexity", 0)
            if not (c_min <= complexity <= c_max):
                continue

        entry = dict(info)
        entry["op_name"] = op_name
        results.append(entry)

    return results


def build_manifest(
    catalog: dict,
    *,
    experiment_id: str,
    platform: str,
    backend: str,
    patterns: list[str] | None = None,
    repos: list[str] | None = None,
    complexity_range: tuple[int, int] | None = None,
    cann: str = "$ASCEND_HOME_PATH",
    model: str = "",
    description: str = "",
) -> dict:
    """Build a manifest dict ready for serialization."""

    filtered = filter_catalog(
        catalog,
        platform=platform,
        patterns=patterns,
        repos=repos,
        complexity_range=complexity_range,
    )

    kernel_mode = _infer_kernel_mode(platform)
    operators = [
        {
            "op_name": op["op_name"],
            "repo": op.get("repo", ""),
            "category": op.get("category", ""),
            "pattern": op.get("pattern_type", "elementwise"),
            "complexity": op.get("complexity", 0),
            "kernel_mode": kernel_mode,
        }
        for op in filtered
    ]
    test_matrix = _select_test_matrix(filtered)

    return {
        "experiment_id": experiment_id,
        "description": description,
        "backend": backend,
        "cann": cann,
        "target_soc": platform,
        "model": model,
        "operators": operators,
        "test_matrix": test_matrix,
        "scoring": _default_scoring(),
        "thresholds": _default_thresholds(),
        "skip_compile": False,
    }


def _infer_kernel_mode(platform: str) -> str:
    if "910b" in platform.lower():
        return "membase"
    return "regbase"


def _select_test_matrix(operators: list[dict]) -> dict:
    if not operators:
        return dict(DEFAULT_TEST_MATRICES["elementwise"])

    pattern_counts: Counter[str] = Counter(op.get("pattern_type", "elementwise") for op in operators)
    most_common_pattern, _ = pattern_counts.most_common(1)[0]
    matrix_key = _PATTERN_TO_MATRIX.get(most_common_pattern, "elementwise")
    return dict(DEFAULT_TEST_MATRICES[matrix_key])


def _default_scoring() -> dict:
    return {
        "compile": 30,
        "precision": 50,
        "performance": 20,
    }


def _default_thresholds() -> dict:
    return {
        "compile_pass_rate": 0.8,
        "precision_pass_rate": 0.7,
        "atol": 1e-3,
        "rtol": 1e-3,
    }
