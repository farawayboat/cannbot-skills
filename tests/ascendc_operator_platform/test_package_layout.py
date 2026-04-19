from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app import __version__
from platforms.ascendc_operator_platform.app.settings import AppSettings


def test_package_exposes_version_and_default_storage_paths(tmp_path: Path):
    settings = AppSettings(
        workspace_root=tmp_path / "workspaces",
        metadata_root=tmp_path / "meta",
        artifact_root=tmp_path / "artifacts",
    )

    assert __version__ == "0.1.0"
    assert settings.workspace_root == tmp_path / "workspaces"
    assert settings.metadata_root == tmp_path / "meta"
    assert settings.artifact_root == tmp_path / "artifacts"
    assert settings.default_runtime_provider == "codex"


def test_readme_mentions_uvicorn_and_pytest():
    readme = (PROJECT_ROOT / "platforms" / "ascendc_operator_platform" / "README.md").read_text(
        encoding="utf-8"
    )

    assert "uvicorn platforms.ascendc_operator_platform.app.main:app" in readme
    assert "pytest tests/ascendc_operator_platform -v" in readme
