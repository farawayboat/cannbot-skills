"""Milestone-based scoring system for op_create evaluation."""


def compute_score(op_result: dict) -> dict:
    """Compute milestone score for a single operator evaluation result."""

    score = 0
    milestones = {}

    gates = op_result.get("gates", {})

    m0 = gates.get("post_spec", {}).get("passed", False)
    milestones["M0_spec"] = m0
    if m0:
        score += 5

    m1 = gates.get("post_design", {}).get("passed", False)
    milestones["M1_design"] = m1
    if m1:
        score += 5

    m2 = gates.get("post_implement", {}).get("passed", False)
    milestones["M2_code"] = m2
    if m2:
        score += 10

    m3 = gates.get("post_compile", {}).get("passed", False)
    milestones["M3_compile"] = m3
    if m3:
        score += 20

    prec = op_result.get("precision")
    worst_cos = prec.get("worst_cos_sim") if prec else None
    m4 = worst_cos is not None and worst_cos >= 0.999
    milestones["M4_precision"] = m4
    if m4:
        score += 35

    perf = op_result.get("performance")
    avg_ratio = perf.get("avg_ratio") if perf else None
    m5 = avg_ratio is not None and avg_ratio < 1.50
    milestones["M5_perf_ok"] = m5
    if m5:
        score += 15

    m6 = avg_ratio is not None and avg_ratio < 1.05
    milestones["M6_perf_good"] = m6
    if m6:
        score += 10

    return {"score": score, "max": 100, "milestones": milestones}
