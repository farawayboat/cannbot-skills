#!/usr/bin/env python3
"""Tests for scripts/fusion_ops/experiment/manifest_builder.py

Covers:
- filter_by_platform (910b filters out 950-only ops)
- filter_by_pattern
- filter_by_repo
- no_filters_returns_all
- build_basic_manifest structure
- kernel_mode inference for 910b and 950
- test_matrix selection differs by pattern
"""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.benchmarks.op_create.manifest_builder import (
    filter_catalog,
    build_manifest,
    DEFAULT_TEST_MATRICES,
)

# ---------------------------------------------------------------------------
# Mini inline catalog fixture (3 operators)
# ---------------------------------------------------------------------------

MINI_CATALOG = {
    "metadata": {
        "total_operators": 3,
        "generated_at": "2026-01-01T00:00:00",
        "repos": {"ops-math": 2, "ops-nn": 1},
    },
    "operators": {
        "relu": {
            "class_name": "Relu",
            "repo": "ops-nn",
            "category": "activation",
            "inputs": [{"name": "x", "param_type": "REQUIRED"}],
            "outputs": [{"name": "y", "param_type": "REQUIRED"}],
            "attrs": [],
            "dtypes": ["fp16", "fp32"],
            "kernel_file": "relu_apt",
            "target_socs": ["ascend950"],
            "files": {},
            "pattern_type": "elementwise",
        },
        "add": {
            "class_name": "Add",
            "repo": "ops-math",
            "category": "arithmetic",
            "inputs": [
                {"name": "x", "param_type": "REQUIRED"},
                {"name": "y", "param_type": "REQUIRED"},
            ],
            "outputs": [{"name": "z", "param_type": "REQUIRED"}],
            "attrs": [],
            "dtypes": ["fp16", "fp32", "bf16"],
            "kernel_file": "add_apt",
            "target_socs": ["ascend950", "ascend910b"],
            "files": {},
            "pattern_type": "elementwise",
        },
        "layer_norm": {
            "class_name": "LayerNorm",
            "repo": "ops-nn",
            "category": "normalization",
            "inputs": [{"name": "x", "param_type": "REQUIRED"}],
            "outputs": [{"name": "y", "param_type": "REQUIRED"}],
            "attrs": [],
            "dtypes": ["fp16", "fp32"],
            "kernel_file": "layer_norm_apt",
            "target_socs": ["ascend910b"],
            "files": {},
            "pattern_type": "normalization",
        },
    },
}


# ---------------------------------------------------------------------------
# filter_catalog tests
# ---------------------------------------------------------------------------


def test_no_filters_returns_all():
    results = filter_catalog(MINI_CATALOG)
    assert len(results) == 3
    names = {r["op_name"] for r in results}
    assert names == {"relu", "add", "layer_norm"}


def test_filter_by_platform_950():
    results = filter_catalog(MINI_CATALOG, platform="ascend950")
    names = {r["op_name"] for r in results}
    # relu (950 only) and add (950+910b) match; layer_norm (910b only) does not
    assert names == {"relu", "add"}


def test_filter_by_platform_910b_excludes_950_only():
    results = filter_catalog(MINI_CATALOG, platform="ascend910b")
    names = {r["op_name"] for r in results}
    # relu is 950-only, must be excluded
    assert "relu" not in names
    assert "add" in names
    assert "layer_norm" in names


def test_filter_by_pattern():
    results = filter_catalog(MINI_CATALOG, patterns=["normalization"])
    assert len(results) == 1
    assert results[0]["op_name"] == "layer_norm"


def test_filter_by_pattern_multiple():
    results = filter_catalog(MINI_CATALOG, patterns=["elementwise", "normalization"])
    names = {r["op_name"] for r in results}
    assert names == {"relu", "add", "layer_norm"}


def test_filter_by_repo():
    results = filter_catalog(MINI_CATALOG, repos=["ops-nn"])
    names = {r["op_name"] for r in results}
    assert names == {"relu", "layer_norm"}


def test_filter_by_repo_math():
    results = filter_catalog(MINI_CATALOG, repos=["ops-math"])
    assert len(results) == 1
    assert results[0]["op_name"] == "add"


def test_filter_by_complexity_range():
    # No ops have complexity field, so complexity defaults to 0
    # Range (0, 0) should return all (0 <= 0 <= 0)
    results = filter_catalog(MINI_CATALOG, complexity_range=(0, 0))
    assert len(results) == 3


def test_filter_by_complexity_range_excludes_all():
    # Range (1, 10) should exclude all since default complexity is 0
    results = filter_catalog(MINI_CATALOG, complexity_range=(1, 10))
    assert len(results) == 0


def test_filter_combined_platform_and_repo():
    results = filter_catalog(MINI_CATALOG, platform="ascend910b", repos=["ops-math"])
    assert len(results) == 1
    assert results[0]["op_name"] == "add"


def test_op_name_added_to_result():
    results = filter_catalog(MINI_CATALOG)
    for r in results:
        assert "op_name" in r
        assert isinstance(r["op_name"], str)
        assert len(r["op_name"]) > 0


def test_platform_matching_is_case_insensitive():
    results = filter_catalog(MINI_CATALOG, platform="Ascend950")
    names = {r["op_name"] for r in results}
    assert "relu" in names
    assert "add" in names


# ---------------------------------------------------------------------------
# build_manifest tests
# ---------------------------------------------------------------------------


def test_build_basic_manifest():
    manifest = build_manifest(
        catalog=MINI_CATALOG,
        experiment_id="test_exp_001",
        platform="ascend950",
        backend="cannsim",
    )
    assert manifest["experiment_id"] == "test_exp_001"
    assert manifest["backend"] == "cannsim"
    assert manifest["target_soc"] == "ascend950"
    assert isinstance(manifest["operators"], list)
    assert len(manifest["operators"]) > 0


def test_build_manifest_has_required_fields():
    manifest = build_manifest(
        catalog=MINI_CATALOG,
        experiment_id="exp001",
        platform="ascend910b",
        backend="pytorch",
    )
    required = ["experiment_id", "description", "backend", "cann", "target_soc",
                "operators", "test_matrix", "scoring", "thresholds"]
    for field in required:
        assert field in manifest, f"Missing field: {field}"


def test_build_manifest_operator_entries():
    manifest = build_manifest(
        catalog=MINI_CATALOG,
        experiment_id="exp001",
        platform="ascend950",
        backend="cannsim",
    )
    for op in manifest["operators"]:
        assert "op_name" in op
        assert "repo" in op
        assert "category" in op
        assert "pattern" in op
        assert "kernel_mode" in op


def test_kernel_mode_inferred_910b():
    manifest = build_manifest(
        catalog=MINI_CATALOG,
        experiment_id="exp001",
        platform="ascend910b",
        backend="pytorch",
    )
    for op in manifest["operators"]:
        assert op["kernel_mode"] == "membase", (
            f"Expected membase for 910b, got {op['kernel_mode']} for {op['op_name']}"
        )


def test_kernel_mode_inferred_950():
    manifest = build_manifest(
        catalog=MINI_CATALOG,
        experiment_id="exp001",
        platform="ascend950",
        backend="cannsim",
    )
    for op in manifest["operators"]:
        assert op["kernel_mode"] == "regbase", (
            f"Expected regbase for 950, got {op['kernel_mode']} for {op['op_name']}"
        )


def test_test_matrix_elementwise_for_950():
    # MINI_CATALOG 950 ops are all elementwise
    manifest = build_manifest(
        catalog=MINI_CATALOG,
        experiment_id="exp001",
        platform="ascend950",
        backend="cannsim",
    )
    expected = DEFAULT_TEST_MATRICES["elementwise"]
    assert manifest["test_matrix"]["shapes"] == expected["shapes"]
    assert manifest["test_matrix"]["dtypes"] == expected["dtypes"]


def test_test_matrix_normalization_for_910b():
    # MINI_CATALOG 910b ops: add (elementwise), layer_norm (normalization)
    # normalization count(1) == elementwise count(1), but most_common returns
    # the first encountered in a tie — either way, normalization filter should
    # produce normalization matrix when we explicitly filter by pattern
    manifest = build_manifest(
        catalog=MINI_CATALOG,
        experiment_id="exp001",
        platform="ascend910b",
        backend="pytorch",
        patterns=["normalization"],
    )
    expected = DEFAULT_TEST_MATRICES["normalization"]
    assert manifest["test_matrix"]["shapes"] == expected["shapes"]
    assert manifest["test_matrix"]["dtypes"] == expected["dtypes"]


def test_test_matrix_differs_by_pattern():
    manifest_elem = build_manifest(
        catalog=MINI_CATALOG,
        experiment_id="exp001",
        platform="ascend950",
        backend="cannsim",
        patterns=["elementwise"],
    )
    manifest_norm = build_manifest(
        catalog=MINI_CATALOG,
        experiment_id="exp002",
        platform="ascend910b",
        backend="pytorch",
        patterns=["normalization"],
    )
    # elementwise and normalization matrices differ in shapes
    assert manifest_elem["test_matrix"]["shapes"] != manifest_norm["test_matrix"]["shapes"]


def test_build_manifest_with_description_and_model():
    manifest = build_manifest(
        catalog=MINI_CATALOG,
        experiment_id="exp001",
        platform="ascend950",
        backend="cannsim",
        description="My test run",
        model="claude-opus-4",
    )
    assert manifest["description"] == "My test run"
    assert manifest["model"] == "claude-opus-4"


def test_build_manifest_with_custom_cann():
    manifest = build_manifest(
        catalog=MINI_CATALOG,
        experiment_id="exp001",
        platform="ascend950",
        backend="cannsim",
        cann="/custom/cann/path",
    )
    assert manifest["cann"] == "/custom/cann/path"


def test_build_manifest_filters_applied():
    # Filtering by repos=["ops-math"] on 950 platform should only include "add"
    manifest = build_manifest(
        catalog=MINI_CATALOG,
        experiment_id="exp001",
        platform="ascend950",
        backend="cannsim",
        repos=["ops-math"],
    )
    op_names = [op["op_name"] for op in manifest["operators"]]
    assert op_names == ["add"]


def test_default_test_matrices_structure():
    for pattern, matrix in DEFAULT_TEST_MATRICES.items():
        assert "shapes" in matrix, f"{pattern} missing shapes"
        assert "dtypes" in matrix, f"{pattern} missing dtypes"
        assert isinstance(matrix["shapes"], list)
        assert isinstance(matrix["dtypes"], list)
        assert len(matrix["shapes"]) > 0
        assert len(matrix["dtypes"]) > 0
