import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "tools" / "check_counter_lifetimes.py"


def _run_checker_json(*args: str):
    result = subprocess.run(
        [sys.executable, str(CHECKER), *args, "--json"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


GOOD_KERNEL = "kernels/a5/matmul_mknk_2dgrid_splitk_add1.py"


BAD_MIXED_DEPTHS = """
from easyasc.a5 import *

@kernel()
def bad_kernel(x: GMTensor, y: GMTensor, z: GMTensor, M: Var, N: Var, K: Var):
    l1x = DBuff(DT.half, [16, 16], Position.L1)
    l0c = DBuff(DT.float, [16, 16], Position.L0C)
    cnt = Var(0)
    for nt in range(0, N, 16):
        for k0 in range(0, K, 16):
            l1x[cnt] <<= x[0:16, 0:16]
            cnt += 1
        z[0:16, 0:16] <<= l0c[cnt]
        cnt += 1
    return z
"""


BAD_DELAYED_STAGE = """
from easyasc.a5 import *

@kernel()
def bad_delayed(x: GMTensor, y: GMTensor, z: GMTensor, S: Var):
    l1k = DBuff(DT.half, [16, 16], Position.L1)
    l1p = DBuff(DT.half, [16, 16], Position.L1)
    ub = DBuff(DT.float, [8, 16], Position.UB)
    stage_cnt = Var(0)
    for s in range(0, S + 16, 16):
        if s < S:
            l1k[stage_cnt] <<= x[0:16, 0:16]
        if s > 0:
            ub[stage_cnt] <<= l1p[stage_cnt]
            stage_cnt += 1
    return z
"""


GOOD_NESTED_CONDITIONAL_STAGE = """
from easyasc.a5 import *

@kernel()
def good_nested(x: GMTensor, y: GMTensor, z: GMTensor, S: Var):
    l1k = DBuff(DT.half, [16, 16], Position.L1)
    l0c = DBuff(DT.float, [16, 16], Position.L0C)
    ub = DBuff(DT.float, [8, 16], Position.UB)
    stage1_cnt = Var(0)
    for s in range(0, S + 16, 16):
        if s < S:
            l1k[stage1_cnt] <<= x[0:16, 0:16]
            if GetSubBlockIdx() == 0:
                ub[stage1_cnt] <<= l0c[stage1_cnt]
            stage1_cnt += 1
    return z
"""


def test_checker_accepts_known_good_splitk_add1_kernel() -> None:
    payload = _run_checker_json(GOOD_KERNEL)
    assert payload["warning_count"] == 0
    assert payload["results"][0]["warning_count"] == 0



def test_checker_flags_mixed_depth_counter_reuse(tmp_path: Path) -> None:
    sample = tmp_path / "bad_mixed_depths.py"
    sample.write_text(BAD_MIXED_DEPTHS, encoding="utf-8")
    payload = _run_checker_json(str(sample))
    warning_codes = {item["code"] for item in payload["results"][0]["warnings"]}
    assert "generic-counter-name" in warning_codes
    assert "multiple-increment-sites" in warning_codes
    assert "multiple-loop-owned-increments" in warning_codes
    assert payload["warning_count"] >= 3



def test_checker_flags_conditional_stage_sharing(tmp_path: Path) -> None:
    sample = tmp_path / "bad_delayed.py"
    sample.write_text(BAD_DELAYED_STAGE, encoding="utf-8")
    payload = _run_checker_json(str(sample))
    warning_codes = {item["code"] for item in payload["results"][0]["warnings"]}
    assert "conditional-stage-sharing" in warning_codes



def test_checker_does_not_flag_nested_same_branch_stage_usage(tmp_path: Path) -> None:
    sample = tmp_path / "good_nested.py"
    sample.write_text(GOOD_NESTED_CONDITIONAL_STAGE, encoding="utf-8")
    payload = _run_checker_json(str(sample))
    warning_codes = {item["code"] for item in payload["results"][0]["warnings"]}
    assert "conditional-stage-sharing" not in warning_codes
