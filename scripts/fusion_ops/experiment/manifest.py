"""Load and validate experiment manifest."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path


def _resolve_path(raw: str) -> Path:
    """Expand $ENV_VAR references in a path string, then return a Path."""
    return Path(os.path.expandvars(raw))


@dataclass
class OpEntry:
    op_name: str
    repo: str
    category: str
    pattern: str = "elementwise"
    complexity: int = 0
    kernel_mode: str = "regbase"
    invoke_mode: str = "full"


@dataclass
class TestMatrix:
    shapes: list[list[int]]
    dtypes: list[str]


@dataclass
class Experiment:
    experiment_id: str
    description: str
    backend: str
    cann: Path
    target_soc: str
    operators: list[OpEntry]
    test_matrix: TestMatrix
    scoring: dict
    thresholds: dict
    skip_compile: bool = False
    model: str = ""

    @classmethod
    def load(cls, path: Path) -> "Experiment":
        with open(path) as f:
            data = json.load(f)
        ops = [OpEntry(**o) for o in data["operators"]]
        tm = TestMatrix(**data["test_matrix"])
        return cls(
            experiment_id=data["experiment_id"],
            description=data["description"],
            backend=data["backend"],
            cann=_resolve_path(data["cann"]),
            target_soc=data["target_soc"],
            operators=ops,
            test_matrix=tm,
            scoring=data["scoring"],
            thresholds=data["thresholds"],
            skip_compile=data.get("skip_compile", False),
            model=data.get("model", ""),
        )

    @property
    def test_cases(self) -> list[tuple[list[int], str]]:
        """Return all (shape, dtype) pairs from the test matrix."""
        return [
            (shape, dtype)
            for shape in self.test_matrix.shapes
            for dtype in self.test_matrix.dtypes
        ]
