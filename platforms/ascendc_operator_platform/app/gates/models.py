from pydantic import BaseModel, Field

from platforms.ascendc_operator_platform.app.failures import FailureCode


class GateResult(BaseModel):
    gate_name: str
    passed: bool
    failures: list[FailureCode] = Field(default_factory=list)
    details: dict[str, object] = Field(default_factory=dict)
