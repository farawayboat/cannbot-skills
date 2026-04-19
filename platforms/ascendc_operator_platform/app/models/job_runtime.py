from datetime import datetime, timezone

from pydantic import BaseModel, Field

from platforms.ascendc_operator_platform.app.models.hitl import InterruptEnvelope


class JobRuntimeRecord(BaseModel):
    job_id: str
    session_id: str
    graph_type: str
    thread_id: str
    status_summary: str
    is_paused: bool = False
    pending_interrupt: InterruptEnvelope | None = None
    last_checkpoint_id: str | None = None
    resume_count: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
