import json
from pathlib import Path

from platforms.ascendc_operator_platform.app.models.job_state import OperatorJobState


class MetadataStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def save_state(self, state: OperatorJobState) -> Path:
        target = self.root / f"{state.job_id}.json"
        target.write_text(state.model_dump_json(indent=2), encoding="utf-8")
        return target

    def load_state(self, job_id: str) -> OperatorJobState:
        target = self.root / f"{job_id}.json"
        payload = json.loads(target.read_text(encoding="utf-8"))
        return OperatorJobState.model_validate(payload)
