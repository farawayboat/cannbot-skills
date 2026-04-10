import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELECTOR = ROOT / "tools" / "select_kernel_example.py"


def _run_selector_json(*args: str):
    result = subprocess.run(
        [sys.executable, str(SELECTOR), *args, "--json"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def test_selector_prefers_splitk_add1_for_cube_vec_add1_query() -> None:
    payload = _run_selector_json("--query", "matmul add1", "--topology", "cube->vec", "--limit", "3")
    assert payload["result_count"] >= 1
    assert payload["results"][0]["path"] == "kernels/a5/matmul_mknk_2dgrid_splitk_add1.py"



def test_selector_splitk_tag_finds_pure_cube_splitk_reference() -> None:
    payload = _run_selector_json("--topology", "cube-only", "--tag", "splitk", "--limit", "3")
    assert payload["result_count"] >= 1
    assert payload["results"][0]["path"] == "kernels/a5/matmul_mknk_2dgrid_splitk.py"
    assert "splitk" in payload["results"][0]["tags"]



def test_selector_fp8_quant_query_prefers_blockwise_quant_kernel() -> None:
    payload = _run_selector_json("--query", "fp8 quant output", "--limit", "3")
    assert payload["result_count"] >= 1
    assert payload["results"][0]["path"] == "kernels/a5/matmul_kmkn_blockwise_quant128.py"
    assert "quant" in payload["results"][0]["tags"]
    assert "fp8" in payload["results"][0]["tags"]



def test_selector_quant_tag_does_not_match_rowwise_norm_from_negative_guidance() -> None:
    payload = _run_selector_json("--topology", "cube->vec", "--tag", "quant", "--limit", "10")
    returned_paths = {item["path"] for item in payload["results"]}
    assert "kernels/a5/matmul_kmkn_blockwise_quant128.py" in returned_paths
    assert "kernels/a5/matmul_rowwise_norm.py" not in returned_paths
    assert "kernels/a5/matmul_rowwise_norm_large_nk.py" not in returned_paths
