"""Milestone-based scoring system (inspired by CUDA Agent paper)."""


def compute_score(op_result: dict) -> dict:
    """Compute milestone score for a single operator evaluation result.

    Args:
        op_result: dict with keys:
            gates: dict mapping gate_name -> {"passed": bool}
            precision: {"worst_cos_sim": float} or None
            performance: {"avg_ratio": float} or None

    Returns:
        {"score": int, "max": 100, "milestones": {name: bool}}
    """
    score = 0
    milestones = {}

    gates = op_result.get("gates", {})

    # M0: spec (5 pts)
    m0 = gates.get("post_spec", {}).get("passed", False)
    milestones["M0_spec"] = m0
    if m0:
        score += 5

    # M1: design (5 pts)
    m1 = gates.get("post_design", {}).get("passed", False)
    milestones["M1_design"] = m1
    if m1:
        score += 5

    # M2: code structure (10 pts)
    m2 = gates.get("post_implement", {}).get("passed", False)
    milestones["M2_code"] = m2
    if m2:
        score += 10

    # M3: compile (20 pts)
    m3 = gates.get("post_compile", {}).get("passed", False)
    milestones["M3_compile"] = m3
    if m3:
        score += 20

    # M4: precision (35 pts) — requires M3
    prec = op_result.get("precision")
    worst_cos = prec.get("worst_cos_sim") if prec else None
    m4 = worst_cos is not None and worst_cos >= 0.999
    milestones["M4_precision"] = m4
    if m4:
        score += 35

    # M5: perf ok (15 pts) — requires M3
    perf = op_result.get("performance")
    avg_ratio = perf.get("avg_ratio") if perf else None
    m5 = avg_ratio is not None and avg_ratio < 1.50
    milestones["M5_perf_ok"] = m5
    if m5:
        score += 15

    # M6: perf good (10 pts) — requires M5
    m6 = avg_ratio is not None and avg_ratio < 1.05
    milestones["M6_perf_good"] = m6
    if m6:
        score += 10

    return {"score": score, "max": 100, "milestones": milestones}
