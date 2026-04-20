from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Body, FastAPI, HTTPException
from pydantic import BaseModel

from platforms.ascendc_operator_platform.app.models.hitl import (
    ResumeDecision,
    ResumeDecisionEnvelope,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.orchestrator import (
    JobConflictError,
    JobOrchestrator,
)
from platforms.ascendc_operator_platform.app.renderer.project_renderer import (
    ProjectRenderer,
)
from platforms.ascendc_operator_platform.app.runners.benchmark_runner import (
    FakeBenchmarkRunner,
)
from platforms.ascendc_operator_platform.app.runners.compile_runner import (
    FakeCompileRunner,
)
from platforms.ascendc_operator_platform.app.runners.precision_runner import (
    FakePrecisionRunner,
)
from platforms.ascendc_operator_platform.app.settings import AppSettings
from platforms.ascendc_operator_platform.app.runtime.checkpointing import (
    build_checkpointer,
)
from platforms.ascendc_operator_platform.app.store.artifacts import ArtifactStore
from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore
from platforms.ascendc_operator_platform.app.workflows.tuning import (
    build_tuning_graph,
)


class CreateJobRequest(BaseModel):
    session_id: str
    op_name: str
    goal_type: str
    target_soc: str
    kernel_mode: str
    math_definition: str


def _not_found(job_id: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"Job '{job_id}' was not found.")


def _conflict(exc: JobConflictError) -> HTTPException:
    return HTTPException(status_code=409, detail=str(exc))


def _unprocessable(message: str) -> HTTPException:
    return HTTPException(status_code=422, detail=message)


ResumeRequest = ResumeDecision | ResumeDecisionEnvelope
ResumeBody = Annotated[ResumeRequest, Body(...)]


def _normalize_resume_decision(payload: ResumeRequest) -> ResumeDecision:
    if isinstance(payload, ResumeDecisionEnvelope):
        return payload.decision
    return payload


def _validate_resume_decision(
    orchestrator: JobOrchestrator, job_id: str, decision: ResumeDecision
) -> None:
    runtime = orchestrator.get_runtime(job_id)
    interrupt = runtime.pending_interrupt
    if not runtime.is_paused or interrupt is None:
        raise _unprocessable("Job is not paused for a resumable interrupt.")

    option_ids = {option.id for option in interrupt.options}
    if interrupt.interrupt_type in {
        "platform_selection",
        "performance_candidate_review",
    }:
        if not decision.selected_option:
            raise _unprocessable(
                f"Resume decision for {interrupt.interrupt_type} requires selected_option."
            )
        if decision.selected_option not in option_ids:
            raise _unprocessable(
                "Resume decision selected_option must match the active interrupt options."
            )
        return

    if option_ids and decision.action not in option_ids:
        raise _unprocessable(
            "Resume decision action must match the active interrupt options."
        )


def _job_response(orchestrator: JobOrchestrator, job_id: str) -> dict[str, object]:
    state = orchestrator.get_job(job_id)
    runtime = orchestrator.get_runtime(job_id)
    payload = state.model_dump(mode="json")
    payload["runtime"] = runtime.model_dump(mode="json")
    payload["state_summary"] = runtime.status_summary
    payload["interrupt"] = (
        runtime.pending_interrupt.model_dump(mode="json")
        if runtime.pending_interrupt is not None
        else None
    )
    return payload


def create_app(settings: AppSettings | None = None) -> FastAPI:
    app_settings = settings or AppSettings()

    def _checkpoint_settings(
        *,
        db_path,
        backend: str | None = None,
        postgres_dsn: str | None = None,
    ) -> AppSettings:
        return app_settings.model_copy(
            update={
                "checkpoint_backend": backend or app_settings.checkpoint_backend,
                "checkpoint_db_path": db_path,
                "postgres_checkpoint_dsn": (
                    postgres_dsn
                    if postgres_dsn is not None
                    else app_settings.postgres_checkpoint_dsn
                ),
            }
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            yield
        finally:
            for attr in (
                "generation_checkpointer",
                "repair_checkpointer",
                "tuning_checkpointer",
            ):
                checkpointer = getattr(app.state, attr, None)
                if checkpointer is None:
                    continue

                conn = getattr(checkpointer, "conn", None)
                if conn is not None:
                    conn.close()
                setattr(app.state, attr, None)

    app = FastAPI(title="AscendC Operator Platform", lifespan=lifespan)
    generation_checkpointer = build_checkpointer(app_settings)
    repair_checkpointer = build_checkpointer(
        _checkpoint_settings(
            db_path=app_settings.checkpoint_root / "repair-langgraph.sqlite"
        )
    )
    tuning_checkpointer = build_checkpointer(
        _checkpoint_settings(
            db_path=app_settings.tuning_checkpoint_db_path,
            backend=app_settings.tuning_checkpoint_backend,
            postgres_dsn=app_settings.tuning_postgres_checkpoint_dsn,
        )
    )
    metadata_store = MetadataStore(app_settings.metadata_root)
    artifact_store = ArtifactStore(app_settings.artifact_root)
    renderer = ProjectRenderer(app_settings.workspace_root, artifact_store)
    compile_runner = FakeCompileRunner()
    precision_runner = FakePrecisionRunner()
    tuning_graph = build_tuning_graph(
        renderer=renderer,
        compile_runner=compile_runner,
        precision_runner=precision_runner,
        benchmark_runner=FakeBenchmarkRunner(),
        metadata_store=metadata_store,
        artifact_store=artifact_store,
        checkpointer=tuning_checkpointer,
    )
    orchestrator = JobOrchestrator(
        metadata_store,
        generation_checkpointer=generation_checkpointer,
        repair_checkpointer=repair_checkpointer,
        tuning_graph=tuning_graph,
    )
    app.state.orchestrator = orchestrator
    app.state.generation_checkpointer = generation_checkpointer
    app.state.repair_checkpointer = repair_checkpointer
    app.state.tuning_checkpointer = tuning_checkpointer

    @app.post("/jobs", status_code=201)
    def create_job(payload: CreateJobRequest):
        state = orchestrator.create_job(
            RequestSpec(
                op_name=payload.op_name,
                goal_type=payload.goal_type,
                target_soc=payload.target_soc,
                kernel_mode=payload.kernel_mode,
                math_definition=payload.math_definition,
            ),
            session_id=payload.session_id,
        )
        return _job_response(orchestrator, state.job_id)

    @app.get("/jobs/{job_id}")
    def get_job(job_id: str):
        try:
            return _job_response(orchestrator, job_id)
        except FileNotFoundError as exc:
            raise _not_found(job_id) from exc

    @app.post("/jobs/{job_id}/repair")
    def repair_job(job_id: str):
        try:
            state = orchestrator.repair_job(job_id)
            return _job_response(orchestrator, state.job_id)
        except FileNotFoundError as exc:
            raise _not_found(job_id) from exc
        except JobConflictError as exc:
            raise _conflict(exc) from exc

    @app.post("/jobs/{job_id}/tune")
    def tune_job(job_id: str):
        try:
            state = orchestrator.tune_job(job_id)
            return _job_response(orchestrator, state.job_id)
        except FileNotFoundError as exc:
            raise _not_found(job_id) from exc
        except JobConflictError as exc:
            raise _conflict(exc) from exc

    @app.post("/jobs/{job_id}/resume")
    def resume_job(job_id: str, payload: ResumeBody):
        try:
            decision = _normalize_resume_decision(payload)
            _validate_resume_decision(orchestrator, job_id, decision)
            state = orchestrator.resume_job(job_id, decision.model_dump(mode="json"))
            return _job_response(orchestrator, state.job_id)
        except FileNotFoundError as exc:
            raise _not_found(job_id) from exc
        except JobConflictError as exc:
            raise _conflict(exc) from exc

    @app.get("/jobs/{job_id}/history")
    def get_job_history(job_id: str):
        try:
            return {"job_id": job_id, "history": orchestrator.get_history(job_id)}
        except FileNotFoundError as exc:
            raise _not_found(job_id) from exc

    @app.post("/jobs/{job_id}/cancel")
    def cancel_job(job_id: str):
        try:
            state = orchestrator.cancel_job(job_id)
            return _job_response(orchestrator, state.job_id)
        except FileNotFoundError as exc:
            raise _not_found(job_id) from exc

    return app
