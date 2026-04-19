from __future__ import annotations

from pathlib import Path
import sqlite3

from langgraph.checkpoint.sqlite import SqliteSaver

from platforms.ascendc_operator_platform.app.settings import AppSettings


def build_checkpointer(settings: AppSettings):
    if settings.checkpoint_backend != "sqlite":
        raise ValueError(
            f"Unsupported checkpoint backend: {settings.checkpoint_backend}"
        )

    db_path = Path(settings.checkpoint_db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.touch(exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    return SqliteSaver(conn)
