"""Build experiment manifests from operator_catalog.json with filter criteria.

Typical usage::

    from scripts.fusion_ops.experiment.manifest_builder import build_manifest, load_catalog

    catalog = load_catalog()
    manifest = build_manifest(
        catalog=catalog,
        experiment_id="my_exp_001",
        platform="ascend950",
        backend="cannsim",
        patterns=["elementwise", "activation"],
        repos=["ops-math", "ops-nn"],
    )
"""

import json
from collections import Counter
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Default test matrices (keyed by pattern_type)
# ---------------------------------------------------------------------------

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

# Pattern types that map to the matrices above.  All others fall back to
# "elementwise".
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

# ---------------------------------------------------------------------------
# Catalog path
# ---------------------------------------------------------------------------

_DEFAULT_CATALOG_PATH = (
    Path(__file__).resolve().parent.parent.parent.parent
    / "teams"
    / "ascendc-fusion-ops-team"
    / "references"
    / "operator_catalog.json"
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def load_catalog(path: str | Path | None = None) -> dict:
    """Load operator_catalog.json and return the parsed dict.

    Parameters
    ----------
    path:
        Explicit path to the JSON file.  Defaults to the canonical catalog
        location inside ``teams/ascendc-fusion-ops-team/references/``.
    """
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
    """Filter the operator catalog and return a list of operator dicts.

    Each returned dict is a copy of the original operator info with an
    ``op_name`` key added.

    Parameters
    ----------
    catalog:
        Parsed operator catalog (output of :func:`load_catalog`).
    platform:
        Target SoC string, e.g. ``"ascend950"`` or ``"ascend910b"``.
        The check is case-insensitive.  Only operators whose
        ``target_socs`` list contains the platform are returned.
    patterns:
        List of ``pattern_type`` values to include (e.g.
        ``["elementwise", "activation"]``).  *None* means no filtering.
    repos:
        List of repo names to include (e.g. ``["ops-math", "ops-nn"]``).
        *None* means no filtering.
    complexity_range:
        ``(min, max)`` tuple (inclusive) for the ``complexity`` field.
        Operators without a ``complexity`` field are treated as 0.
        *None* means no filtering.

    Returns
    -------
    list[dict]
        Filtered operator entries, each with ``op_name`` injected.
    """
    operators: dict[str, dict] = catalog.get("operators", {})
    results: list[dict] = []

    plat_lower = platform.lower() if platform else None

    for op_name, info in operators.items():
        # --- platform filter ---
        if plat_lower is not None:
            socs = [s.lower() for s in info.get("target_socs", [])]
            if plat_lower not in socs:
                continue

        # --- pattern filter ---
        if patterns is not None:
            if info.get("pattern_type") not in patterns:
                continue

        # --- repo filter ---
        if repos is not None:
            if info.get("repo") not in repos:
                continue

        # --- complexity filter ---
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
    """Build a complete experiment manifest JSON dict.

    Parameters
    ----------
    catalog:
        Parsed operator catalog.
    experiment_id:
        Unique identifier for this experiment run.
    platform:
        Target SoC (e.g. ``"ascend950"`` or ``"ascend910b"``).  Used for
        filtering **and** for inferring ``kernel_mode``.
    backend:
        Backend name passed through to the manifest (e.g. ``"cannsim"``
        or ``"pytorch"``).
    patterns, repos, complexity_range:
        Filter criteria forwarded to :func:`filter_catalog`.
    cann:
        Path to CANN toolkit (defaults to ``"$ASCEND_HOME_PATH"``).
    model:
        Model identifier string (e.g. ``"claude-opus-4"``).
    description:
        Human-readable description of the experiment.

    Returns
    -------
    dict
        Manifest dict ready to serialise as JSON and load with
        ``scripts.fusion_ops.experiment.manifest.Experiment.load()``.
    """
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


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------


def _infer_kernel_mode(platform: str) -> str:
    """Return ``"membase"`` for ascend910b, ``"regbase"`` otherwise."""
    if "910b" in platform.lower():
        return "membase"
    return "regbase"


def _select_test_matrix(operators: list[dict]) -> dict:
    """Pick the test matrix for the most common pattern among operators.

    Falls back to ``"elementwise"`` when no operators are present or the
    dominant pattern is not in :data:`DEFAULT_TEST_MATRICES`.
    """
    if not operators:
        return dict(DEFAULT_TEST_MATRICES["elementwise"])

    pattern_counts: Counter[str] = Counter(
        op.get("pattern_type", "elementwise") for op in operators
    )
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
