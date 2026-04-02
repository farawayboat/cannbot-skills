"""Shared domain models for analysis tools.

Used by both experiment/analyzer.py and scripts/log_analyzer/.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class CausalLink:
    """A single link in a causal chain: source → target with evidence."""
    source: str
    target: str
    evidence: str
    confidence: float = 0.8


# Extended root cause categories:
# 10 from record_outcome.py + 4 new categories
ROOT_CAUSE_CATEGORIES = [
    # --- from record_outcome.py ---
    "missing_api_doc",
    "missing_platform_rule",
    "template_bug",
    "cross_file_inconsistency",
    "missing_include",
    "dtype_handling",
    "tiling_error",
    "structural_defect",
    "runtime_logic",
    "unknown",
    # --- new categories ---
    "design_code_gap",
    "knowledge_gap",
    "build_environment",
    "prompt_deficiency",
]

# Root cause classification priority (highest → lowest)
ROOT_CAUSE_PRIORITY = [
    "knowledge_gap",
    "design_code_gap",
    "structural_defect",
    "build_environment",
    "cross_file_inconsistency",
    "missing_api_doc",
    "prompt_deficiency",
    "unknown",
]

# Knowledge issue type taxonomy
KNOWLEDGE_ISSUE_TYPES = [
    "doc_missing_or_outdated",
    "agent_misread_doc",
    "doc_conflict_between_sources",
]


@dataclass
class DocRef:
    """A reference to a documentation file, with an optional section hint."""
    path: str
    section_hint: str = ""

    @classmethod
    def parse(cls, text: str) -> "DocRef":
        """Parse a doc reference string like 'path/to/file.md §section hint'.

        Args:
            text: A string matching pattern '<path.md> <optional section hint>'

        Returns:
            DocRef with path and section_hint populated.
        """
        m = re.match(r"^([\w/._-]+\.md)\s*(.*)$", text.strip())
        if m:
            return cls(path=m.group(1), section_hint=m.group(2))
        return cls(path=text.strip(), section_hint="")
