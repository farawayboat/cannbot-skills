from pydantic import BaseModel, Field


class DesignIR(BaseModel):
    compute_pattern: str
    tiling_strategy: dict[str, object] = Field(default_factory=dict)
    memory_plan: dict[str, object] = Field(default_factory=dict)
    pipeline_plan: dict[str, object] = Field(default_factory=dict)
    api_plan: dict[str, object] = Field(default_factory=dict)
    kernel_layout: dict[str, object] = Field(default_factory=dict)
    reference_bindings: list[dict[str, object]] = Field(default_factory=list)
    risk_points: list[str] = Field(default_factory=list)
