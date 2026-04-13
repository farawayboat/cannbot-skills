"""Tests for the memory import scan/apply workflow."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_ROOT = REPO_ROOT / "skills" / "memory"
MEMORY_IMPORT = SKILL_ROOT / "scripts" / "memory_import.py"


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


def write_note(path: Path, frontmatter: dict, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\n"
        + yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True).strip()
        + "\n---\n\n"
        + body.strip()
        + "\n",
        encoding="utf-8",
    )


def write_comment_note(path: Path, metadata: dict[str, str], body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["<!--"]
    for key, value in metadata.items():
        lines.append(f"@{key}: {value}")
    lines.append("-->")
    path.write_text("\n".join(lines) + "\n" + body.strip() + "\n", encoding="utf-8")


def write_legacy_fixture(legacy_root: Path) -> None:
    write_note(
        legacy_root / "api" / "950-regbase" / "A1.md",
        {
            "type": "api",
            "platform": "950-regbase",
            "verified": True,
            "sdk_source": "$INCLUDE_DIR/basic_api/kernel_tpipe.h:158",
            "tags": ["api", "verified"],
            "related_apis": [],
            "note_id": "api_A1",
        },
        "# A1\n\n队列位置枚举（A1）。\n",
    )
    write_note(
        legacy_root / "pitfalls" / "950-regbase" / "pit_a1.md",
        {
            "type": "pitfall",
            "platform": "950-regbase",
            "verified": True,
            "tags": ["pitfall", "verified"],
            "related_apis": ["A1"],
            "note_id": "pit_a1",
        },
        "# P001: A1 Pitfall\n\n**来源**: `draft/950/regbase/pitfalls.md` §1\n",
    )
    write_note(
        legacy_root / "knowledge_cards" / "double_buffer.md",
        {
            "type": "knowledge_card",
            "platform": "910b-membase",
            "verified": True,
            "patterns": ["double_buffer"],
            "tags": ["double_buffer"],
            "related_apis": ["AllocTensor"],
            "note_id": "kc_double_buffer",
        },
        "# Double Buffer\n\n暂不自动导入。\n",
    )


def write_unresolved_pitfall_fixture(legacy_root: Path) -> None:
    write_note(
        legacy_root / "pitfalls" / "950-regbase" / "pit_unresolved.md",
        {
            "type": "pitfall",
            "platform": "950-regbase",
            "verified": True,
            "tags": ["pitfall"],
            "related_apis": ["MissingApi"],
            "note_id": "pit_unresolved",
        },
        "# Unresolved Pitfall\n\n**来源**: `draft/source.md` §2\n",
    )


def write_body_link_fixture(legacy_root: Path) -> None:
    write_note(
        legacy_root / "api" / "950-regbase" / "A1.md",
        {
            "type": "api",
            "platform": "950-regbase",
            "verified": True,
            "sdk_source": "$INCLUDE_DIR/basic_api/kernel_tpipe.h:158",
            "tags": ["api"],
            "related_apis": ["A2"],
            "note_id": "api_A1",
        },
        "# A1\n\nRelated: [[A2]] and [[kc_deferred_card]].\n",
    )
    write_note(
        legacy_root / "api" / "950-regbase" / "A2.md",
        {
            "type": "api",
            "platform": "950-regbase",
            "verified": True,
            "sdk_source": "$INCLUDE_DIR/basic_api/kernel_tpipe.h:200",
            "tags": ["api"],
            "related_apis": [],
            "note_id": "api_A2",
        },
        "# A2\n\nStable anchor.\n",
    )


def imported_memory_root(tmp_path: Path) -> Path:
    project_root = tmp_path / "project"
    legacy_root = project_root / "legacy"
    write_legacy_fixture(legacy_root)
    run_ok(
        MEMORY_IMPORT,
        "scan",
        "--project-root",
        str(project_root),
        "--legacy-notes-root",
        str(legacy_root),
        "--import-output-root",
        "output/memory-import",
        "--include-categories",
        "api,pitfalls",
    )
    run_ok(
        MEMORY_IMPORT,
        "apply",
        "--project-root",
        str(project_root),
        "--import-output-root",
        "output/memory-import",
    )
    return project_root / "memory"


def test_memory_import_scan_generates_manifest_and_reports(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    legacy_root = project_root / "legacy"
    write_legacy_fixture(legacy_root)

    result = run_cli(
        MEMORY_IMPORT,
        "scan",
        "--project-root",
        str(project_root),
        "--legacy-notes-root",
        str(legacy_root),
        "--import-output-root",
        "output/memory-import",
        "--include-categories",
        "api,api_reference,hardware,conventions,pitfalls",
    )

    out_root = project_root / "output" / "memory-import"
    manifest = json.loads((out_root / "import_manifest.json").read_text(encoding="utf-8"))
    unresolved = json.loads((out_root / "unresolved_refs.json").read_text(encoding="utf-8"))
    report = (out_root / "classification_report.md").read_text(encoding="utf-8")

    assert result.returncode == 0
    assert manifest["entries"]
    assert any(item["target"]["layer"] == "core" for item in manifest["entries"])
    assert any(item["target"]["type"] == "pitfall" for item in manifest["entries"])
    assert "knowledge_cards" in report
    assert unresolved["entries"] == []


def test_memory_import_scan_supports_html_comment_metadata_categories(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    legacy_root = project_root / "legacy"
    write_comment_note(
        legacy_root / "api_reference" / "950" / "api_reference_regbase.md",
        {
            "file": "api_reference.md",
            "topic": "api, kernel, regbase, ascend950",
            "platform": "ascend950",
        },
        "# ascend950 regbase Kernel API Reference\n\n本文件覆盖 regbase Kernel API。\n",
    )
    write_comment_note(
        legacy_root / "conventions" / "common" / "coding_conventions.md",
        {
            "file": "coding_conventions.md",
            "topic": "naming, style, convention",
            "platform": "common",
        },
        "# 通用编码规范\n\n供项目内部统一使用。\n",
    )

    run_ok(
        MEMORY_IMPORT,
        "scan",
        "--project-root",
        str(project_root),
        "--legacy-notes-root",
        str(legacy_root),
        "--import-output-root",
        "output/memory-import",
        "--include-categories",
        "api_reference,conventions",
    )

    manifest = json.loads(
        (project_root / "output" / "memory-import" / "import_manifest.json").read_text(encoding="utf-8")
    )
    entries = manifest["entries"]

    assert len(entries) == 2
    assert any(item["target"]["type"] == "api" for item in entries)
    assert any(item["target"]["type"] == "convention" for item in entries)
    assert all(item["import"] is True for item in entries)


def test_memory_import_scan_marks_pitfall_without_core_ref_unresolved(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    legacy_root = project_root / "legacy"
    write_unresolved_pitfall_fixture(legacy_root)

    run_ok(
        MEMORY_IMPORT,
        "scan",
        "--project-root",
        str(project_root),
        "--legacy-notes-root",
        str(legacy_root),
        "--import-output-root",
        "output/memory-import",
        "--include-categories",
        "pitfalls",
    )

    unresolved = json.loads(
        (project_root / "output" / "memory-import" / "unresolved_refs.json").read_text(encoding="utf-8")
    )
    assert unresolved["entries"][0]["reason"] == "missing_core_ref"


def test_memory_import_apply_creates_new_memory_tree_and_catalog(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    legacy_root = project_root / "legacy"
    write_legacy_fixture(legacy_root)
    run_ok(
        MEMORY_IMPORT,
        "scan",
        "--project-root",
        str(project_root),
        "--legacy-notes-root",
        str(legacy_root),
        "--import-output-root",
        "output/memory-import",
        "--include-categories",
        "api,pitfalls",
    )

    result = run_cli(
        MEMORY_IMPORT,
        "apply",
        "--project-root",
        str(project_root),
        "--import-output-root",
        "output/memory-import",
    )

    memory_root = project_root / "memory"
    assert result.returncode == 0
    assert (memory_root / "CATALOG.md").exists()
    assert next((memory_root / "core" / "api").glob("*.md"))
    assert next((memory_root / "experience" / "pitfalls").glob("*.md"))


def test_memory_import_apply_fails_if_memory_root_already_exists(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    memory_root = project_root / "memory"
    memory_root.mkdir(parents=True)
    (memory_root / "keep.txt").write_text("existing", encoding="utf-8")
    output_root = project_root / "output" / "memory-import"
    output_root.mkdir(parents=True)
    (output_root / "import_manifest.json").write_text('{"entries": []}', encoding="utf-8")

    result = run_cli(
        MEMORY_IMPORT,
        "apply",
        "--project-root",
        str(project_root),
        "--import-output-root",
        "output/memory-import",
    )
    assert result.returncode != 0
    assert "already exists" in (result.stdout + result.stderr).lower()


def test_memory_import_apply_marks_imported_entries_unverified(tmp_path: Path) -> None:
    memory_root = imported_memory_root(tmp_path)
    api_note = next((memory_root / "core" / "api").glob("*.md"))
    pitfall_note = next((memory_root / "experience" / "pitfalls").glob("*.md"))
    api_frontmatter, _ = parse_frontmatter(api_note)
    pitfall_frontmatter, _ = parse_frontmatter(pitfall_note)

    assert api_frontmatter["verified"] is False
    assert api_frontmatter["status"] == "draft"
    assert api_frontmatter["provenance"]["by"] == "imported"
    assert api_frontmatter["provenance"]["legacy_note_id"] == "api_A1"
    assert api_frontmatter["provenance"]["legacy_path"] == "api/950-regbase/A1.md"
    assert api_frontmatter["provenance"]["legacy_platform"] == "950-regbase"
    assert api_frontmatter["provenance"]["imported_at"]
    assert pitfall_frontmatter["verified"] is False
    assert pitfall_frontmatter["status"] == "active"
    assert pitfall_frontmatter["refs"]


def test_memory_import_apply_rewrites_legacy_wikilinks(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    legacy_root = project_root / "legacy"
    write_body_link_fixture(legacy_root)

    run_ok(
        MEMORY_IMPORT,
        "scan",
        "--project-root",
        str(project_root),
        "--legacy-notes-root",
        str(legacy_root),
        "--import-output-root",
        "output/memory-import",
        "--include-categories",
        "api",
    )
    run_ok(
        MEMORY_IMPORT,
        "apply",
        "--project-root",
        str(project_root),
        "--import-output-root",
        "output/memory-import",
    )

    imported_notes = {
        parse_frontmatter(path)[0]["title"]: parse_frontmatter(path)[1]
        for path in (project_root / "memory" / "core" / "api").glob("*.md")
    }
    a1_body = imported_notes["A1"]

    assert "[[core/api/950-regbase-a2]]" in a1_body
    assert "[[kc_deferred_card]]" not in a1_body
    assert "`kc_deferred_card`" in a1_body


def test_memory_import_apply_rejects_manifest_path_escape(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    output_root = project_root / "output" / "memory-import"
    output_root.mkdir(parents=True)
    manifest = {
        "entries": [
            {
                "import": True,
                "target": {
                    "layer": "core",
                    "type": "api",
                    "path": "../escape.md",
                    "id": "core/api/escape",
                },
                "frontmatter": {
                    "id": "core/api/escape",
                    "layer": "core",
                    "type": "api",
                    "title": "Escape",
                    "created": "2026-04-11T00:00:00+08:00",
                    "updated": "2026-04-11T00:00:00+08:00",
                    "verified": False,
                    "status": "draft",
                    "source": "legacy:api/escape.md",
                    "provenance": {"by": "imported", "legacy_path": "api/escape.md", "imported_at": "2026-04-11T00:00:00+08:00"},
                },
                "body": "# Escape\n",
            }
        ]
    }
    (output_root / "import_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

    result = run_cli(
        MEMORY_IMPORT,
        "apply",
        "--project-root",
        str(project_root),
        "--import-output-root",
        "output/memory-import",
    )

    assert result.returncode != 0
    assert "target.path" in (result.stdout + result.stderr)
    assert not (project_root / "escape.md").exists()


def test_memory_import_supports_frontmatter_values_with_triple_dash(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    legacy_root = project_root / "legacy"
    write_note(
        legacy_root / "api" / "950-regbase" / "A1.md",
        {
            "type": "api",
            "platform": "950-regbase",
            "verified": True,
            "sdk_source": "$INCLUDE_DIR/basic---api/kernel_tpipe.h:158",
            "tags": ["api"],
            "related_apis": [],
            "note_id": "api_A1",
        },
        "# A1\n\nStable anchor.\n",
    )

    run_ok(
        MEMORY_IMPORT,
        "scan",
        "--project-root",
        str(project_root),
        "--legacy-notes-root",
        str(legacy_root),
        "--import-output-root",
        "output/memory-import",
        "--include-categories",
        "api",
    )
    run_ok(
        MEMORY_IMPORT,
        "apply",
        "--project-root",
        str(project_root),
        "--import-output-root",
        "output/memory-import",
    )

    api_note = next((project_root / "memory" / "core" / "api").glob("*.md"))
    api_frontmatter, _ = parse_frontmatter(api_note)

    assert api_frontmatter["source"] == "$INCLUDE_DIR/basic---api/kernel_tpipe.h:158"
