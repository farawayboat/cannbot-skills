from datetime import datetime, timezone
from pathlib import Path
import sys
from types import SimpleNamespace

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import pytest

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import StateGraph
from langgraph.types import Command
from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.hitl import InterruptEnvelope
from platforms.ascendc_operator_platform.app.models.job_runtime import (
    JobRuntimeRecord,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore
from platforms.ascendc_operator_platform.app.runtime.checkpointing import (
    build_checkpointer,
)
from platforms.ascendc_operator_platform.app.settings import AppSettings
from platforms.ascendc_operator_platform.app.orchestrator import JobOrchestrator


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


class RecordingGenerationGraph:
    def __init__(self):
        self.calls: list[tuple[object, dict[str, object] | None]] = []
        self._state = None

    def invoke(self, payload, config=None):
        self.calls.append((payload, config))
        state = payload["state"]
        self._state = state.model_copy(
            update={"status": JobStatus.READY_FOR_DESIGN}
        )
        return {
            "state": self._state,
        }

    def get_state(self, config):
        return SimpleNamespace(
            config={
                "configurable": {
                    "thread_id": config["configurable"]["thread_id"],
                    "checkpoint_id": "cp-001",
                }
            },
            tasks=(),
            next=(),
            values={"state": self._state},
        )


class RecordingResumeGraph:
    def __init__(self):
        self.calls: list[tuple[object, dict[str, object] | None]] = []
        self._state = None
        self._paused = False

    def invoke(self, payload, config=None):
        self.calls.append((payload, config))
        if isinstance(payload, Command):
            self._state = self._state.model_copy(
                update={"review_flags": [str(payload.resume)]}
            )
            self._paused = False
            return {"state": self._state}

        self._state = payload["state"]
        self._paused = True
        return {
            "state": self._state,
            "__interrupt__": [
                SimpleNamespace(
                    value={
                        "interrupt_type": "manual_review",
                        "job_id": self._state.job_id,
                        "title": "Review",
                        "message": "Pause",
                        "options": [],
                        "context": {},
                    }
                )
            ],
        }

    def get_state(self, config):
        interrupts = ()
        next_steps = ()
        if self._paused:
            interrupts = (
                SimpleNamespace(
                    value={
                        "interrupt_type": "manual_review",
                        "job_id": self._state.job_id,
                        "title": "Review",
                        "message": "Pause",
                        "options": [],
                        "context": {},
                    },
                    resumable=True,
                    ns=["ask_human:0"],
                ),
            )
            next_steps = ("ask_human",)

        return SimpleNamespace(
            config={
                "configurable": {
                    "thread_id": config["configurable"]["thread_id"],
                    "checkpoint_id": "cp-002",
                }
            },
            tasks=(
                SimpleNamespace(
                    interrupts=interrupts,
                ),
            )
            if self._paused
            else (),
            next=next_steps,
            values={"state": self._state},
        )


def test_orchestrator_uses_thread_id_and_persists_runtime_summary(tmp_path: Path):
    graph = RecordingGenerationGraph()
    orchestrator = JobOrchestrator(
        metadata_store=MetadataStore(tmp_path / "meta"),
        generation_graph=graph,
        repair_graph=graph,
    )

    state = orchestrator.create_job(
        RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        session_id="session-001",
    )

    assert graph.calls[0][1] == {"configurable": {"thread_id": state.job_id}}
    runtime = orchestrator.get_runtime(state.job_id)
    assert runtime.thread_id == state.job_id
    assert runtime.status_summary == state.runtime_status_summary()
    assert runtime.graph_type == "generation"


def test_orchestrator_resumes_with_command_resume_and_same_thread(tmp_path: Path):
    graph = RecordingResumeGraph()
    metadata_store = MetadataStore(tmp_path / "meta")
    job_id = "job-001"
    state = OperatorJobState(
        job_id=job_id,
        session_id="session-001",
        status=JobStatus.READY_FOR_DESIGN,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
    )
    metadata_store.save_state(state)
    metadata_store.save_runtime_record(
        JobRuntimeRecord(
            job_id=job_id,
            session_id="session-001",
            graph_type="generation",
            thread_id=job_id,
            status_summary="PAUSED",
            is_paused=True,
            pending_interrupt=InterruptEnvelope(
                interrupt_type="manual_review",
                job_id=job_id,
                title="Review",
                message="Pause",
                options=[],
                context={},
            ),
        )
    )

    orchestrator = JobOrchestrator(
        metadata_store=metadata_store,
        generation_graph=graph,
        repair_graph=graph,
    )
    graph._state = state

    resumed = orchestrator.resume_job(
        job_id,
        {"action": "approve", "comment": "continue"},
    )

    assert graph.calls[0][1] == {"configurable": {"thread_id": job_id}}
    assert isinstance(graph.calls[0][0], Command)
    assert graph.calls[0][0].resume == {"action": "approve", "comment": "continue"}
    assert resumed.review_flags == ["{'action': 'approve', 'comment': 'continue'}"]
    runtime = orchestrator.get_runtime(job_id)
    assert runtime.is_paused is False


def test_orchestrator_blocks_resume_and_repair_after_cancel_requested(
    tmp_path: Path,
):
    graph = RecordingResumeGraph()
    metadata_store = MetadataStore(tmp_path / "meta")
    job_id = "job-001"
    state = OperatorJobState(
        job_id=job_id,
        session_id="session-001",
        status=JobStatus.READY_FOR_DESIGN,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        cancel_requested=True,
    )
    metadata_store.save_state(state)
    metadata_store.save_runtime_record(
        JobRuntimeRecord(
            job_id=job_id,
            session_id="session-001",
            graph_type="generation",
            thread_id=job_id,
            status_summary="PAUSED_CANCEL_REQUESTED",
            is_paused=True,
            pending_interrupt=InterruptEnvelope(
                interrupt_type="manual_review",
                job_id=job_id,
                title="Review",
                message="Pause",
                options=[],
                context={},
            ),
        )
    )

    orchestrator = JobOrchestrator(
        metadata_store=metadata_store,
        generation_graph=graph,
        repair_graph=graph,
    )

    with pytest.raises(RuntimeError, match="cancellation-requested"):
        orchestrator.resume_job(job_id, {"action": "approve"})

    with pytest.raises(RuntimeError, match="cancellation-requested"):
        orchestrator.repair_job(job_id)

    assert graph.calls == []


def test_orchestrator_preserves_runtime_created_at_across_resume(tmp_path: Path):
    graph = RecordingResumeGraph()
    metadata_store = MetadataStore(tmp_path / "meta")
    job_id = "job-001"
    created_at = datetime(2026, 4, 20, 8, 0, tzinfo=timezone.utc)
    state = OperatorJobState(
        job_id=job_id,
        session_id="session-001",
        status=JobStatus.READY_FOR_DESIGN,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
    )
    metadata_store.save_state(state)
    metadata_store.save_runtime_record(
        JobRuntimeRecord(
            job_id=job_id,
            session_id="session-001",
            graph_type="generation",
            thread_id=job_id,
            status_summary="PAUSED",
            is_paused=True,
            pending_interrupt=InterruptEnvelope(
                interrupt_type="manual_review",
                job_id=job_id,
                title="Review",
                message="Pause",
                options=[],
                context={},
            ),
            created_at=created_at,
        )
    )

    orchestrator = JobOrchestrator(
        metadata_store=metadata_store,
        generation_graph=graph,
        repair_graph=graph,
    )
    graph._state = state

    orchestrator.resume_job(job_id, {"action": "approve"})

    runtime = orchestrator.get_runtime(job_id)
    assert runtime.created_at == created_at
