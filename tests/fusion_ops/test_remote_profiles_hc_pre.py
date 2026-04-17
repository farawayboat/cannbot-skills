"""Tests for the shared hc_pre remote profile adapter."""

from importlib.util import module_from_spec, spec_from_file_location
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))

PROFILES_DIR = REPO_ROOT / "skills" / "ascendc-remote-exec" / "scripts" / "profiles"


def _load_profiles_package():
    spec = spec_from_file_location(
        "remote_profiles",
        PROFILES_DIR / "__init__.py",
        submodule_search_locations=[str(PROFILES_DIR)],
    )
    module = module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_profiles_package_registers_hc_pre_builder_on_import():
    profiles = _load_profiles_package()

    builder = profiles.get_profile_builder("hc_pre")

    assert builder.__name__ == "build_hc_pre_target"


def _load_hc_pre_module():
    profiles = _load_profiles_package()
    spec = spec_from_file_location("remote_profiles.hc_pre", PROFILES_DIR / "hc_pre.py")
    module = module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return profiles, module


def _make_hc_pre_tree(tmp_path: Path) -> Path:
    project_root = tmp_path / "hc_pre"
    (project_root / "scripts").mkdir(parents=True)
    (project_root / "scripts" / "gen_data.py").write_text("print('gen')\n", encoding="utf-8")
    (project_root / "scripts" / "verify_result.py").write_text("print('verify')\n", encoding="utf-8")
    (project_root / "build.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    for fragment in ("compute_cube_mm_rms", "compute_mix_pre_post"):
        root = project_root / "fragments" / fragment
        (root / "scripts").mkdir(parents=True)
        (root / "scripts" / "gen_data.py").write_text("print('gen')\n", encoding="utf-8")
        (root / "scripts" / "verify_result.py").write_text("print('verify')\n", encoding="utf-8")
        (root / "build.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    return project_root


def test_hc_pre_main_target_resolves_roots_and_stages(tmp_path):
    profiles, hc_pre = _load_hc_pre_module()
    project_root = _make_hc_pre_tree(tmp_path)

    target = hc_pre.build_hc_pre_target(
        project_root,
        kind="main",
        name="ignored",
        remote_base="/home/chendunyang/remote_ops",
    )

    assert target.profile == "hc_pre"
    assert target.kind == "main"
    assert target.name == "hc_pre"
    assert target.local_root == project_root
    assert target.remote_root == "/home/chendunyang/remote_ops/hc_pre/main"
    assert target.binary_name == "hc_pre"
    assert target.local_output_root == project_root / "output"
    assert target.local_report_path == project_root / "output" / "remote_run_report.json"
    assert target.remote_output_root == "/home/chendunyang/remote_ops/hc_pre/main/output"
    assert target.remote_report_path == "/home/chendunyang/remote_ops/hc_pre/main/output/remote_run_report.json"
    assert target.gen_stage is not None
    assert target.gen_stage.executor == "host"
    assert target.build_clean_stage.executor == "host"
    assert target.build_stage.executor == "host"
    assert target.run_stage.executor == "docker"
    assert target.verify_stage is not None
    assert target.verify_stage.executor == "docker"
    assert target.gen_stage.command == "python3 scripts/gen_data.py --case {case}"
    assert target.run_stage.command == "./build/hc_pre"
    assert target.verify_stage.command == "python3 scripts/verify_result.py"
    assert profiles.get_profile_builder("hc_pre") is hc_pre.build_hc_pre_target


def test_hc_pre_fragment_target_resolves_roots_and_binary(tmp_path):
    _, hc_pre = _load_hc_pre_module()
    project_root = _make_hc_pre_tree(tmp_path)

    target = hc_pre.build_hc_pre_target(
        project_root,
        kind="fragment",
        name="compute_cube_mm_rms",
        remote_base="/home/chendunyang/remote_ops",
    )

    assert target.kind == "fragment"
    assert target.name == "compute_cube_mm_rms"
    assert target.local_root == project_root / "fragments" / "compute_cube_mm_rms"
    assert target.remote_root == "/home/chendunyang/remote_ops/hc_pre/fragment-compute_cube_mm_rms"
    assert target.binary_name == "compute_cube_mm_rms"
    assert target.run_stage.command == "./build/compute_cube_mm_rms"
    assert target.gen_stage is not None
    assert target.verify_stage is not None
    assert target.verify_stage.executor == "docker"


def test_hc_pre_sync_excludes_match_current_workflow(tmp_path):
    _, hc_pre = _load_hc_pre_module()
    project_root = _make_hc_pre_tree(tmp_path)

    target = hc_pre.build_hc_pre_target(
        project_root,
        kind="fragment",
        name="compute_mix_pre_post",
        remote_base="/home/chendunyang/remote_ops",
    )

    assert target.sync_excludes == frozenset({"build", "input", "output", "__pycache__", ".git"})


def test_hc_pre_gen_stage_is_optional_when_missing(tmp_path):
    _, hc_pre = _load_hc_pre_module()
    project_root = tmp_path / "project"
    fragment_root = project_root / "fragments" / "frag_only"
    fragment_root.mkdir(parents=True)
    (fragment_root / "build.sh").write_text("#!/bin/sh\n", encoding="utf-8")

    target = hc_pre.build_hc_pre_target(
        project_root,
        kind="fragment",
        name="frag_only",
        remote_base="/home/chendunyang/remote_ops",
    )

    assert target.gen_stage is None
    assert target.verify_stage is None
