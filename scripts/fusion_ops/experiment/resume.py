"""Checkpoint-based resume for experiment runs.

Persists progress to run_dir/progress.json so interrupted runs can be
restarted without re-processing already-completed operators.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class Progress:
    """Tracks per-operator progress for a single experiment run."""

    def __init__(
        self,
        run_id: str,
        status: str,
        phase: str,
        completed_ops: list[str],
        failed_ops: dict[str, str],
        pending_ops: list[str],
        current_op: str | None,
        generation_done: bool,
        started_at: str,
        run_dir: Path,
    ):
        self.run_id = run_id
        self.status = status
        self.phase = phase
        self.completed_ops = list(completed_ops)
        self.failed_ops = dict(failed_ops)
        self.pending_ops = list(pending_ops)
        self.current_op = current_op
        self.generation_done = generation_done
        self.started_at = started_at
        self.run_dir = Path(run_dir)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    @classmethod
    def create(cls, run_id: str, operator_names: list[str], run_dir: Path) -> "Progress":
        """Create new progress, save to disk."""
        started_at = datetime.now(timezone.utc).isoformat()
        progress = cls(
            run_id=run_id,
            status="running",
            phase="generate",
            completed_ops=[],
            failed_ops={},
            pending_ops=list(operator_names),
            current_op=None,
            generation_done=False,
            started_at=started_at,
            run_dir=run_dir,
        )
        progress.save()
        return progress

    @classmethod
    def load(cls, run_dir: Path) -> "Progress":
        """Load from run_dir/progress.json."""
        progress_path = Path(run_dir) / "progress.json"
        with open(progress_path) as f:
            data = json.load(f)
        return cls(
            run_id=data["run_id"],
            status=data["status"],
            phase=data["phase"],
            completed_ops=data["completed_ops"],
            failed_ops=data["failed_ops"],
            pending_ops=data["pending_ops"],
            current_op=data["current_op"],
            generation_done=data["generation_done"],
            started_at=data["started_at"],
            run_dir=Path(run_dir),
        )

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def save(self):
        """Write to run_dir/progress.json."""
        self.run_dir.mkdir(parents=True, exist_ok=True)
        progress_path = self.run_dir / "progress.json"
        with open(progress_path, "w") as f:
            json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "status": self.status,
            "started_at": self.started_at,
            "phase": self.phase,
            "completed_ops": self.completed_ops,
            "failed_ops": self.failed_ops,
            "pending_ops": self.pending_ops,
            "current_op": self.current_op,
            "generation_done": self.generation_done,
        }

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------

    def set_current(self, op_name: str):
        """Mark operator as in-progress, save."""
        self.current_op = op_name
        self.save()

    def mark_completed(self, op_name: str):
        """Move from pending to completed, clear current, save."""
        if op_name in self.pending_ops:
            self.pending_ops.remove(op_name)
        if op_name not in self.completed_ops:
            self.completed_ops.append(op_name)
        if self.current_op == op_name:
            self.current_op = None
        self.save()

    def mark_failed(self, op_name: str, reason: str):
        """Move from pending to failed, clear current, save."""
        if op_name in self.pending_ops:
            self.pending_ops.remove(op_name)
        self.failed_ops[op_name] = reason
        if self.current_op == op_name:
            self.current_op = None
        self.save()

    def finish(self):
        """Set status to 'completed', save."""
        self.status = "completed"
        self.save()

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    @property
    def is_resumable(self) -> bool:
        """True if status is 'running' or 'interrupted'."""
        return self.status in ("running", "interrupted")

    def get_remaining(self, include_failed: bool = False) -> list[str]:
        """Get ops that still need processing.

        If include_failed, re-add failed ones.
        If current_op is set (interrupted mid-op), prepend it to the list.
        """
        remaining = list(self.pending_ops)

        if include_failed:
            for op_name in self.failed_ops:
                if op_name not in remaining:
                    remaining.append(op_name)

        # Prepend current_op if it was interrupted (not yet in pending)
        if self.current_op and self.current_op not in remaining:
            remaining.insert(0, self.current_op)

        return remaining
