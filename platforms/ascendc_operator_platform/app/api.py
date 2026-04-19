from fastapi import FastAPI
from pydantic import BaseModel

from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.orchestrator import JobOrchestrator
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


def create_app(settings: AppSettings | None = None) -> FastAPI:
    app_settings = settings or AppSettings()
    app = FastAPI(title="AscendC Operator Platform")
    checkpointer = build_checkpointer(app_settings)
    orchestrator = JobOrchestrator(
        MetadataStore(app_settings.metadata_root),
        generation_checkpointer=checkpointer,
    )
    app.state.orchestrator = orchestrator
    app.state.generation_checkpointer = checkpointer

    @app.on_event("shutdown")
    def close_generation_checkpointer():
        checkpointer = getattr(app.state, "generation_checkpointer", None)
        if checkpointer is None:
            return

        conn = getattr(checkpointer, "conn", None)
        if conn is not None:
            conn.close()
        app.state.generation_checkpointer = None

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
        return state.model_dump(mode="json")

    @app.get("/jobs/{job_id}")
    def get_job(job_id: str):
        state = orchestrator.get_job(job_id)
        return state.model_dump(mode="json")

    @app.post("/jobs/{job_id}/repair")
    def repair_job(job_id: str):
        state = orchestrator.repair_job(job_id)
        return state.model_dump(mode="json")

    return app
