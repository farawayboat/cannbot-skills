#!/usr/bin/env python3
"""Module 4: Precision comparison between original and AI-generated operator outputs."""

import numpy as np
from pathlib import Path


def compare_precision(
    original_output: np.ndarray | None,
    generated_output: np.ndarray | None,
    golden_output: np.ndarray | None,
) -> dict:
    """Compare precision between original, generated, and golden outputs."""
    result = {}

    if original_output is not None and golden_output is not None:
        result["original_vs_golden"] = _compute_metrics(original_output, golden_output)

    if generated_output is not None and golden_output is not None:
        result["generated_vs_golden"] = _compute_metrics(generated_output, golden_output)

    if original_output is not None and generated_output is not None:
        result["original_vs_generated"] = _compute_metrics(original_output, generated_output)

    gen_golden = result.get("generated_vs_golden", {})
    cos_sim = gen_golden.get("cos_sim", 0)
    if cos_sim >= 0.9999:
        result["verdict"] = "PASS"
        result["grade"] = "A"
    elif cos_sim >= 0.999:
        result["verdict"] = "PASS"
        result["grade"] = "B"
    elif cos_sim >= 0.99:
        result["verdict"] = "MARGINAL"
        result["grade"] = "C"
    else:
        result["verdict"] = "FAIL"
        result["grade"] = "D"

    return result


def _compute_metrics(a: np.ndarray, b: np.ndarray) -> dict:
    """Compute precision metrics between two arrays."""
    a_flat = a.flatten().astype(np.float64)
    b_flat = b.flatten().astype(np.float64)

    if a_flat.shape != b_flat.shape:
        return {"error": f"Shape mismatch: {a.shape} vs {b.shape}"}

    dot = np.dot(a_flat, b_flat)
    norm_a = np.linalg.norm(a_flat)
    norm_b = np.linalg.norm(b_flat)
    if norm_a == 0 and norm_b == 0:
        cos_sim = 1.0
    elif norm_a == 0 or norm_b == 0:
        cos_sim = 0.0
    else:
        cos_sim = float(dot / (norm_a * norm_b))

    abs_diff = np.abs(a_flat - b_flat)
    max_abs_err = float(np.max(abs_diff))
    rmse = float(np.sqrt(np.mean(abs_diff ** 2)))

    return {
        "cos_sim": cos_sim,
        "max_abs_err": max_abs_err,
        "rmse": rmse,
    }


def grade_precision(worst_cos_sim: float) -> str:
    """Assign letter grade based on worst cos_sim across all test cases."""
    if worst_cos_sim >= 0.9999:
        return "A"
    elif worst_cos_sim >= 0.999:
        return "B"
    elif worst_cos_sim >= 0.99:
        return "C"
    return "D"
