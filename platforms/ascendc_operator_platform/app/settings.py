from pathlib import Path

from pydantic import BaseModel, ConfigDict


class AppSettings(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    workspace_root: Path = Path("output/ascendc_operator_platform/workspaces")
    metadata_root: Path = Path("output/ascendc_operator_platform/metadata")
    artifact_root: Path = Path("output/ascendc_operator_platform/artifacts")
    default_runtime_provider: str = "codex"
