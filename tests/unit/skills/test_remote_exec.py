"""Documentation checks for the shared remote exec skill."""

from __future__ import annotations

from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_ROOT = REPO_ROOT / "skills" / "ascendc-remote-exec"


def parse_frontmatter(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), text
    end_index = text.find("\n---\n", 4)
    assert end_index != -1, text
    return yaml.safe_load(text[4:end_index]), text[end_index + 5 :].lstrip()


def test_remote_exec_skill_documents_direct_directory_contract() -> None:
    frontmatter, body = parse_frontmatter(SKILL_ROOT / "SKILL.md")
    lower = body.lower()

    assert frontmatter["name"] == "ascendc-remote-exec"
    assert "remote_ops.py" in body
    assert "direct-directory" in lower
    assert "build.sh" in body
    assert "scripts/gen_data.py" in body
    assert "scripts/verify_result.py" in body
    assert "build/<目录名>" in body or "build/<dir-name>" in lower
    assert "`direct_invoke_dir`" in body


def test_remote_exec_skill_no_longer_describes_legacy_or_relay_paths() -> None:
    _, body = parse_frontmatter(SKILL_ROOT / "SKILL.md")
    lower = body.lower()

    assert "legacy hc_pre path" not in lower
    assert "relay / tunnel / legacy wrapper" not in lower
    assert "legacy 参考" not in body
