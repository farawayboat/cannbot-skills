from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
GENERATOR = REPO_ROOT / "skills/ascendc-fragment-direct-invoke/scripts/generate_fragment_scaffold.py"
REMOTE_PROFILE = REPO_ROOT / "skills/ascendc-remote-exec/scripts/profiles/fragment_direct_invoke.py"


def run_ok(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        cwd=str(REPO_ROOT),
        text=True,
        capture_output=True,
        check=True,
    )


def test_generator_emits_split_kernel_scaffold(tmp_path: Path) -> None:
    out_dir = tmp_path / "generated"
    run_ok(
        str(GENERATOR),
        "--output-root",
        str(out_dir),
        "--op-name",
        "demo_op",
        "--fragment-name",
        "compute_demo",
        "--fragment-kind",
        "existing-fragment",
        "--kernel-style",
        "split-main-kernel",
        "--inputs",
        "x:float32:ND",
        "--outputs",
        "y:float32:ND",
        "--smoke-case",
        json.dumps({"case_id": "smoke", "shape": {"bs": 8, "d": 128}, "seed": 13}),
        "--target-case",
        json.dumps({"case_id": "target", "shape": {"bs": 3079, "d": 4096}, "seed": 43}),
    )

    fragment_root = out_dir / "compute_demo"
    assert fragment_root.exists()
    assert (fragment_root / "CMakeLists.txt").exists()
    assert (fragment_root / "build.sh").exists()
    assert (fragment_root / "main.cpp").exists()
    assert (fragment_root / "compute_demo_kernel.cpp").exists()
    assert (fragment_root / "scripts" / "gen_data.py").exists()
    assert (fragment_root / "scripts" / "verify_result.py").exists()
    assert (fragment_root / "validation_report.md").exists()
    assert (fragment_root / "case_registry.json").exists()
    assert (fragment_root / "cases" / "smoke.json").exists()
    assert (fragment_root / "cases" / "target.json").exists()
    assert (fragment_root / "input").is_dir()
    assert (fragment_root / "output").is_dir()
    manifest = json.loads((fragment_root / "unit_manifest.json").read_text(encoding="utf-8"))
    assert manifest["op_name"] == "demo_op"
    assert manifest["fragment_name"] == "compute_demo"
    assert manifest["kernel_style"] == "split-main-kernel"


def test_generator_emits_asc_scaffold(tmp_path: Path) -> None:
    out_dir = tmp_path / "generated"
    run_ok(
        str(GENERATOR),
        "--output-root",
        str(out_dir),
        "--op-name",
        "demo_op",
        "--fragment-name",
        "copy_demo",
        "--fragment-kind",
        "synthetic-fragment",
        "--kernel-style",
        "asc-single-file",
        "--inputs",
        "x:float16:ND",
        "--outputs",
        "y:float16:ND",
        "--smoke-case",
        json.dumps({"case_id": "smoke", "shape": {"n": 16}, "seed": 7}),
        "--target-case",
        json.dumps({"case_id": "target", "shape": {"n": 3079}, "seed": 11}),
    )

    fragment_root = out_dir / "copy_demo"
    assert (fragment_root / "copy_demo.asc").exists()
    assert not (fragment_root / "copy_demo_kernel.cpp").exists()
    assert (fragment_root / "case_registry.json").exists()
    assert (fragment_root / "validation_report.md").exists()
    assert (fragment_root / "input").is_dir()
    assert (fragment_root / "output").is_dir()


def test_remote_profile_source_declares_fragment_profile_contract() -> None:
    assert REMOTE_PROFILE.exists()
    text = REMOTE_PROFILE.read_text(encoding="utf-8")
    assert "def build_fragment_direct_invoke_target" in text
    assert 'register_profile_builder("fragment_direct_invoke"' in text
    assert "case_registry.json" in text
    assert "remote_run_report.json" in text
    assert '"fragment"' in text or "'fragment'" in text
