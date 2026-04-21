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
    assert "## Input Model" in body
    assert "output contract" in body.lower()
    assert "## Integration" in body
    assert "generate_fragment_scaffold.py" in body
    assert "unit_manifest.json" in body
    assert "case_registry.json" in body
    assert "data_utils.h" in body
    assert "input/" in body
    assert "output/" in body
    assert "validation_report.md" in body


def test_fragment_direct_invoke_reference_files_exist() -> None:
    expected = [
        SKILL_ROOT / "references" / "workflow.md",
        SKILL_ROOT / "references" / "manifest-schema.md",
        SKILL_ROOT / "references" / "case-contract-note.md",
    ]
    missing = [str(path.relative_to(REPO_ROOT)) for path in expected if not path.exists()]
    assert missing == []
