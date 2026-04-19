from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.models.codegen_plan import CodegenPlan
from platforms.ascendc_operator_platform.app.models.design_ir import DesignIR
from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.operator_spec import OperatorSpec
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.renderer.project_renderer import ProjectRenderer
from platforms.ascendc_operator_platform.app.store.artifacts import ArtifactStore


def test_project_renderer_writes_spec_design_and_skeleton(tmp_path: Path):
    artifact_store = ArtifactStore(tmp_path / "artifacts")
    renderer = ProjectRenderer(tmp_path / "workspaces", artifact_store)
    state = OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.READY_FOR_IMPLEMENT,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        operator_spec=OperatorSpec(
            op_name="demo",
            op_family="elementwise",
            dtype_matrix={"inputs": ["fp16"], "outputs": ["fp16"], "accum": "fp32"},
            platform_constraints={"target_soc": "ascend950", "kernel_mode": "regbase"},
        ),
        design_ir=DesignIR(compute_pattern="elementwise"),
        codegen_plan=CodegenPlan(file_plan=["demo_apt.cpp"]),
    )

    rendered = renderer.render(state)

    assert Path(rendered.workspace_dir).exists()
    assert "spec.json" in rendered.rendered_files
    assert any(path.endswith("op_host/demo_def.cpp") for path in rendered.rendered_files)
    assert artifact_store.list_files("job-001")
