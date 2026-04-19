from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from platforms.ascendc_operator_platform.app.models.hitl import ResumeDecision
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.orchestrator import (
    JobConflictError,
    JobOrchestrator,
)
from platforms.ascendc_operator_platform.app.settings import AppSettings
from platforms.ascendc_operator_platform.app.runtime.checkpointing import (
    build_checkpointer,
)
from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore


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
    app = FastAPI(title="AscendC Operator Platform")
    generation_checkpointer = build_checkpointer(app_settings)
    repair_settings = app_settings.model_copy(
        update={
            "checkpoint_db_path": app_settings.checkpoint_root / "repair-langgraph.sqlite"
        }
    )
    repair_checkpointer = build_checkpointer(repair_settings)
    orchestrator = JobOrchestrator(
        MetadataStore(app_settings.metadata_root),
        generation_checkpointer=generation_checkpointer,
        repair_checkpointer=repair_checkpointer,
    )
    app.state.orchestrator = orchestrator
    app.state.generation_checkpointer = generation_checkpointer
    app.state.repair_checkpointer = repair_checkpointer

    @app.on_event("shutdown")
    def close_checkpointers():
        for attr in ("generation_checkpointer", "repair_checkpointer"):
            checkpointer = getattr(app.state, attr, None)
            if checkpointer is None:
                continue

            conn = getattr(checkpointer, "conn", None)
            if conn is not None:
                conn.close()
            setattr(app.state, attr, None)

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

    @app.post("/jobs/{job_id}/resume")
    def resume_job(job_id: str, payload: ResumeDecision):
        try:
            state = orchestrator.resume_job(job_id, payload.model_dump(mode="json"))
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
