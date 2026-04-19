from pydantic import BaseModel, Field


class OperatorSpec(BaseModel):
    op_name: str
    op_family: str
    dtype_matrix: dict[str, object]
    shape_semantics: dict[str, object] = Field(default_factory=dict)
    numerical_contract: dict[str, object] = Field(default_factory=dict)
    platform_constraints: dict[str, object] = Field(default_factory=dict)
    test_contract: dict[str, object] = Field(default_factory=dict)
