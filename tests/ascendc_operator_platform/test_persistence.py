from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import pytest

from platforms.ascendc_operator_platform.app.runtime.checkpointing import (
    build_checkpointer,
)
from platforms.ascendc_operator_platform.app.settings import AppSettings


def test_build_checkpointer_uses_sqlite_by_default(tmp_path: Path):
    settings = AppSettings(
        checkpoint_root=tmp_path / "checkpoints",
        checkpoint_db_path=tmp_path / "checkpoints" / "graph.sqlite",
    )

    checkpointer = build_checkpointer(settings)

    assert checkpointer is not None
    assert settings.checkpoint_db_path.exists()


def test_build_checkpointer_rejects_unsupported_backend(tmp_path: Path):
    settings = AppSettings(
        checkpoint_root=tmp_path / "checkpoints",
        checkpoint_db_path=tmp_path / "checkpoints" / "graph.sqlite",
        checkpoint_backend="postgres",
    )

    with pytest.raises(ValueError, match="Unsupported checkpoint backend: postgres"):
        build_checkpointer(settings)
