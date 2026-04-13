"""CLI-first tests for the AscendC precision hunter skill scaffold."""

from __future__ import annotations

import json
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_ROOT = REPO_ROOT / "skills" / "ascendc-precision-hunter"


def parse_frontmatter(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), text
    end_index = text.find("\n---\n", 4)
    assert end_index != -1, text
    return yaml.safe_load(text[4:end_index]), text[end_index + 5 :].lstrip()


def test_precision_hunter_skill_metadata_and_links_exist() -> None:
    frontmatter, body = parse_frontmatter(SKILL_ROOT / "SKILL.md")

    assert frontmatter["name"] == "ascendc-precision-hunter"
    assert "AIC error" in frontmatter["description"]
    assert "DumpTensor" in body
    assert "GetValue/SetValue" in body
    assert "scripts/state_cli.py" in body
    assert "references/observation-playbook.md" in body


def test_precision_hunter_reference_and_asset_files_exist() -> None:
    expected = [
        SKILL_ROOT / "references" / "workflow.md",
        SKILL_ROOT / "references" / "subagent-contract.md",
        SKILL_ROOT / "references" / "recheck-rules.md",
        SKILL_ROOT / "references" / "memory-schema.md",
        SKILL_ROOT / "references" / "hypothesis-catalog.md",
        SKILL_ROOT / "references" / "observation-playbook.md",
        SKILL_ROOT / "references" / "escalation-protocol.md",
        SKILL_ROOT / "assets" / "schemas" / "state.schema.json",
        SKILL_ROOT / "assets" / "schemas" / "hypothesis.schema.json",
        SKILL_ROOT / "assets" / "schemas" / "subagent_report.schema.json",
        SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2",
        SKILL_ROOT / "assets" / "templates" / "session_report.md.j2",
    ]
    missing = [str(path.relative_to(REPO_ROOT)) for path in expected if not path.exists()]
    assert missing == []


def test_precision_hunter_state_schema_declares_required_fields() -> None:
    schema = json.loads((SKILL_ROOT / "assets" / "schemas" / "state.schema.json").read_text(encoding="utf-8"))

    assert schema["type"] == "object"
    assert "symptom_kind" in schema["properties"]
    assert "execution_limits" in schema["properties"]
    assert "session" in schema["required"]
    assert "symptom_kind" in schema["required"]
    assert "execution_limits" in schema["required"]
