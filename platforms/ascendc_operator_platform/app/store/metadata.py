import json
from pathlib import Path

from platforms.ascendc_operator_platform.app.models.job_runtime import (
    JobRuntimeRecord,
)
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

    def save_runtime_record(self, record: JobRuntimeRecord) -> Path:
        target = self.root / "runtime" / f"{record.job_id}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(record.model_dump_json(indent=2), encoding="utf-8")
        return target

    def load_runtime_record(self, job_id: str) -> JobRuntimeRecord:
        target = self.root / "runtime" / f"{job_id}.json"
        payload = json.loads(target.read_text(encoding="utf-8"))
        return JobRuntimeRecord.model_validate(payload)

    def append_history(
        self, job_id: str, payload: dict[str, object]
    ) -> Path:
        target = self.root / "history" / f"{job_id}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        history = []
        if target.exists():
            history = json.loads(target.read_text(encoding="utf-8"))
        history.append(payload)
        target.write_text(json.dumps(history, indent=2), encoding="utf-8")
        return target

    def load_history(self, job_id: str) -> list[dict[str, object]]:
        target = self.root / "history" / f"{job_id}.json"
        if not target.exists():
            return []
        return json.loads(target.read_text(encoding="utf-8"))
