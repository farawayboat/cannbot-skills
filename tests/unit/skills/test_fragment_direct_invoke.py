from __future__ import annotations

from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_ROOT = REPO_ROOT / "skills" / "ascendc-fragment-direct-invoke"


def parse_frontmatter(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), text
    end_index = text.find("\n---\n", 4)
    assert end_index != -1, text
    return yaml.safe_load(text[4:end_index]), text[end_index + 5 :].lstrip()


def test_fragment_direct_invoke_skill_metadata_and_links_exist() -> None:
    frontmatter, body = parse_frontmatter(SKILL_ROOT / "SKILL.md")
    assert frontmatter["name"] == "ascendc-fragment-direct-invoke"
    assert "fragment" in frontmatter["description"].lower()
    assert "direct invoke" in body.lower()
    assert "ascendc-remote-exec" in body
    assert "existing-fragment" in body
    assert "synthetic-fragment" in body
    assert "usage contract" in body.lower()
    assert "output contract" in body.lower()
    assert "generate_fragment_scaffold.py" in body
    assert "unit_manifest.json" in body
    assert "case_registry.json" in body


def test_fragment_direct_invoke_reference_and_template_files_exist() -> None:
    expected = [
        SKILL_ROOT / "references" / "workflow.md",
        SKILL_ROOT / "references" / "manifest-schema.md",
        SKILL_ROOT / "references" / "case-contract-note.md",
        SKILL_ROOT / "scripts" / "generate_fragment_scaffold.py",
        SKILL_ROOT / "assets" / "templates" / "CMakeLists.txt.j2",
        SKILL_ROOT / "assets" / "templates" / "build.sh.j2",
        SKILL_ROOT / "assets" / "templates" / "main.cpp.j2",
        SKILL_ROOT / "assets" / "templates" / "kernel.cpp.j2",
        SKILL_ROOT / "assets" / "templates" / "kernel.asc.j2",
        SKILL_ROOT / "assets" / "templates" / "data_utils.h.j2",
        SKILL_ROOT / "assets" / "templates" / "gen_data.py.j2",
        SKILL_ROOT / "assets" / "templates" / "verify_result.py.j2",
        SKILL_ROOT / "assets" / "templates" / "validation_report.md.j2",
        SKILL_ROOT / "assets" / "templates" / "unit_manifest.json.j2",
        SKILL_ROOT / "assets" / "templates" / "case_registry.json.j2",
        SKILL_ROOT / "assets" / "templates" / "cases" / "smoke.json.j2",
        SKILL_ROOT / "assets" / "templates" / "cases" / "target.json.j2",
    ]
    missing = [str(path.relative_to(REPO_ROOT)) for path in expected if not path.exists()]
    assert missing == []
