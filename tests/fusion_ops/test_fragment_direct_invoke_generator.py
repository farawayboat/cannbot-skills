from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
import json
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
GENERATOR = REPO_ROOT / "skills/ascendc-fragment-direct-invoke/scripts/generate_fragment_scaffold.py"
REMOTE_PROFILE = REPO_ROOT / "skills/ascendc-remote-exec/scripts/profiles/fragment_direct_invoke.py"
PROFILES_INIT = REPO_ROOT / "skills/ascendc-remote-exec/scripts/profiles/__init__.py"


def run_ok(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [*args],
        cwd=str(cwd or REPO_ROOT),
        text=True,
        capture_output=True,
        check=True,
    )


def test_generator_emits_split_kernel_scaffold(tmp_path: Path) -> None:
    out_dir = tmp_path / "generated"
    result = run_ok(
        sys.executable,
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
        "--inputs",
        "w:float32:ND",
        "--outputs",
        "y:float32:ND",
        "--outputs",
        "z:float32:ND",
        "--smoke-case",
        json.dumps(
            {
                "case_id": "smoke",
                "shape": {"bs": 8, "d": 128},
                "seed": 13,
                "dtype": "float32",
                "layout": "ND",
                "tolerances": {"rtol": 1e-5, "atol": 1e-6},
            }
        ),
        "--target-case",
        json.dumps(
            {
                "case_id": "target",
                "shape": {"bs": 3079, "d": 4096},
                "seed": 43,
                "dtype": "float32",
                "layout": "ND",
                "tolerances": {"rtol": 5e-3, "atol": 5e-4},
            }
        ),
    )

    fragment_root = out_dir / "compute_demo"
    assert Path(result.stdout.strip().splitlines()[-1]) == fragment_root
    assert fragment_root.exists()
    assert (fragment_root / "CMakeLists.txt").exists()
    assert (fragment_root / "build.sh").exists()
    assert (fragment_root / "data_utils.h").exists()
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
    assert [tensor["name"] for tensor in manifest["inputs"]] == ["x", "w"]
    assert [tensor["name"] for tensor in manifest["outputs"]] == ["y", "z"]

    run_ok(str(fragment_root / "build.sh"), cwd=fragment_root)
    run_ok(str(fragment_root / "scripts" / "gen_data.py"), "--case", "target", cwd=fragment_root)
    run_ok(str(fragment_root / "build" / "compute_demo"), cwd=fragment_root)
    verify = run_ok(str(fragment_root / "scripts" / "verify_result.py"), cwd=fragment_root)
    assert (fragment_root / "input" / "x.txt").exists()
    assert (fragment_root / "input" / "w.txt").exists()
    assert (fragment_root / "input" / "golden_y.txt").exists()
    assert (fragment_root / "input" / "golden_z.txt").exists()
    assert (fragment_root / "output" / "y.txt").exists()
    assert (fragment_root / "output" / "z.txt").exists()
    assert "verify scaffold contract passed" in verify.stdout


def test_generator_emits_asc_scaffold(tmp_path: Path) -> None:
    out_dir = tmp_path / "generated"
    result = run_ok(
        sys.executable,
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
        json.dumps(
            {
                "case_id": "smoke",
                "shape": {"n": 16},
                "seed": 7,
                "dtype": "float16",
                "layout": "ND",
                "tolerances": {"rtol": 1e-3, "atol": 1e-4},
            }
        ),
        "--target-case",
        json.dumps(
            {
                "case_id": "target",
                "shape": {"n": 3079},
                "seed": 11,
                "dtype": "float16",
                "layout": "ND",
                "tolerances": {"rtol": 5e-3, "atol": 5e-4},
            }
        ),
    )

    fragment_root = out_dir / "copy_demo"
    assert Path(result.stdout.strip().splitlines()[-1]) == fragment_root
    assert (fragment_root / "CMakeLists.txt").exists()
    assert (fragment_root / "build.sh").exists()
    assert (fragment_root / "data_utils.h").exists()
    assert (fragment_root / "main.cpp").exists()
    assert (fragment_root / "copy_demo.asc").exists()
    assert not (fragment_root / "copy_demo_kernel.cpp").exists()
    assert (fragment_root / "scripts" / "gen_data.py").exists()
    assert (fragment_root / "scripts" / "verify_result.py").exists()
    assert (fragment_root / "unit_manifest.json").exists()
    assert (fragment_root / "case_registry.json").exists()
    assert (fragment_root / "validation_report.md").exists()
    assert (fragment_root / "cases" / "smoke.json").exists()
    assert (fragment_root / "cases" / "target.json").exists()
    assert (fragment_root / "input").is_dir()
    assert (fragment_root / "output").is_dir()
    manifest = json.loads((fragment_root / "unit_manifest.json").read_text(encoding="utf-8"))
    assert manifest["op_name"] == "demo_op"
    assert manifest["fragment_name"] == "copy_demo"
    assert manifest["kernel_style"] == "asc-single-file"

    run_ok(str(fragment_root / "build.sh"), cwd=fragment_root)
    run_ok(str(fragment_root / "scripts" / "gen_data.py"), "--case", "smoke", cwd=fragment_root)
    run_ok(str(fragment_root / "build" / "copy_demo"), cwd=fragment_root)
    verify = run_ok(str(fragment_root / "scripts" / "verify_result.py"), cwd=fragment_root)
    assert (fragment_root / "input" / "x.txt").exists()
    assert (fragment_root / "input" / "golden_y.txt").exists()
    assert (fragment_root / "output" / "y.txt").exists()
    assert "verify scaffold contract passed" in verify.stdout


def _load_fragment_direct_invoke_profile():
    spec = spec_from_file_location("remote_profiles.fragment_direct_invoke", REMOTE_PROFILE)
    module = module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_profiles_package():
    spec = spec_from_file_location(
        "remote_profiles",
        PROFILES_INIT,
        submodule_search_locations=[str(PROFILES_INIT.parent)],
    )
    module = module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_remote_profile_builds_target_from_generated_scaffold(tmp_path: Path) -> None:
    assert PROFILES_INIT.exists()
    profiles_text = PROFILES_INIT.read_text(encoding="utf-8")
    assert "fragment_direct_invoke" in profiles_text
    assert REMOTE_PROFILE.exists()
    run_ok(
        sys.executable,
        str(GENERATOR),
        "--output-root",
        str(tmp_path),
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
        json.dumps(
            {
                "case_id": "smoke",
                "shape": {"bs": 8},
                "seed": 13,
                "dtype": "float32",
                "layout": "ND",
                "tolerances": {"rtol": 1e-5, "atol": 1e-6},
            }
        ),
        "--target-case",
        json.dumps(
            {
                "case_id": "target",
                "shape": {"bs": 3079},
                "seed": 43,
                "dtype": "float32",
                "layout": "ND",
                "tolerances": {"rtol": 5e-3, "atol": 5e-4},
            }
        ),
    )

    profiles = _load_profiles_package()
    profile_module = _load_fragment_direct_invoke_profile()
    assert hasattr(profile_module, "build_profile")
    assert profiles.get_profile_builder("fragment_direct_invoke") is profile_module.build_profile
    profile = profile_module.build_profile(
        tmp_path,
        kind="fragment",
        name="compute_demo",
        remote_base="/remote/base",
    )

    assert profile.profile == "fragment_direct_invoke"
    assert profile.kind == "fragment"
    assert profile.name == "compute_demo"
    assert profile.local_root == tmp_path / "compute_demo"
    assert profile.remote_root == "/remote/base/fragment-direct-invoke/compute_demo"
    assert profile.binary_name == "compute_demo"
    assert profile.gen_stage is not None
    assert profile.gen_stage.command == "python3 scripts/gen_data.py --case {case}"
    assert profile.build_clean_stage.command == "bash build.sh"
    assert profile.build_stage.command == "bash build.sh"
    assert profile.run_stage.command == "./build/compute_demo"
    assert profile.verify_stage is not None
    assert profile.verify_stage.command == "python3 scripts/verify_result.py"
    assert profile.output_dir == "output"
    assert profile.report_name == "remote_run_report.json"

    direct_profile = profile_module.build_profile(
        tmp_path / "compute_demo",
        kind="fragment",
        name="compute_demo",
        remote_base="/remote/base",
    )
    assert direct_profile.local_root == tmp_path / "compute_demo"
    assert direct_profile.remote_root == "/remote/base/fragment-direct-invoke/compute_demo"


def test_generator_rejects_cases_missing_required_fields(tmp_path: Path) -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(GENERATOR),
            "--output-root",
            str(tmp_path),
            "--op-name",
            "demo_op",
            "--fragment-name",
            "broken_demo",
            "--fragment-kind",
            "existing-fragment",
            "--kernel-style",
            "split-main-kernel",
            "--inputs",
            "x:float32:ND",
            "--outputs",
            "y:float32:ND",
            "--smoke-case",
            json.dumps({"case_id": "smoke", "shape": {"bs": 8}, "seed": 13}),
            "--target-case",
            json.dumps(
                {
                    "case_id": "target",
                    "shape": {"bs": 3079},
                    "seed": 43,
                    "dtype": "float32",
                    "layout": "ND",
                    "tolerances": {"rtol": 5e-3, "atol": 5e-4},
                }
            ),
        ],
        cwd=str(REPO_ROOT),
        text=True,
        capture_output=True,
    )
    assert result.returncode != 0
    assert "missing required case fields" in result.stderr
