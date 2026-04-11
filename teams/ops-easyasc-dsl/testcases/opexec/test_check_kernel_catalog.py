import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "check_kernel_catalog.py"
BUILD_SCRIPT = ROOT / "tools" / "build_agent_index.py"


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_repo(tmp_path: Path, catalog_text: str, kernel_files=None, index_entries=None):
    kernel_files = kernel_files or []
    (tmp_path / "agent" / "references" / "examples").mkdir(parents=True, exist_ok=True)
    (tmp_path / "agent" / "index").mkdir(parents=True, exist_ok=True)
    (tmp_path / "kernels").mkdir(parents=True, exist_ok=True)
    (tmp_path / "agent" / "references" / "examples" / "kernel-catalog.md").write_text(catalog_text, encoding="utf-8")
    for rel_path in kernel_files:
        target = tmp_path / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# test kernel\n", encoding="utf-8")
    if index_entries is not None:
        payload = {
            "schema_version": 1,
            "generated_by": "tools/build_agent_index.py",
            "source": "agent/references/examples/kernel-catalog.md",
            "entry_count": len(index_entries),
            "entries": index_entries,
        }
        (tmp_path / "agent" / "index" / "kernels.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


GOOD_CATALOG = """# Kernel Catalog

## Baselines

### `kernels/a.py`
- formula: `z = x @ y.t()`
- topology: `cube-only`
- study_for:
  - baseline
- do_not_copy_when:
  - mixed pipeline

### `kernels/b.py`
- formula: `z = abs(x @ y.t()) + 1`
- topology: `cube->vec`
- study_for:
  - mixed baseline
- do_not_copy_when:
  - pure cube
"""


BAD_CATALOG = """# Kernel Catalog

## Baselines

### `kernels/a.py`
- formula: `z = x @ y.t()`
- topology: `cube-only`
- study_for:
  - baseline

### `kernels/missing.py`
- formula: `z = x @ y.t()`
- topology: `cube-only`
- study_for:
  - missing file example
- do_not_copy_when:
  - none
"""


def test_checker_accepts_consistent_catalog_repo(tmp_path: Path) -> None:
    build_mod = _load_module(BUILD_SCRIPT, "build_index_mod")
    checker_mod = _load_module(SCRIPT, "check_kernel_catalog_mod")
    _write_repo(tmp_path, GOOD_CATALOG, kernel_files=["kernels/a.py", "kernels/b.py"])
    payload = build_mod.parse_catalog(
        tmp_path / "agent" / "references" / "examples" / "kernel-catalog.md",
        kind="kernel",
        root=tmp_path,
    )
    (tmp_path / "agent" / "index" / "kernels.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    result = checker_mod.analyze_repo(
        root=tmp_path,
        catalog_path=tmp_path / "agent" / "references" / "examples" / "kernel-catalog.md",
        index_path=tmp_path / "agent" / "index" / "kernels.json",
        kernel_dir=tmp_path / "kernels",
    )
    assert result["warning_count"] == 0


def test_checker_flags_missing_field_missing_file_and_uncataloged_kernel(
    tmp_path: Path,
) -> None:
    checker_mod = _load_module(SCRIPT, "check_kernel_catalog_mod_bad")
    _write_repo(tmp_path, BAD_CATALOG, kernel_files=["kernels/a.py", "kernels/extra.py"])

    result = checker_mod.analyze_repo(
        root=tmp_path,
        catalog_path=tmp_path / "agent" / "references" / "examples" / "kernel-catalog.md",
        index_path=tmp_path / "agent" / "index" / "kernels.json",
        kernel_dir=tmp_path / "kernels",
    )
    warning_codes = {item["code"] for item in result["warnings"]}
    assert "missing-field" in warning_codes
    assert "missing-file" in warning_codes
    assert "uncataloged-kernel" in warning_codes
    assert "missing-index" in warning_codes


def test_checker_flags_stale_index(tmp_path: Path) -> None:
    checker_mod = _load_module(SCRIPT, "check_kernel_catalog_mod_stale")
    _write_repo(
        tmp_path,
        GOOD_CATALOG,
        kernel_files=["kernels/a.py", "kernels/b.py"],
        index_entries=[
            {
                "kind": "kernel",
                "path": "kernels/a.py",
                "category": "Baselines",
                "formula": "z = x @ y.t()",
                "topology": "cube-only",
                "study_for": ["baseline"],
                "do_not_copy_when": ["mixed pipeline"],
                "name": "a.py",
                "order": 0,
            }
        ],
    )

    result = checker_mod.analyze_repo(
        root=tmp_path,
        catalog_path=tmp_path / "agent" / "references" / "examples" / "kernel-catalog.md",
        index_path=tmp_path / "agent" / "index" / "kernels.json",
        kernel_dir=tmp_path / "kernels",
    )
    warning_codes = {item["code"] for item in result["warnings"]}
    assert "stale-index" in warning_codes
