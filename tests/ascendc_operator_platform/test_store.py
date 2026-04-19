from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.store.artifacts import ArtifactStore
from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore


def make_state() -> OperatorJobState:
    return OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.INTAKE,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
    )


def test_metadata_store_round_trip(tmp_path: Path):
    store = MetadataStore(tmp_path)
    state = make_state()

    store.save_state(state)
    loaded = store.load_state("job-001")

    assert loaded.job_id == "job-001"
    assert loaded.request.op_name == "demo"


def test_artifact_store_writes_job_scoped_file(tmp_path: Path):
    store = ArtifactStore(tmp_path)

    artifact_path = store.write_text("job-001", "spec.json", '{"op_name":"demo"}')

    assert artifact_path.name == "spec.json"
    assert artifact_path.read_text(encoding="utf-8") == '{"op_name":"demo"}'


def test_artifact_store_lists_job_files(tmp_path: Path):
    store = ArtifactStore(tmp_path)
    store.write_text("job-001", "spec.json", "{}")
    store.write_text("job-001", "project/op_host/demo_def.cpp", "// demo")

    assert store.list_files("job-001") == [
        "project/op_host/demo_def.cpp",
        "spec.json",
    ]
