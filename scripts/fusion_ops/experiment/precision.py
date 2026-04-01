"""Precision comparison: cannsim output vs golden reference vs original."""

import numpy as np
from pathlib import Path


# Golden reference functions for the 5 simple ops
GOLDEN_FNS = {
    "rsqrt":  lambda x: 1.0 / np.sqrt(x),
    "sqrt":   lambda x: np.sqrt(x),
    "sin":    lambda x: np.sin(x),
    "log":    lambda x: np.log(x),
    "square": lambda x: x * x,
}


def compute_golden(op_name: str, input_array: np.ndarray) -> np.ndarray | None:
    """Compute golden reference output for a known operator."""
    fn = GOLDEN_FNS.get(op_name)
    if fn is None:
        return None
    return fn(input_array.astype(np.float64)).astype(input_array.dtype)


def compute_metrics(a: np.ndarray, b: np.ndarray) -> dict:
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
    return {
        "cos_sim": cos_sim,
        "max_abs_err": float(np.max(abs_diff)),
        "rmse": float(np.sqrt(np.mean(abs_diff ** 2))),
    }


def compare_three_way(
    generated_output: np.ndarray | None,
    original_output: np.ndarray | None,
    golden_output: np.ndarray | None,
) -> dict:
    """Three-way precision comparison: gen vs golden, orig vs golden, gen vs orig."""
    result = {}

    if generated_output is not None and golden_output is not None:
        result["generated_vs_golden"] = compute_metrics(generated_output, golden_output)

    if original_output is not None and golden_output is not None:
        result["original_vs_golden"] = compute_metrics(original_output, golden_output)

    if generated_output is not None and original_output is not None:
        result["generated_vs_original"] = compute_metrics(generated_output, original_output)

    # Overall verdict: prefer gen vs golden, fallback to gen vs original
    gvg = result.get("generated_vs_golden", {})
    if not gvg:
        gvg = result.get("generated_vs_original", {})
    cos_sim = gvg.get("cos_sim", 0)
    if cos_sim >= 0.9999:
        result["verdict"] = "PASS"
    elif cos_sim >= 0.999:
        result["verdict"] = "PASS_MARGINAL"
    elif cos_sim >= 0.99:
        result["verdict"] = "MARGINAL"
    else:
        result["verdict"] = "FAIL"

    return result


def summarize_precision(test_results: list[dict]) -> dict:
    """Aggregate precision across all test cases."""
    cos_sims = []
    for r in test_results:
        gvg = r.get("generated_vs_golden", {})
        if not gvg:
            gvg = r.get("generated_vs_original", {})
        if "cos_sim" in gvg:
            cos_sims.append(gvg["cos_sim"])

    if not cos_sims:
        return {"worst_cos_sim": None, "avg_cos_sim": None, "test_count": 0}

    return {
        "worst_cos_sim": min(cos_sims),
        "avg_cos_sim": sum(cos_sims) / len(cos_sims),
        "best_cos_sim": max(cos_sims),
        "test_count": len(cos_sims),
    }
