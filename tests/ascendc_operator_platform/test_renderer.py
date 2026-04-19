from pathlib import Path
import threading
import sys
import pytest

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
from scripts.fusion_ops.generate import skeleton as skeleton_module


def make_state(job_id: str = "job-001") -> OperatorJobState:
    return OperatorJobState(
        job_id=job_id,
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


def test_project_renderer_writes_spec_design_and_skeleton(tmp_path: Path):
    artifact_store = ArtifactStore(tmp_path / "artifacts")
    renderer = ProjectRenderer(tmp_path / "workspaces", artifact_store)
    state = make_state()

    rendered = renderer.render(state)

    assert Path(rendered.workspace_dir).exists()
    assert rendered.rendered_files == artifact_store.list_files("job-001")


def test_project_renderer_restores_register_ci_yaml_and_serializes_patch(tmp_path: Path, monkeypatch):
    artifact_store = ArtifactStore(tmp_path / "artifacts")
    renderer = ProjectRenderer(tmp_path / "workspaces", artifact_store)
    first_state = make_state("job-001")
    second_state = make_state("job-002")

    original_register = skeleton_module.register_ci_yaml
    entered = []
    release = threading.Event()

    def fake_generate_skeleton(spec_path: str, output_dir: str = None, dry_run: bool = False):
        entered.append(skeleton_module.register_ci_yaml)
        release.wait(timeout=1)
        return {
            "op_name": "demo",
            "output_dir": output_dir,
            "files_written": [],
            "files_skipped": [],
            "directories_created": [],
            "ci_yaml_actions": [],
            "errors": [],
        }

    monkeypatch.setattr(skeleton_module, "generate_skeleton", fake_generate_skeleton)

    errors: list[BaseException] = []

    def run_render(state: OperatorJobState):
        try:
            renderer.render(state)
        except BaseException as exc:  # pragma: no cover - surfaced through assertions below
            errors.append(exc)

    first_thread = threading.Thread(target=run_render, args=(first_state,))
    second_thread = threading.Thread(target=run_render, args=(second_state,))

    first_thread.start()
    for _ in range(100):
        if entered:
            break
        threading.Event().wait(0.01)
    assert len(entered) == 1

    second_thread.start()
    threading.Event().wait(0.05)
    assert len(entered) == 1

    release.set()
    first_thread.join(timeout=1)
    second_thread.join(timeout=1)

    assert not first_thread.is_alive()
    assert not second_thread.is_alive()
    assert not errors
    assert skeleton_module.register_ci_yaml is original_register


def test_project_renderer_rerender_clears_stale_workspace_and_artifacts(tmp_path: Path):
    artifact_store = ArtifactStore(tmp_path / "artifacts")
    renderer = ProjectRenderer(tmp_path / "workspaces", artifact_store)
    state = make_state()

    first_render = renderer.render(state)
    workspace_dir = Path(first_render.workspace_dir)
    stale_workspace_file = workspace_dir / "op_host" / "demo_def.cpp"
    stale_workspace_file.write_text("// stale content\n", encoding="utf-8")
    artifact_store.write_text(state.job_id, "project/stale.txt", "stale artifact")

    rerendered = renderer.render(state)

    assert "// stale content" not in stale_workspace_file.read_text(encoding="utf-8")
    assert "project/stale.txt" not in rerendered.rendered_files
    assert "project/stale.txt" not in artifact_store.list_files(state.job_id)


def test_project_renderer_failed_rerender_preserves_last_good_snapshot(
    tmp_path: Path, monkeypatch
):
    artifact_store = ArtifactStore(tmp_path / "artifacts")
    renderer = ProjectRenderer(tmp_path / "workspaces", artifact_store)
    state = make_state()

    first_render = renderer.render(state)
    workspace_dir = Path(first_render.workspace_dir)
    original_workspace_file = workspace_dir / "spec.json"
    original_workspace_content = original_workspace_file.read_text(encoding="utf-8")
    original_artifacts = artifact_store.list_files(state.job_id)

    def fail_generate_skeleton(*args, **kwargs):
        raise RuntimeError("boom during rerender")

    monkeypatch.setattr(skeleton_module, "generate_skeleton", fail_generate_skeleton)

    with pytest.raises(RuntimeError, match="boom during rerender"):
        renderer.render(state)

    assert original_workspace_file.exists()
    assert original_workspace_file.read_text(encoding="utf-8") == original_workspace_content
    assert artifact_store.list_files(state.job_id) == original_artifacts


def test_project_renderer_rolls_back_workspace_when_artifact_swap_fails(
    tmp_path: Path, monkeypatch
):
    artifact_store = ArtifactStore(tmp_path / "artifacts")
    renderer = ProjectRenderer(tmp_path / "workspaces", artifact_store)
    state = make_state()

    first_render = renderer.render(state)
    workspace_dir = Path(first_render.workspace_dir)
    original_workspace_spec = (workspace_dir / "spec.json").read_text(encoding="utf-8")
    original_artifact_spec = (artifact_store.root / state.job_id / "spec.json").read_text(
        encoding="utf-8"
    )

    rerender_state = state.model_copy(
        update={
            "request": state.request.model_copy(update={"target_soc": "ascend910b"})
        }
    )

    original_activate_snapshot = renderer._activate_snapshot
    activation_calls = 0

    def fail_artifact_swap(destination: Path, staged: Path) -> None:
        nonlocal activation_calls
        activation_calls += 1
        if activation_calls == 2:
            raise RuntimeError("boom during artifact swap")
        original_activate_snapshot(destination, staged)

    monkeypatch.setattr(renderer, "_activate_snapshot", fail_artifact_swap)

    with pytest.raises(RuntimeError, match="boom during artifact swap"):
        renderer.render(rerender_state)

    assert (workspace_dir / "spec.json").read_text(encoding="utf-8") == original_workspace_spec
    assert (
        artifact_store.root / state.job_id / "spec.json"
    ).read_text(encoding="utf-8") == original_artifact_spec
