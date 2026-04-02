#!/usr/bin/env python3
"""Module 3: Performance comparison between original and AI-generated operators."""


def compare_performance(original_result: dict, generated_result: dict) -> dict:
    """Compare performance metrics from two cannsim runs."""
    orig_cycles = original_result.get("cycles")
    gen_cycles = generated_result.get("cycles")

    result = {
        "original_cycles": orig_cycles,
        "generated_cycles": gen_cycles,
        "original_pipeline": original_result.get("pipeline", {}),
        "generated_pipeline": generated_result.get("pipeline", {}),
    }

    if orig_cycles and gen_cycles and orig_cycles > 0:
        ratio = gen_cycles / orig_cycles
        result["ratio"] = round(ratio, 3)
        result["verdict"] = _perf_verdict(ratio)
        result["grade"] = _perf_grade(ratio)
    else:
        result["ratio"] = None
        result["verdict"] = "NO_DATA"
        result["grade"] = "N/A"

    return result


def _perf_verdict(ratio: float) -> str:
    if ratio < 0.95:
        return "FASTER"
    elif ratio <= 1.05:
        return "COMPARABLE"
    elif ratio <= 1.50:
        return "SLOWER"
    else:
        return "MUCH_SLOWER"


def _perf_grade(ratio: float) -> str:
    if ratio < 1.05:
        return "A"
    elif ratio < 1.20:
        return "B"
    elif ratio < 1.50:
        return "C"
    return "D"


def summarize_performance(results: list[dict]) -> dict:
    """Aggregate performance results across multiple test cases."""
    ratios = [r["ratio"] for r in results if r.get("ratio") is not None]
    if not ratios:
        return {"avg_ratio": None, "grade": "N/A", "test_count": 0}

    avg = sum(ratios) / len(ratios)
    return {
        "avg_ratio": round(avg, 3),
        "best_ratio": round(min(ratios), 3),
        "worst_ratio": round(max(ratios), 3),
        "test_count": len(ratios),
        "grade": _perf_grade(avg),
    }
