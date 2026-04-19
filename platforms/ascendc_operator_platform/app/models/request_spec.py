from typing import Literal

from pydantic import BaseModel, Field


PriorityName = Literal["compile", "precision", "perf"]


class RequestSpec(BaseModel):
    op_name: str
    goal_type: Literal["create", "modify", "repair", "tune", "fuse"]
    target_soc: Literal["ascend950", "ascend910b"]
    kernel_mode: Literal["regbase", "dag", "membase"]
    math_definition: str
    io_signature: dict[str, object] = Field(default_factory=dict)
    constraints: dict[str, object] = Field(default_factory=dict)
    priority_profile: tuple[PriorityName, ...] = ("compile", "precision", "perf")
