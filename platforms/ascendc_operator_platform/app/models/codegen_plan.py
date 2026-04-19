from pydantic import BaseModel, Field


class CodegenPlan(BaseModel):
    file_plan: list[str]
    symbol_plan: dict[str, object] = Field(default_factory=dict)
    template_selection: dict[str, object] = Field(default_factory=dict)
    patch_units: list[str] = Field(default_factory=list)
    verification_hooks: list[str] = Field(default_factory=list)
