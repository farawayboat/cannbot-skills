from datetime import datetime, timezone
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


class JobConflictError(RuntimeError):
    def __init__(self, job_id: str, message: str):
        super().__init__(message)
        self.job_id = job_id


class JobOrchestrator:
    def __init__(
        self,
        metadata_store: MetadataStore,
        generation_checkpointer=None,
        repair_checkpointer=None,
        generation_graph=None,
        repair_graph=None,
        tuning_graph=None,
    ):
        self.metadata_store = metadata_store
        self.generation_graph = (
            build_generation_graph(checkpointer=generation_checkpointer)
            if generation_graph is None
            else generation_graph
        )
        self.repair_graph = (
            build_repair_graph(checkpointer=repair_checkpointer)
            if repair_graph is None
            else repair_graph
        )
        self.tuning_graph = tuning_graph

    def _graph_config(self, job_id: str) -> dict[str, object]:
        return {"configurable": {"thread_id": job_id}}

    def _graph_for_type(self, graph_type: str):
        if graph_type == "generation":
            return self.generation_graph
        if graph_type == "repair":
            return self.repair_graph
        if graph_type == "tuning" and self.tuning_graph is not None:
            return self.tuning_graph
        raise ValueError(f"Unsupported graph type: {graph_type}")

    def _runtime_record(
        self,
        job_id: str,
        session_id: str,
        graph_type: str,
        state: OperatorJobState,
        snapshot,
        resume_count: int = 0,
        created_at=None,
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
                status_summary = state.runtime_status_summary(is_paused=True)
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
            created_at=created_at or datetime.now(timezone.utc),
        )

    def _append_history_entry(
        self,
        *,
        job_id: str,
        state: OperatorJobState,
        runtime: JobRuntimeRecord,
        event: str,
        decision: dict[str, object] | None = None,
    ) -> None:
        payload: dict[str, object] = {
            "event": event,
            "timestamp": runtime.updated_at.isoformat(),
            "graph_type": runtime.graph_type,
            "status": state.status.value,
            "status_summary": runtime.status_summary,
            "failure_code": state.last_failure_code,
            "resume_count": runtime.resume_count,
            "cancel_requested": state.cancel_requested,
            "checkpoint_id": runtime.last_checkpoint_id,
            "interrupt": (
                runtime.pending_interrupt.model_dump(mode="json")
                if runtime.pending_interrupt is not None
                else None
            ),
        }
        if decision is not None:
            payload["decision"] = decision
        self.metadata_store.append_history(job_id, payload)

    def _persist_graph_result(
        self,
        job_id: str,
        session_id: str,
        graph_type: str,
        result: dict[str, object],
        resume_count: int = 0,
        history_event: str | None = None,
        decision: dict[str, object] | None = None,
    ) -> OperatorJobState:
        state = result["state"]
        snapshot = None
        prior_runtime = None
        graph = self._graph_for_type(graph_type)
        if hasattr(graph, "get_state"):
            try:
                snapshot = graph.get_state(self._graph_config(job_id))
            except ValueError:
                snapshot = None
        try:
            prior_runtime = self.metadata_store.load_runtime_record(job_id)
        except FileNotFoundError:
            prior_runtime = None
        self.metadata_store.save_state(state)
        runtime = self._runtime_record(
            job_id=job_id,
            session_id=session_id,
            graph_type=graph_type,
            state=state,
            snapshot=snapshot,
            resume_count=resume_count,
            created_at=(
                prior_runtime.created_at if prior_runtime is not None else None
            ),
        )
        self.metadata_store.save_runtime_record(runtime)
        resolved_history_event = history_event
        if history_event == "auto":
            resolved_history_event = "paused" if runtime.is_paused else "updated"
        if resolved_history_event is not None:
            self._append_history_entry(
                job_id=job_id,
                state=state,
                runtime=runtime,
                event=resolved_history_event,
                decision=decision,
            )
        return state

    def _require_execution_allowed(self, state: OperatorJobState) -> None:
        if state.cancel_requested:
            raise JobConflictError(
                state.job_id,
                f"Job '{state.job_id}' is cancellation-requested and cannot continue.",
            )

    def _require_repairable_failed_state(self, state: OperatorJobState) -> None:
        if state.status != JobStatus.FAILED:
            raise JobConflictError(
                state.job_id,
                f"Job '{state.job_id}' is not in a repairable failed state.",
            )

    def _require_tunable_baseline_state(self, state: OperatorJobState) -> None:
        if not (
            state.status == JobStatus.SUCCEEDED
            and state.quality.compile_passed
            and state.quality.precision_passed
            and state.workspace_dir
            and state.rendered_files
            and state.operator_spec is not None
            and state.design_ir is not None
            and state.codegen_plan is not None
            and state.compile_report is not None
            and state.precision_report is not None
        ):
            raise JobConflictError(
                state.job_id,
                f"Job '{state.job_id}' is not in a tunable baseline state.",
            )

    def _require_no_active_paused_repair(self, job_id: str) -> None:
        try:
            runtime = self.get_runtime(job_id)
        except FileNotFoundError:
            return
        if runtime.graph_type == "repair" and runtime.is_paused:
            raise JobConflictError(
                job_id,
                f"Job '{job_id}' already has an active paused repair interrupt.",
            )

    def _require_no_active_paused_tuning(self, job_id: str) -> None:
        try:
            runtime = self.get_runtime(job_id)
        except FileNotFoundError:
            return
        if runtime.graph_type == "tuning" and runtime.is_paused:
            raise JobConflictError(
                job_id,
                f"Job '{job_id}' already has an active paused tuning interrupt.",
            )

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
        return self._persist_graph_result(
            job_id,
            session_id,
            "generation",
            result,
            history_event="auto",
        )

    def get_job(self, job_id: str) -> OperatorJobState:
        return self.metadata_store.load_state(job_id)

    def get_runtime(self, job_id: str) -> JobRuntimeRecord:
        return self.metadata_store.load_runtime_record(job_id)

    def get_history(self, job_id: str) -> list[dict[str, object]]:
        self.get_job(job_id)
        return self.metadata_store.load_history(job_id)

    def repair_job(self, job_id: str) -> OperatorJobState:
        state = self.get_job(job_id)
        self._require_execution_allowed(state)
        self._require_repairable_failed_state(state)
        self._require_no_active_paused_repair(job_id)
        result = self.repair_graph.invoke(
            {"state": state},
            self._graph_config(job_id),
        )
        return self._persist_graph_result(
            job_id,
            state.session_id,
            "repair",
            result,
            history_event="auto",
        )

    def tune_job(self, job_id: str) -> OperatorJobState:
        state = self.get_job(job_id)
        self._require_execution_allowed(state)
        self._require_tunable_baseline_state(state)
        self._require_no_active_paused_tuning(job_id)
        graph = self._graph_for_type("tuning")
        result = graph.invoke(
            {"state": state},
            self._graph_config(job_id),
        )
        return self._persist_graph_result(
            job_id,
            state.session_id,
            "tuning",
            result,
            history_event="auto",
        )

    def resume_job(self, job_id: str, decision: dict[str, object]) -> OperatorJobState:
        state = self.get_job(job_id)
        self._require_execution_allowed(state)
        runtime = self.get_runtime(job_id)
        graph = self._graph_for_type(runtime.graph_type)
        result = graph.invoke(Command(resume=decision), self._graph_config(job_id))
        return self._persist_graph_result(
            job_id,
            runtime.session_id,
            runtime.graph_type,
            result,
            resume_count=runtime.resume_count + 1,
            history_event="resumed",
            decision=decision,
        )

    def cancel_job(self, job_id: str) -> OperatorJobState:
        state = self.get_job(job_id)
        runtime = self.get_runtime(job_id)
        canceled_state = state.model_copy(update={"cancel_requested": True})
        self.metadata_store.save_state(canceled_state)
        canceled_runtime = runtime.model_copy(
            update={
                "status_summary": canceled_state.runtime_status_summary(
                    is_paused=runtime.is_paused
                ),
                "updated_at": datetime.now(timezone.utc),
            }
        )
        self.metadata_store.save_runtime_record(canceled_runtime)
        self._append_history_entry(
            job_id=job_id,
            state=canceled_state,
            runtime=canceled_runtime,
            event="cancel_requested",
        )
        return canceled_state
