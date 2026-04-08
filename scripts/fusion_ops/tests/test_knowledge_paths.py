#!/usr/bin/env python3
"""Path consistency checks for knowledge card system.

Verifies that workflow files and CLAUDE.md use the new knowledge card paths
and do not contain stale references from the old operator_cards layout.

Run:
    python scripts/fusion_ops/tests/test_knowledge_paths.py
"""

import re
import sys
from pathlib import Path

# Script lives at scripts/fusion_ops/tests/test_knowledge_paths.py
# Repo root is 4 levels up.
REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent

WORKFLOW_DIR = REPO_ROOT / "teams" / "ascendc-fusion-ops-team" / "references" / "workflows"
CLAUDE_MD = REPO_ROOT / "teams" / "ascendc-fusion-ops-team" / "CLAUDE.md"
PATTERNS_YAML = REPO_ROOT / "docs" / "knowledge" / "notes" / "knowledge_cards" / "_patterns.yaml"

WORKFLOW_FILES = [
    WORKFLOW_DIR / "new_operator.md",
    WORKFLOW_DIR / "kernel_direct_invoke.md",
    WORKFLOW_DIR / "modify_operator.md",
]

VALID_PLATFORM_SUFFIXES = {"950_regbase", "910b_membase", "common"}

errors: list[str] = []


def load_patterns_vocab() -> set[str]:
    """Load valid pattern names from _patterns.yaml.

    Parses the YAML manually to avoid a PyYAML dependency — the file format
    is a simple list under a 'patterns:' key.
    """
    if not PATTERNS_YAML.exists():
        errors.append(f"_patterns.yaml not found at {PATTERNS_YAML}")
        return set()

    vocab: set[str] = set()
    in_patterns = False
    for line in PATTERNS_YAML.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        if stripped == "patterns:":
            in_patterns = True
            continue
        if in_patterns:
            if stripped.startswith("- "):
                # Take the pattern name before any inline comment
                name = stripped[2:].split("#")[0].strip()
                if name:
                    vocab.add(name)
            elif stripped and not stripped.startswith(" ") and not stripped.startswith("-"):
                # New top-level key — end of the patterns list
                break
    return vocab


def _is_in_p3_block(text: str, pos: int) -> bool:
    """Return True if character at *pos* falls inside a 'sub-agent P3' block.

    A P3 block starts at a line matching '子 agent P3' or 'sub-agent P3' and
    ends at the next sub-agent header line (lines containing '子 agent' or
    'sub-agent' with a different number/label) or at the next markdown
    section header ('^##').
    """
    lines = text.splitlines(keepends=True)
    # Build a list of (line_start_char_pos, line_text)
    char_pos = 0
    line_spans: list[tuple[int, int, str]] = []
    for ln in lines:
        line_spans.append((char_pos, char_pos + len(ln), ln))
        char_pos += len(ln)

    # Find which line our position belongs to
    target_line_idx = 0
    for i, (start, end, _) in enumerate(line_spans):
        if start <= pos < end:
            target_line_idx = i
            break

    # Search backwards for the nearest P3 / sub-agent / section header
    p3_pattern = re.compile(r"子\s*agent\s+P3|sub-agent\s+P3", re.IGNORECASE)
    agent_header_pattern = re.compile(r"子\s*agent\s+P\d|sub-agent\s+P\d", re.IGNORECASE)
    section_header_pattern = re.compile(r"^##")

    p3_start_line = None
    for i in range(target_line_idx, -1, -1):
        ln_text = line_spans[i][2]
        if p3_pattern.search(ln_text):
            p3_start_line = i
            break
        # Hit a different sub-agent header or section header before finding P3
        if i < target_line_idx and (
            agent_header_pattern.search(ln_text) or section_header_pattern.match(ln_text)
        ):
            return False

    if p3_start_line is None:
        return False

    # Confirm the block hasn't ended before our target line
    for i in range(p3_start_line + 1, target_line_idx + 1):
        ln_text = line_spans[i][2]
        # A new sub-agent header (but not another P3 — treat that edge case
        # conservatively as ending the block)
        if agent_header_pattern.search(ln_text) or section_header_pattern.match(ln_text.strip()):
            return False

    return True


def check_no_stale_operator_cards(path: Path, text: str) -> None:
    """Check 1: No stale operator_cards/algorithms or operator_cards/templates paths."""
    stale_patterns = [
        r"operator_cards/algorithms",
        r"operator_cards/templates",
    ]
    for pat in stale_patterns:
        for m in re.finditer(pat, text):
            errors.append(
                f"{path.name}: stale path '{m.group()}' found at offset {m.start()} "
                f"(migrate to notes/operator_cards/ or notes/knowledge_cards/)"
            )


def check_no_platform_draft_dir_variable(path: Path, text: str) -> None:
    """Check 2: PLATFORM_DRAFT_DIR variable not used outside sub-agent P3 blocks.

    Exceptions:
    - Inside a '子 agent P3' / 'sub-agent P3' block (structure-convention reads).
    - Lines that contain '删除', '不再', or 'removed' (explaining removal).
    """
    for m in re.finditer(r"\{PLATFORM_DRAFT_DIR\}", text):
        # Exception: explanatory lines
        line_start = text.rfind("\n", 0, m.start()) + 1
        line_end = text.find("\n", m.end())
        line_text = text[line_start:line_end] if line_end != -1 else text[line_start:]
        if any(kw in line_text for kw in ("删除", "不再", "removed")):
            continue
        # Exception: inside a P3 block
        if _is_in_p3_block(text, m.start()):
            continue
        errors.append(
            f"{path.name}: {{PLATFORM_DRAFT_DIR}} variable at offset {m.start()} "
            f"(outside P3 block; variable is being removed)"
        )


def check_knowledge_card_patterns_valid(path: Path, text: str, vocab: set[str]) -> None:
    """Check 3: Literal pattern names in compiled knowledge_card paths are valid.

    Matches paths like knowledge_cards_{pattern}_{platform} where {pattern}
    is a literal (not a placeholder like {PATTERN}).
    Only flags patterns that are NOT placeholders (i.e., no surrounding braces).
    """
    if not vocab:
        return  # Vocab load failed; error already recorded

    # Match knowledge_cards_<something>_<platform_suffix>
    # <something> must be a literal word (no { })
    literal_pattern_re = re.compile(
        r"knowledge_cards_([A-Za-z][A-Za-z0-9_]*)_("
        + "|".join(re.escape(s) for s in VALID_PLATFORM_SUFFIXES)
        + r")\b"
    )
    for m in literal_pattern_re.finditer(text):
        pattern_name = m.group(1)
        if pattern_name not in vocab:
            errors.append(
                f"{path.name}: unknown pattern '{pattern_name}' in path '{m.group()}' "
                f"(not in _patterns.yaml)"
            )


def check_claude_md_has_knowledge_cards() -> None:
    """Check 4: CLAUDE.md must reference both new knowledge card path prefixes."""
    if not CLAUDE_MD.exists():
        errors.append(f"CLAUDE.md not found at {CLAUDE_MD}")
        return
    text = CLAUDE_MD.read_text(encoding="utf-8")
    for required in ("notes/knowledge_cards/", "notes/operator_cards/"):
        if required not in text:
            errors.append(
                f"CLAUDE.md: missing reference to '{required}' "
                f"(new knowledge card paths must be documented here)"
            )


def check_workflow_has_knowledge_cards(path: Path, text: str) -> None:
    """Check 5: Workflow files must reference compiled knowledge cards.

    Accepts either:
    - Template placeholder: knowledge_cards_{PATTERN}
    - Literal path fragment:  knowledge_cards_<anything>
    """
    if "knowledge_cards_" not in text:
        errors.append(
            f"{path.name}: no reference to 'knowledge_cards_' found "
            f"(workflow must reference compiled knowledge card paths)"
        )


def main() -> None:
    vocab = load_patterns_vocab()

    # Per-file checks
    for wf_path in WORKFLOW_FILES:
        if not wf_path.exists():
            errors.append(f"Workflow file not found: {wf_path}")
            continue
        text = wf_path.read_text(encoding="utf-8")
        check_no_stale_operator_cards(wf_path, text)
        check_no_platform_draft_dir_variable(wf_path, text)
        check_knowledge_card_patterns_valid(wf_path, text, vocab)
        check_workflow_has_knowledge_cards(wf_path, text)

    # Global checks
    check_claude_md_has_knowledge_cards()

    # Report
    if errors:
        print(f"FAIL: {len(errors)} issue(s) found:\n")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)
    else:
        print("PASS: All path consistency checks passed.")
        sys.exit(0)


if __name__ == "__main__":
    main()
