from uuid import uuid4

from langgraph.types import Command

from platforms.ascendc_operator_platform.app.models.hitl import InterruptEnvelope
from platforms.ascendc_operator_platform.app.models.job_runtime import (
    JobRuntimeRecord,
)
from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore
from platforms.ascendc_operator_platform.app.workflows.generation import (
    build_generation_graph,
)
from platforms.ascendc_operator_platform.app.workflows.repair import (
    build_repair_graph,
)


class JobOrchestrator:
    def __init__(
        self,
        metadata_store: MetadataStore,
        generation_checkpointer=None,
        generation_graph=None,
        repair_graph=None,
    ):
        self.metadata_store = metadata_store
        self.generation_graph = (
            build_generation_graph(checkpointer=generation_checkpointer)
            if generation_graph is None
            else generation_graph
        )
        self.repair_graph = build_repair_graph() if repair_graph is None else repair_graph

    def _graph_config(self, job_id: str) -> dict[str, object]:
        return {"configurable": {"thread_id": job_id}}

    def _graph_for_type(self, graph_type: str):
        if graph_type == "generation":
            return self.generation_graph
        if graph_type == "repair":
            return self.repair_graph
        raise ValueError(f"Unsupported graph type: {graph_type}")

    def _runtime_record(
        self,
        job_id: str,
        session_id: str,
        graph_type: str,
        state: OperatorJobState,
        snapshot,
        resume_count: int = 0,
    ) -> JobRuntimeRecord:
        is_paused = False
        pending_interrupt = None
        last_checkpoint_id = None
        status_summary = state.runtime_status_summary()

        if snapshot is not None:
            snapshot_config = getattr(snapshot, "config", {}) or {}
            configurable = snapshot_config.get("configurable", {})
            last_checkpoint_id = configurable.get("checkpoint_id")

            tasks = getattr(snapshot, "tasks", ()) or ()
            if tasks:
                is_paused = True
                status_summary = "PAUSED"
                interrupts = getattr(tasks[0], "interrupts", ()) or ()
                if interrupts:
                    interrupt_value = getattr(interrupts[0], "value", None)
                    if interrupt_value is not None:
                        pending_interrupt = InterruptEnvelope.model_validate(
                            interrupt_value
                        )

        return JobRuntimeRecord(
            job_id=job_id,
            session_id=session_id,
            graph_type=graph_type,
            thread_id=job_id,
            status_summary=status_summary,
            is_paused=is_paused,
            pending_interrupt=pending_interrupt,
            last_checkpoint_id=last_checkpoint_id,
            resume_count=resume_count,
        )

    def _persist_graph_result(
        self,
        job_id: str,
        session_id: str,
        graph_type: str,
        result: dict[str, object],
        resume_count: int = 0,
    ) -> OperatorJobState:
        state = result["state"]
        snapshot = None
        graph = self._graph_for_type(graph_type)
        if hasattr(graph, "get_state"):
            try:
                snapshot = graph.get_state(self._graph_config(job_id))
            except ValueError:
                snapshot = None
        self.metadata_store.save_state(state)
        self.metadata_store.save_runtime_record(
            self._runtime_record(
                job_id=job_id,
                session_id=session_id,
                graph_type=graph_type,
                state=state,
                snapshot=snapshot,
                resume_count=resume_count,
            )
        )
        return state

    def create_job(self, request: RequestSpec, session_id: str) -> OperatorJobState:
        job_id = str(uuid4())
        state = OperatorJobState(
            job_id=job_id,
            session_id=session_id,
            status=JobStatus.INTAKE,
            request=request,
        )
        result = self.generation_graph.invoke(
            {"state": state},
            self._graph_config(job_id),
        )
        return self._persist_graph_result(job_id, session_id, "generation", result)

    def get_job(self, job_id: str) -> OperatorJobState:
        return self.metadata_store.load_state(job_id)

    def get_runtime(self, job_id: str) -> JobRuntimeRecord:
        return self.metadata_store.load_runtime_record(job_id)

    def repair_job(self, job_id: str) -> OperatorJobState:
        state = self.get_job(job_id)
        result = self.repair_graph.invoke(
            {"state": state},
            self._graph_config(job_id),
        )
        return self._persist_graph_result(job_id, state.session_id, "repair", result)

    def resume_job(self, job_id: str, decision: dict[str, object]) -> OperatorJobState:
        runtime = self.get_runtime(job_id)
        graph = self._graph_for_type(runtime.graph_type)
        state = self.get_job(job_id)
        result = graph.invoke(Command(resume=decision), self._graph_config(job_id))
        return self._persist_graph_result(
            job_id,
            runtime.session_id,
            runtime.graph_type,
            result,
            resume_count=runtime.resume_count + 1,
        )
