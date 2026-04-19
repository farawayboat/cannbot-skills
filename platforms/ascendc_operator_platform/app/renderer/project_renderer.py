import json
from threading import Lock
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4

from platforms.ascendc_operator_platform.app.models.job_state import OperatorJobState
from platforms.ascendc_operator_platform.app.store.artifacts import ArtifactStore
from scripts.fusion_ops.generate import skeleton as skeleton_module


_REGISTER_CI_YAML_LOCK = Lock()


class ProjectRenderer:
    def __init__(self, workspace_root: Path, artifact_store: ArtifactStore):
        self.workspace_root = Path(workspace_root)
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        self.artifact_store = artifact_store

    def render(self, state: OperatorJobState) -> OperatorJobState:
        workspace_dir = (
            self.workspace_root
            / state.job_id
            / "test-output"
            / "ops-math"
            / "math"
            / state.request.op_name
        )
        staging_root = Path(
            tempfile.mkdtemp(
                prefix=f".render-{state.job_id}-",
                dir=self.workspace_root,
            )
        )
        staged_workspace_dir = (
            staging_root
            / "workspace"
            / "test-output"
            / "ops-math"
            / "math"
            / state.request.op_name
        )
        staged_workspace_dir.mkdir(parents=True, exist_ok=True)
        staged_artifact_store = ArtifactStore(staging_root / "artifacts")

        spec_payload = {
            "op_name": state.request.op_name,
            "repo": "ops-math",
            "category": "math",
            "target_soc": [state.request.target_soc],
            "kernel_mode": state.request.kernel_mode,
            "inputs": [{"name": "x"}],
            "outputs": [{"name": "y"}],
            "dtypes": state.operator_spec.dtype_matrix.get("inputs", ["fp16"]),
            "shape_constraint": "elementwise",
        }

        spec_path = staged_workspace_dir / "spec.json"
        spec_path.write_text(json.dumps(spec_payload, indent=2), encoding="utf-8")
        (staged_workspace_dir / "design_ir.json").write_text(
            state.design_ir.model_dump_json(indent=2),
            encoding="utf-8",
        )
        (staged_workspace_dir / "codegen_plan.json").write_text(
            state.codegen_plan.model_dump_json(indent=2),
            encoding="utf-8",
        )

        try:
            with _REGISTER_CI_YAML_LOCK:
                original_register = skeleton_module.register_ci_yaml
                try:
                    skeleton_module.register_ci_yaml = lambda spec, dry_run=False: []
                    skeleton_module.generate_skeleton(
                        str(spec_path),
                        output_dir=str(staged_workspace_dir),
                        dry_run=False,
                    )
                finally:
                    skeleton_module.register_ci_yaml = original_register

            rendered_files = sorted(
                str(path.relative_to(staged_workspace_dir))
                for path in staged_workspace_dir.rglob("*")
                if path.is_file()
            )

            for relative_path in rendered_files:
                content = (staged_workspace_dir / relative_path).read_text(encoding="utf-8")
                staged_artifact_store.write_text(
                    state.job_id, f"project/{relative_path}", content
                )

            staged_artifact_store.write_json(state.job_id, "spec.json", spec_payload)
            staged_artifact_store.write_json(
                state.job_id,
                "design_ir.json",
                state.design_ir.model_dump(mode="json"),
            )
            staged_artifact_store.write_json(
                state.job_id,
                "codegen_plan.json",
                state.codegen_plan.model_dump(mode="json"),
            )

            self._replace_snapshot(
                destination=workspace_dir,
                staged=staged_workspace_dir,
            )
            self._replace_snapshot(
                destination=self.artifact_store.root / state.job_id,
                staged=staged_artifact_store.root / state.job_id,
            )
        finally:
            shutil.rmtree(staging_root, ignore_errors=True)

        return state.model_copy(
            update={
                "workspace_dir": str(workspace_dir),
                "rendered_files": self.artifact_store.list_files(state.job_id),
            }
        )

    def _replace_snapshot(self, destination: Path, staged: Path) -> None:
        backup = None
        if destination.exists():
            backup = destination.parent / f".{destination.name}.backup-{uuid4().hex}"
            shutil.move(str(destination), str(backup))

        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(staged), str(destination))
        except Exception:
            if destination.exists():
                if destination.is_dir():
                    shutil.rmtree(destination)
                else:
                    destination.unlink()
            if backup is not None and backup.exists():
                shutil.move(str(backup), str(destination))
            raise
        else:
            if backup is not None and backup.exists():
                if backup.is_dir():
                    shutil.rmtree(backup)
                else:
                    backup.unlink()
