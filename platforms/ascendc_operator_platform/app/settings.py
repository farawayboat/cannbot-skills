from pathlib import Path

from pydantic import BaseModel, ConfigDict


class AppSettings(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    workspace_root: Path = Path("output/ascendc_operator_platform/workspaces")
    metadata_root: Path = Path("output/ascendc_operator_platform/metadata")
    artifact_root: Path = Path("output/ascendc_operator_platform/artifacts")
    checkpoint_root: Path = Path("output/ascendc_operator_platform/checkpoints")
    checkpoint_backend: str = "sqlite"
    checkpoint_db_path: Path = Path(
        "output/ascendc_operator_platform/checkpoints/langgraph.sqlite"
    )
    postgres_checkpoint_dsn: str | None = None
    tuning_checkpoint_backend: str | None = None
    tuning_checkpoint_db_path: Path = Path(
        "output/ascendc_operator_platform/checkpoints/tuning-langgraph.sqlite"
    )
    tuning_postgres_checkpoint_dsn: str | None = None
    default_runtime_provider: str = "codex"
