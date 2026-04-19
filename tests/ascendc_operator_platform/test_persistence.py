from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import pytest

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import StateGraph
from platforms.ascendc_operator_platform.app.models.hitl import InterruptEnvelope
from platforms.ascendc_operator_platform.app.models.job_runtime import (
    JobRuntimeRecord,
)
from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore
from platforms.ascendc_operator_platform.app.runtime.checkpointing import (
    build_checkpointer,
)
from platforms.ascendc_operator_platform.app.settings import AppSettings


def test_build_checkpointer_uses_sqlite_by_default(tmp_path: Path):
    settings = AppSettings(
        checkpoint_root=tmp_path / "checkpoints",
        checkpoint_db_path=tmp_path / "checkpoints" / "graph.sqlite",
    )

    checkpointer = build_checkpointer(settings)

    assert isinstance(checkpointer, SqliteSaver)
    builder = StateGraph(int)
    builder.add_node("add_one", lambda x: x + 1)
    builder.set_entry_point("add_one")
    builder.set_finish_point("add_one")
    graph = builder.compile(checkpointer=checkpointer)
    assert graph.invoke(1, {"configurable": {"thread_id": "thread-1"}}) == 2
    assert settings.checkpoint_db_path.exists()


def test_build_checkpointer_rejects_unsupported_backend(tmp_path: Path):
    settings = AppSettings(
        checkpoint_root=tmp_path / "checkpoints",
        checkpoint_db_path=tmp_path / "checkpoints" / "graph.sqlite",
        checkpoint_backend="postgres",
    )

    with pytest.raises(ValueError, match="Unsupported checkpoint backend: postgres"):
        build_checkpointer(settings)


def test_metadata_store_persists_runtime_record(tmp_path: Path):
    store = MetadataStore(tmp_path / "meta")
    record = JobRuntimeRecord(
        job_id="job-001",
        session_id="session-001",
        graph_type="generation",
        thread_id="job-001",
        status_summary="PAUSED",
        is_paused=True,
        pending_interrupt=InterruptEnvelope(
            interrupt_type="platform_selection",
            job_id="job-001",
            title="Select target",
            message="Pick one platform",
            options=[{"id": "ascend950-regbase", "label": "Ascend950 RegBase"}],
            context={"op_name": "demo"},
        ),
        last_checkpoint_id="cp-001",
        resume_count=0,
    )

    store.save_runtime_record(record)
    loaded = store.load_runtime_record("job-001")

    assert loaded.job_id == "job-001"
    assert loaded.is_paused is True
    assert loaded.pending_interrupt is not None
