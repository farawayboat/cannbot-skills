from pydantic import BaseModel, Field


class InterruptOption(BaseModel):
    id: str
    label: str


class InterruptEnvelope(BaseModel):
    interrupt_type: str
    job_id: str
    title: str
    message: str
    options: list[InterruptOption] = Field(default_factory=list)
    context: dict[str, object] = Field(default_factory=dict)


class ResumeDecision(BaseModel):
    action: str
    selected_option: str | None = None
    fields: dict[str, object] = Field(default_factory=dict)
    comment: str | None = None


class ResumeDecisionEnvelope(BaseModel):
    decision: ResumeDecision
