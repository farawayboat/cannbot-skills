"""Artifact loader for output/{op}/ directory files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class ArtifactLoader:
    """Loads and caches operator development artifacts from output/{op}/ directory."""

    # Canonical filenames for each artifact
    _FILENAMES = {
        "op_issues": "op_issues.json",
        "spec_review": "spec_review.json",
        "cross_review_design": "cross_review_design.json",
        "cross_review_code": "cross_review_code.json",
        "validation_report": "validation_report.md",
        "spec": "spec.json",
        "design": "design.md",
    }

    def __init__(self, op_dir: Path) -> None:
        self.op_dir = op_dir
        self.op_name = op_dir.name
        self._cache: dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Low-level loaders
    # ------------------------------------------------------------------

    _PARSE_ERRORS: dict[str, str] = {}  # filename -> error message

    def _load_json(self, filename: str) -> Any:
        """Load a JSON file from op_dir. Returns None if missing or malformed.

        Parse errors are tracked in _PARSE_ERRORS for reporting.
        """
        if filename in self._cache:
            return self._cache[filename]
        path = self.op_dir / filename
        if not path.exists():
            self._cache[filename] = None
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            self._PARSE_ERRORS[filename] = str(e)
            data = None
        self._cache[filename] = data
        return data

    def _load_text(self, filename: str) -> str | None:
        """Load a text file from op_dir. Returns None if missing."""
        if filename in self._cache:
            return self._cache[filename]
        path = self.op_dir / filename
        if not path.exists():
            self._cache[filename] = None
            return None
        data = path.read_text(encoding="utf-8")
        self._cache[filename] = data
        return data

    # ------------------------------------------------------------------
    # Properties (artifacts)
    # ------------------------------------------------------------------

    @property
    def op_issues(self) -> list:
        """List of issue records from op_issues.json. Empty list if missing."""
        data = self._load_json(self._FILENAMES["op_issues"])
        if data is None:
            return []
        if isinstance(data, list):
            return data
        return []

    @property
    def spec_review(self) -> dict | None:
        """Parsed spec_review.json, or None if missing."""
        return self._load_json(self._FILENAMES["spec_review"])

    @property
    def cross_review_design(self) -> dict | None:
        """Parsed cross_review_design.json, or None if missing."""
        return self._load_json(self._FILENAMES["cross_review_design"])

    @property
    def cross_review_code(self) -> dict | None:
        """Parsed cross_review_code.json, or None if missing."""
        return self._load_json(self._FILENAMES["cross_review_code"])

    @property
    def validation_report(self) -> str | None:
        """Raw text of validation_report.md, or None if missing."""
        return self._load_text(self._FILENAMES["validation_report"])

    @property
    def spec(self) -> dict | None:
        """Parsed spec.json, or None if missing."""
        return self._load_json(self._FILENAMES["spec"])

    @property
    def design(self) -> str | None:
        """Raw text of design.md, or None if missing."""
        return self._load_text(self._FILENAMES["design"])

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    def available_artifacts(self) -> dict[str, str]:
        """Return a dict mapping filename -> status.

        Status is one of: "yes", "no", "corrupt" (file exists but JSON parse failed).
        """
        result = {}
        for filename in self._FILENAMES.values():
            path = self.op_dir / filename
            if not path.exists():
                result[filename] = "no"
            elif filename in self._PARSE_ERRORS:
                result[filename] = "corrupt"
            else:
                result[filename] = "yes"
        return result
