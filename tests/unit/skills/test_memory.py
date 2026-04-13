"""CLI-first tests for the Phase 1 memory skill."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_ROOT = REPO_ROOT / "skills" / "memory"
MEMORY_INIT = SKILL_ROOT / "scripts" / "memory_init.py"
MEMORY_NEW = SKILL_ROOT / "scripts" / "memory_new.py"
MEMORY_LINT = SKILL_ROOT / "scripts" / "memory_lint.py"
MEMORY_REBUILD = SKILL_ROOT / "scripts" / "memory_rebuild_catalog.py"


def run_cli(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def run_ok(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    result = run_cli(script, *args)
    message = f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert result.returncode == 0, message
    return result


def parse_frontmatter(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), text
    end_index = text.find("\n---\n", 4)
    marker_length = 5
    if end_index == -1:
        end_index = text.find("\n---", 4)
        marker_length = 4
    assert end_index != -1, text
    return yaml.safe_load(text[4:end_index]), text[end_index + marker_length :].lstrip()


def test_skill_metadata_uses_memory_name_and_paths() -> None:
    frontmatter, body = parse_frontmatter(SKILL_ROOT / "SKILL.md")

    assert frontmatter["name"] == "memory"
    assert "skills/memory/scripts/memory_init.py" in body
    assert "skills/memory-wiki/" not in body


def test_memory_init_uses_skill_config_memory_root(tmp_path: Path) -> None:
    config_path = SKILL_ROOT / "config.yaml"
    original = config_path.read_text(encoding="utf-8") if config_path.exists() else None
    config_path.write_text("paths:\n  memory_root: imported-memory\n", encoding="utf-8")
    try:
        result = run_ok(MEMORY_INIT, "--project-root", str(tmp_path))
        memory_root = tmp_path / "imported-memory"

        assert Path(result.stdout.strip()) == memory_root
        assert (memory_root / ".memory-version").exists()
    finally:
        if original is None:
            config_path.unlink(missing_ok=True)
        else:
            config_path.write_text(original, encoding="utf-8")


def create_core(memory_root: Path, *, title: str, note_type: str, source: str) -> Path:
    result = run_ok(
        MEMORY_NEW,
        "--memory-root",
        str(memory_root),
        "--layer",
        "core",
        "--type",
        note_type,
        "--title",
        title,
        "--source",
        source,
    )
    return Path(result.stdout.strip().splitlines()[-1])


def create_experience(
    memory_root: Path,
    *,
    title: str,
    note_type: str = "pitfall",
    refs: str,
    evidence: str,
) -> Path:
    result = run_ok(
        MEMORY_NEW,
        "--memory-root",
        str(memory_root),
        "--layer",
        "experience",
        "--type",
        note_type,
        "--title",
        title,
        "--refs",
        refs,
        "--evidence",
        evidence,
        "--provenance-by",
        "agent",
        "--agent-name",
        "compile-debugger",
        "--session",
        "sess_demo",
        "--confidence",
        "high",
    )
    return Path(result.stdout.strip().splitlines()[-1])


def seeded_memory_root(tmp_path: Path) -> Path:
    run_ok(MEMORY_INIT, "--project-root", str(tmp_path))
    memory_root = tmp_path / "memory"
    create_core(memory_root, title="DataCopy API spec", note_type="api", source="CANN API Ref")
    create_core(memory_root, title="Orphan concept", note_type="concept", source="Concept Spec")
    create_experience(
        memory_root,
        title="DataCopy alignment failure",
        refs="core/api/datacopy-api-spec",
        evidence="logs/compile.txt",
    )
    return memory_root


def test_memory_init_creates_fixed_taxonomy(tmp_path: Path) -> None:
    result = run_ok(MEMORY_INIT, "--project-root", str(tmp_path))
    memory_root = tmp_path / "memory"

    assert (memory_root / "CATALOG.md").exists()
    assert (memory_root / ".memory-version").exists()
    assert (memory_root / "core" / "api" / ".gitkeep").exists()
    assert (memory_root / "core" / "concepts" / ".gitkeep").exists()
    assert (memory_root / "experience" / "pitfalls" / ".gitkeep").exists()
    assert result.stdout == "" or "memory" in result.stdout.lower()

    rerun = run_ok(MEMORY_INIT, "--project-root", str(tmp_path))
    assert rerun.returncode == 0


def test_memory_new_creates_core_entry_and_updates_catalog(tmp_path: Path) -> None:
    run_ok(MEMORY_INIT, "--project-root", str(tmp_path))
    memory_root = tmp_path / "memory"

    result = run_ok(
        MEMORY_NEW,
        "--memory-root",
        str(memory_root),
        "--layer",
        "core",
        "--type",
        "api",
        "--title",
        "DataCopy API spec",
        "--source",
        "$ASCEND_HOME_PATH/include/datacopy.h",
        "--tags",
        "dma,copy",
    )
    created_path = Path(result.stdout.strip().splitlines()[-1])
    frontmatter, body = parse_frontmatter(created_path)

    assert created_path == memory_root / "core" / "api" / "datacopy-api-spec.md"
    assert frontmatter["id"] == "core/api/datacopy-api-spec"
    assert frontmatter["layer"] == "core"
    assert frontmatter["type"] == "api"
    assert frontmatter["source"] == "$ASCEND_HOME_PATH/include/datacopy.h"
    assert frontmatter["verified"] is True
    assert frontmatter["status"] == "active"
    assert frontmatter["tags"] == ["dma", "copy"]
    assert "## Why It Matters" in body
    assert "[[core/api/datacopy-api-spec]]" in (memory_root / "CATALOG.md").read_text(encoding="utf-8")


def test_memory_new_creates_experience_entry_with_core_refs(tmp_path: Path) -> None:
    run_ok(MEMORY_INIT, "--project-root", str(tmp_path))
    memory_root = tmp_path / "memory"
    create_core(memory_root, title="DataCopy API spec", note_type="api", source="CANN API Ref")

    created_path = create_experience(
        memory_root,
        title="DataCopy alignment failure",
        refs="core/api/datacopy-api-spec",
        evidence="logs/compile.txt,output/report.md",
    )
    frontmatter, body = parse_frontmatter(created_path)

    assert created_path.parent == memory_root / "experience" / "pitfalls"
    assert created_path.stem.endswith("datacopy-alignment-failure")
    assert frontmatter["layer"] == "experience"
    assert frontmatter["type"] == "pitfall"
    assert frontmatter["refs"] == ["[[core/api/datacopy-api-spec]]"]
    assert frontmatter["verified"] is False
    assert frontmatter["status"] == "active"
    assert frontmatter["confidence"] == "high"
    assert frontmatter["provenance"]["by"] == "agent"
    assert frontmatter["evidence"] == ["logs/compile.txt", "output/report.md"]
    assert "## Symptom" in body


def test_memory_new_rejects_experience_without_existing_core_ref(tmp_path: Path) -> None:
    run_ok(MEMORY_INIT, "--project-root", str(tmp_path))
    memory_root = tmp_path / "memory"

    result = run_cli(
        MEMORY_NEW,
        "--memory-root",
        str(memory_root),
        "--layer",
        "experience",
        "--type",
        "pitfall",
        "--title",
        "DataCopy alignment failure",
        "--refs",
        "core/api/missing-core",
        "--evidence",
        "logs/compile.txt",
        "--provenance-by",
        "agent",
        "--agent-name",
        "compile-debugger",
        "--session",
        "sess_demo",
        "--confidence",
        "high",
    )

    output = f"{result.stdout}\n{result.stderr}".lower()
    assert result.returncode != 0
    assert "core" in output
    assert "missing-core" in output


def test_memory_new_aborts_before_write_when_existing_tree_is_invalid(tmp_path: Path) -> None:
    run_ok(MEMORY_INIT, "--project-root", str(tmp_path))
    memory_root = tmp_path / "memory"
    broken = memory_root / "core" / "api" / "broken.md"
    broken.write_text("---\nid: broken\nlayer: core\n", encoding="utf-8")

    result = run_cli(
        MEMORY_NEW,
        "--memory-root",
        str(memory_root),
        "--layer",
        "core",
        "--type",
        "api",
        "--title",
        "DataCopy API spec",
        "--source",
        "CANN API Ref",
    )
    output = f"{result.stdout}\n{result.stderr}".lower()

    assert result.returncode != 0
    assert "invalid" in output or "frontmatter" in output
    assert not (memory_root / "core" / "api" / "datacopy-api-spec.md").exists()


def test_memory_lint_reports_invalid_refs_and_superseded_rules(tmp_path: Path) -> None:
    memory_root = seeded_memory_root(tmp_path)
    broken = memory_root / "experience" / "pitfalls" / "2026-04-11-bad-link.md"
    broken.write_text(
        """---
id: experience/pitfalls/2026-04-11-bad-link
layer: experience
type: pitfall
title: Broken note
created: 2026-04-11T14:33:18+08:00
updated: 2026-04-11T14:33:18+08:00
verified: false
status: superseded
refs:
  - "[[core/api/missing-core]]"
provenance:
  by: agent
  agent_name: compile-debugger
  session: sess_broken
confidence: high
evidence:
  - "logs/broken.txt"
---

Broken body with [[experience/pitfalls/missing-other]] link.
""",
        encoding="utf-8",
    )

    result = run_cli(MEMORY_LINT, "--memory-root", str(memory_root))
    output = f"{result.stdout}\n{result.stderr}"

    assert result.returncode == 1
    assert "superseded_by" in output
    assert "core/api/missing-core" in output
    assert "experience/pitfalls/missing-other" in output


def test_memory_lint_rejects_non_boolean_verified(tmp_path: Path) -> None:
    memory_root = seeded_memory_root(tmp_path)
    target = memory_root / "core" / "api" / "datacopy-api-spec.md"
    frontmatter, body = parse_frontmatter(target)
    frontmatter["verified"] = "yes"
    target.write_text(
        "---\n"
        + yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True).strip()
        + "\n---\n\n"
        + body,
        encoding="utf-8",
    )

    result = run_cli(MEMORY_LINT, "--memory-root", str(memory_root))
    output = f"{result.stdout}\n{result.stderr}".lower()

    assert result.returncode == 1
    assert "verified" in output
    assert "boolean" in output


def test_memory_lint_warns_for_unreferenced_core(tmp_path: Path) -> None:
    memory_root = seeded_memory_root(tmp_path)

    result = run_ok(MEMORY_LINT, "--memory-root", str(memory_root))
    output = f"{result.stdout}\n{result.stderr}".lower()

    assert "warning" in output
    assert "orphan-concept" in output


def test_memory_lint_counts_body_links_when_checking_core_references(tmp_path: Path) -> None:
    memory_root = seeded_memory_root(tmp_path)
    experience_path = next((memory_root / "experience" / "pitfalls").glob("*.md"))
    frontmatter, body = parse_frontmatter(experience_path)
    experience_path.write_text(
        "---\n"
        + yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True).strip()
        + "\n---\n\n"
        + body
        + "\nSee also [[core/concepts/orphan-concept]].\n",
        encoding="utf-8",
    )

    result = run_ok(MEMORY_LINT, "--memory-root", str(memory_root))
    output = f"{result.stdout}\n{result.stderr}".lower()

    assert "orphan-concept" not in output


def test_memory_rebuild_catalog_groups_by_layer_and_type(tmp_path: Path) -> None:
    memory_root = seeded_memory_root(tmp_path)

    run_ok(MEMORY_REBUILD, "--memory-root", str(memory_root))
    catalog = (memory_root / "CATALOG.md").read_text(encoding="utf-8")

    assert "# Memory Catalog" in catalog
    assert "## Core Knowledge" in catalog
    assert "### api" in catalog
    assert "### concept" in catalog
    assert "## Experience Memory" in catalog
    assert "### pitfall" in catalog
    assert "Recent additions (7d)" in catalog
    assert "[[core/api/datacopy-api-spec]]" in catalog
