#!/usr/bin/env python3
"""Thin bridge from precision hunter outcomes into the shared memory skill."""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[3]
MEMORY_ROOT = REPO_ROOT / "skills" / "memory"
MEMORY_INIT = MEMORY_ROOT / "scripts" / "memory_init.py"
MEMORY_NEW = MEMORY_ROOT / "scripts" / "memory_new.py"
MEMORY_REBUILD_CATALOG = MEMORY_ROOT / "scripts" / "memory_rebuild_catalog.py"
ANCHOR_TITLE = "Precision Hunter Workflow"
ANCHOR_SOURCE = "docs/superpowers/specs/2026-04-13-ascendc-precision-hunter-design.md"
ANCHOR_ID = "core/concepts/precision-hunter-workflow"
ANCHOR_PATH = Path("memory/core/concepts/precision-hunter-workflow.md")
SYMPTOM_KINDS = ("numeric_mismatch", "aic_error", "hang_timeout", "no_output", "mixed")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Bridge precision hunter findings into memory.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    write_pattern = subparsers.add_parser("write-pattern", help="Write a reusable pattern entry.")
    add_project_args(write_pattern)
    write_pattern.add_argument("--root-cause", required=True)
    write_pattern.add_argument("--fix-summary", required=True)

    write_open_question = subparsers.add_parser("write-open-question", help="Write an open question as a decision entry.")
    add_project_args(write_open_question)

    append_counter_example = subparsers.add_parser(
        "append-counter-example",
        help="Append a counter-example to an existing pattern entry.",
    )
    append_counter_example.add_argument("--entry-path", required=True)
    append_counter_example.add_argument("--session", required=True)
    append_counter_example.add_argument("--summary", required=True)
    append_counter_example.add_argument("--evidence", required=True)

    return parser.parse_args()


def add_project_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--op-name", required=True)
    parser.add_argument("--symptom-kind", required=True, choices=SYMPTOM_KINDS)
    parser.add_argument("--fingerprint", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--session", required=True)
    parser.add_argument("--evidence", required=True)


def run_memory_script(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        [sys.executable, str(script), *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or result.stdout.strip() or f"command failed: {script.name}")
    return result


def ensure_anchor(project_root: Path, session: str) -> Path:
    run_memory_script(MEMORY_INIT, "--project-root", str(project_root))
    anchor_path = project_root / ANCHOR_PATH
    if anchor_path.exists():
        return anchor_path

    run_memory_script(
        MEMORY_NEW,
        "--memory-root",
        str(project_root / "memory"),
        "--layer",
        "core",
        "--type",
        "concept",
        "--title",
        ANCHOR_TITLE,
        "--source",
        ANCHOR_SOURCE,
        "--provenance-by",
        "agent",
        "--agent-name",
        "precision-hunter",
        "--session",
        session,
    )
    return anchor_path


def append_sections(path: Path, sections: list[tuple[str, list[str]]]) -> None:
    text = path.read_text(encoding="utf-8")
    frontmatter, body = parse_frontmatter(text)
    frontmatter["updated"] = now_timestamp()

    normalized_body = body.rstrip()
    for heading, lines in sections:
        normalized_body = ensure_section(normalized_body, heading, lines)

    path.write_text(render_frontmatter(frontmatter) + normalized_body + "\n", encoding="utf-8")


def parse_frontmatter(text: str) -> tuple[dict[str, object], str]:
    if not text.startswith("---\n"):
        raise SystemExit("memory entry is missing YAML frontmatter")
    end_index = text.find("\n---\n", 4)
    if end_index == -1:
        raise SystemExit("memory entry has unterminated YAML frontmatter")
    frontmatter = yaml.safe_load(text[4:end_index]) or {}
    if not isinstance(frontmatter, dict):
        raise SystemExit("memory entry frontmatter must be a mapping")
    return frontmatter, text[end_index + 5 :].lstrip("\n")


def render_frontmatter(frontmatter: dict[str, object]) -> str:
    return f"---\n{yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True).strip()}\n---\n\n"


def now_timestamp() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def ensure_section(body: str, heading: str, lines: list[str]) -> str:
    block = "\n".join([f"## {heading}", "", *lines]).rstrip()
    marker = f"## {heading}\n"
    if marker in body:
        start = body.index(marker)
        section_body_start = start + len(marker)
        next_heading = body.find("\n## ", section_body_start)
        if next_heading == -1:
            existing_section = body[start:].rstrip()
            updated_section = existing_section + "\n\n" + "\n".join(lines).rstrip()
            return body[:start] + updated_section
        existing_section = body[start:next_heading].rstrip()
        updated_section = existing_section + "\n\n" + "\n".join(lines).rstrip()
        return body[:start] + updated_section + body[next_heading:]
    if not body.strip():
        return block
    return body.rstrip() + "\n\n" + block


def write_pattern_entry(args: argparse.Namespace) -> Path:
    project_root = Path(args.project_root).resolve()
    ensure_anchor(project_root, args.session)
    result = run_memory_script(
        MEMORY_NEW,
        "--memory-root",
        str(project_root / "memory"),
        "--layer",
        "experience",
        "--type",
        "pattern",
        "--title",
        args.title,
        "--refs",
        ANCHOR_ID,
        "--provenance-by",
        "agent",
        "--agent-name",
        "precision-hunter",
        "--session",
        args.session,
        "--confidence",
        "high",
        "--evidence",
        args.evidence,
        "--tags",
        f"op:{args.op_name},symptom:{args.symptom_kind},fingerprint:{args.fingerprint}",
    )
    entry_path = Path(result.stdout.strip().splitlines()[-1])
    append_sections(
        entry_path,
        [
            ("Precision Hunter Context", [
                f"- Operator: `{args.op_name}`",
                f"- Symptom kind: `{args.symptom_kind}`",
                f"- Fingerprint: `{args.fingerprint}`",
                f"- Core anchor: `[[{ANCHOR_ID}]]`",
            ]),
            ("Root Cause", [f"- {args.root_cause}"]),
            ("Fix Summary", [f"- {args.fix_summary}"]),
        ],
    )
    run_memory_script(MEMORY_REBUILD_CATALOG, "--memory-root", str(project_root / "memory"))
    return entry_path


def append_counter_example(args: argparse.Namespace) -> Path:
    entry_path = Path(args.entry_path).resolve()
    if not entry_path.exists():
        raise SystemExit(f"entry path does not exist: {entry_path}")
    if "experience/patterns/" not in entry_path.as_posix():
        raise SystemExit("counter-examples can only be appended to experience pattern entries")

    append_sections(
        entry_path,
        [
            ("Counter Examples", [
                f"- Session: `{args.session}`",
                f"- Summary: {args.summary}",
                f"- Evidence: `{args.evidence}`",
            ])
        ],
    )
    run_memory_script(MEMORY_REBUILD_CATALOG, "--memory-root", str(entry_path.parents[2]))
    return entry_path


def write_open_question_entry(args: argparse.Namespace) -> Path:
    project_root = Path(args.project_root).resolve()
    ensure_anchor(project_root, args.session)
    result = run_memory_script(
        MEMORY_NEW,
        "--memory-root",
        str(project_root / "memory"),
        "--layer",
        "experience",
        "--type",
        "decision",
        "--title",
        args.title,
        "--refs",
        ANCHOR_ID,
        "--provenance-by",
        "agent",
        "--agent-name",
        "precision-hunter",
        "--session",
        args.session,
        "--confidence",
        "medium",
        "--evidence",
        args.evidence,
        "--tags",
        f"op:{args.op_name},symptom:{args.symptom_kind},fingerprint:{args.fingerprint},open-question",
    )
    entry_path = Path(result.stdout.strip().splitlines()[-1])
    append_sections(
        entry_path,
        [
            ("Precision Hunter Context", [
                f"- Operator: `{args.op_name}`",
                f"- Symptom kind: `{args.symptom_kind}`",
                f"- Fingerprint: `{args.fingerprint}`",
                f"- Core anchor: `[[{ANCHOR_ID}]]`",
            ]),
            ("Open Question", [f"- {args.title}"]),
            ("Next Step", ["- Revisit after collecting new evidence or a cleaner reproducer."]),
        ],
    )
    run_memory_script(MEMORY_REBUILD_CATALOG, "--memory-root", str(project_root / "memory"))
    return entry_path


def main() -> int:
    args = parse_args()
    if args.command == "write-pattern":
        print(write_pattern_entry(args))
        return 0
    if args.command == "append-counter-example":
        print(append_counter_example(args))
        return 0
    if args.command == "write-open-question":
        print(write_open_question_entry(args))
        return 0
    raise SystemExit(f"unsupported command: {args.command}")


if __name__ == "__main__":
    sys.exit(main())
