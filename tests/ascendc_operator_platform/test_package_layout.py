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


def test_package_exposes_phase3_checkpoint_settings(tmp_path: Path):
    settings = AppSettings(
        metadata_root=tmp_path / "meta",
        artifact_root=tmp_path / "artifacts",
        workspace_root=tmp_path / "workspaces",
        checkpoint_root=tmp_path / "checkpoints",
        checkpoint_backend="sqlite",
        checkpoint_db_path=tmp_path / "checkpoints" / "langgraph.sqlite",
        postgres_checkpoint_dsn="postgresql://user:pass@localhost/db",
    )

    assert settings.checkpoint_root == tmp_path / "checkpoints"
    assert settings.checkpoint_backend == "sqlite"
    assert settings.checkpoint_db_path == tmp_path / "checkpoints" / "langgraph.sqlite"
    assert settings.postgres_checkpoint_dsn == "postgresql://user:pass@localhost/db"


def test_readme_mentions_uvicorn_and_pytest():
    readme = (PROJECT_ROOT / "platforms" / "ascendc_operator_platform" / "README.md").read_text(
        encoding="utf-8"
    )

    assert "uvicorn platforms.ascendc_operator_platform.app.main:app" in readme
    assert "pytest tests/ascendc_operator_platform -v" in readme


def test_readme_mentions_tuning_endpoint_and_latency_ranking():
    readme = (PROJECT_ROOT / "platforms" / "ascendc_operator_platform" / "README.md").read_text(
        encoding="utf-8"
    )

    assert "POST /jobs/{job_id}/tune" in readme
    assert "`SUCCEEDED`, renderable baseline job" in readme
    assert "workspace/artifacts" in readme
    assert "spec/design/codegen state" in readme
    assert "compile/precision reports" in readme
    assert "median latency" in readme
    assert "`best_candidate_id`, `selected_candidate_id`, and `tuning_status`" in readme
    assert "when at least one candidate survives ranking" in readme
    assert "`performance_candidate_review`" in readme
    assert "confirm or override the default best candidate" in readme
