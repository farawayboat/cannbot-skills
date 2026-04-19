import json
from threading import Lock
from pathlib import Path
import shutil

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
        if workspace_dir.exists():
            shutil.rmtree(workspace_dir)
        workspace_dir.mkdir(parents=True, exist_ok=True)
        self.artifact_store.clear_job(state.job_id)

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

        spec_path = workspace_dir / "spec.json"
        spec_path.write_text(json.dumps(spec_payload, indent=2), encoding="utf-8")
        (workspace_dir / "design_ir.json").write_text(
            state.design_ir.model_dump_json(indent=2),
            encoding="utf-8",
        )
        (workspace_dir / "codegen_plan.json").write_text(
            state.codegen_plan.model_dump_json(indent=2),
            encoding="utf-8",
        )

        with _REGISTER_CI_YAML_LOCK:
            original_register = skeleton_module.register_ci_yaml
            try:
                skeleton_module.register_ci_yaml = lambda spec, dry_run=False: []
                skeleton_module.generate_skeleton(
                    str(spec_path),
                    output_dir=str(workspace_dir),
                    dry_run=False,
                )
            finally:
                skeleton_module.register_ci_yaml = original_register

        rendered_files = sorted(
            str(path.relative_to(workspace_dir))
            for path in workspace_dir.rglob("*")
            if path.is_file()
        )

        for relative_path in rendered_files:
            content = (workspace_dir / relative_path).read_text(encoding="utf-8")
            self.artifact_store.write_text(state.job_id, f"project/{relative_path}", content)

        self.artifact_store.write_json(state.job_id, "spec.json", spec_payload)
        self.artifact_store.write_json(
            state.job_id,
            "design_ir.json",
            state.design_ir.model_dump(mode="json"),
        )
        self.artifact_store.write_json(
            state.job_id,
            "codegen_plan.json",
            state.codegen_plan.model_dump(mode="json"),
        )

        return state.model_copy(
            update={
                "workspace_dir": str(workspace_dir),
                "rendered_files": self.artifact_store.list_files(state.job_id),
            }
        )
