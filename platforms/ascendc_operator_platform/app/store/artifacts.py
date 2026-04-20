import json
from pathlib import Path
import shutil


class ArtifactStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def candidate_path(self, candidate_id: str, relative_path: str) -> str:
        return str(Path("candidates") / candidate_id / relative_path)

    def write_text(self, job_id: str, relative_path: str, content: str) -> Path:
        target = self.root / job_id / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def write_json(self, job_id: str, relative_path: str, payload: dict[str, object]) -> Path:
        return self.write_text(
            job_id,
            relative_path,
            json.dumps(payload, indent=2, ensure_ascii=False),
        )

    def write_candidate_json(
        self,
        job_id: str,
        candidate_id: str,
        relative_path: str,
        payload: dict[str, object],
    ) -> Path:
        return self.write_json(
            job_id,
            self.candidate_path(candidate_id, relative_path),
            payload,
        )

    def clear_job(self, job_id: str) -> None:
        base = self.root / job_id
        if base.exists():
            shutil.rmtree(base)

    def list_files(self, job_id: str) -> list[str]:
        base = self.root / job_id
        if not base.exists():
            return []
        return sorted(
            str(path.relative_to(base))
            for path in base.rglob("*")
            if path.is_file()
        )
