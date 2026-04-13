"""CLI-first tests for the AscendC precision hunter skill scaffold."""

from __future__ import annotations

import json
import subprocess
import sys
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
    assert "planned workflow entry points" in body.lower()
    assert "later implementation tasks" in body.lower()
    assert "future" in body.lower()
    assert "scripts/state_cli.py" in body
    assert "scripts/workspace_helper.py" in body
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


def test_precision_hunter_recheck_rules_require_mandatory_case_set() -> None:
    text = (SKILL_ROOT / "references" / "recheck-rules.md").read_text(encoding="utf-8")

    assert "minimal failing case" in text
    assert "at least one unseen case" in text
    assert "regression subset" in text
    assert "confirmed_unblocked" in text
    assert "AIC error" in text
    assert "hang" in text
    assert "timeout" in text
    assert "no-output" in text
    assert "Numeric issues must use" in text
    assert "confirmed_fixed" in text
    assert "candidate_fixed" in text
    assert "Numeric issues must not be labeled `confirmed_unblocked`" in text


def test_precision_hunter_subagent_report_schema_requires_attempt_evidence() -> None:
    schema = json.loads((SKILL_ROOT / "assets" / "schemas" / "subagent_report.schema.json").read_text(encoding="utf-8"))
    attempt_schema = schema["properties"]["attempts"]["items"]

    assert attempt_schema["type"] == "object"
    assert attempt_schema["required"] == ["attempt_index", "summary", "diff_ref", "verdict"]
    assert attempt_schema["anyOf"] == [{"required": ["build_log_ref"]}, {"required": ["run_log_ref"]}]
    assert "build_log_ref" in attempt_schema["properties"]
    assert "run_log_ref" in attempt_schema["properties"]
    assert "diff_ref" in attempt_schema["properties"]
    assert attempt_schema["additionalProperties"] is False
    assert "changed_files" in attempt_schema["properties"]
    assert schema["required"] == ["hypothesis_id", "verdict", "attempts", "files_changed", "patch_summary"]


def test_precision_hunter_subagent_contract_matches_schema_evidence_rules() -> None:
    contract = (SKILL_ROOT / "references" / "subagent-contract.md").read_text(encoding="utf-8")
    schema = json.loads((SKILL_ROOT / "assets" / "schemas" / "subagent_report.schema.json").read_text(encoding="utf-8"))

    assert "build or run evidence" in contract
    assert "at least one of the two per attempt" in contract
    assert "build fails before execution" in contract
    assert "build succeeds and the run fails" in contract
    assert schema["properties"]["attempts"]["items"]["anyOf"] == [{"required": ["build_log_ref"]}, {"required": ["run_log_ref"]}]


STATE_CLI = SKILL_ROOT / "scripts" / "state_cli.py"
WORKSPACE_HELPER = SKILL_ROOT / "scripts" / "workspace_helper.py"
SNAPSHOT_DIFF = SKILL_ROOT / "scripts" / "snapshot_diff.py"


def run_state_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(STATE_CLI), *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def run_workspace_helper(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(WORKSPACE_HELPER), *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def run_snapshot_diff(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SNAPSHOT_DIFF), *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_state_cli_init_creates_default_session_state(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    result = run_state_cli(
        "init",
        "--state-path",
        str(state_path),
        "--op-name",
        "demo_op",
        "--symptom-kind",
        "aic_error",
    )

    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"

    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == "1"
    assert payload["session"]["op_name"] == "demo_op"
    assert payload["session"]["status"] == "running"
    assert payload["symptom_kind"] == "aic_error"
    assert payload["rounds"] == []
    assert payload["execution_limits"] == {
        "hypotheses_per_round": 3,
        "attempts_per_hypothesis": 3,
        "next_round_requires_new_evidence": True,
    }


def test_state_cli_init_rejects_invalid_symptom_kind(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    result = run_state_cli(
        "init",
        "--state-path",
        str(state_path),
        "--op-name",
        "demo_op",
        "--symptom-kind",
        "bogus_kind",
    )

    assert result.returncode != 0
    assert "invalid symptom_kind" in result.stderr
    assert not state_path.exists()


def test_state_cli_patch_merges_updates_without_losing_existing_fields(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    patch_path = tmp_path / "patch.json"

    init_result = run_state_cli(
        "init",
        "--state-path",
        str(state_path),
        "--op-name",
        "demo_op",
        "--symptom-kind",
        "numeric_mismatch",
    )
    assert init_result.returncode == 0, f"stdout:\n{init_result.stdout}\nstderr:\n{init_result.stderr}"

    patch_path.write_text(
        json.dumps(
            {
                "memory_hits_used": [{"card_id": "memory/demo", "confidence": 0.8}],
                "rounds": [{"id": 1, "hypotheses": [{"id": "H-1", "title": "tail drift"}]}],
            }
        ),
        encoding="utf-8",
    )

    result = run_state_cli("patch", "--state-path", str(state_path), "--patch-path", str(patch_path))
    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"

    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == "1"
    assert payload["session"]["op_name"] == "demo_op"
    assert payload["memory_hits_used"] == [{"card_id": "memory/demo", "confidence": 0.8}]
    assert payload["rounds"][0]["hypotheses"][0]["id"] == "H-1"


def test_state_cli_patch_rejects_schema_invalid_payload(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    patch_path = tmp_path / "patch.json"

    init_result = run_state_cli(
        "init",
        "--state-path",
        str(state_path),
        "--op-name",
        "demo_op",
        "--symptom-kind",
        "numeric_mismatch",
    )
    assert init_result.returncode == 0, f"stdout:\n{init_result.stdout}\nstderr:\n{init_result.stderr}"

    original = json.loads(state_path.read_text(encoding="utf-8"))
    patch_path.write_text(
        json.dumps({"memory_hits_used": [{"card_id": "memory/demo"}]}),
        encoding="utf-8",
    )

    result = run_state_cli("patch", "--state-path", str(state_path), "--patch-path", str(patch_path))
    assert result.returncode != 0
    assert "memory_hits_used[0] must include card_id and confidence" in result.stderr
    assert json.loads(state_path.read_text(encoding="utf-8")) == original


def test_state_cli_patch_rejects_out_of_range_execution_limits(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    patch_path = tmp_path / "patch.json"

    init_result = run_state_cli(
        "init",
        "--state-path",
        str(state_path),
        "--op-name",
        "demo_op",
        "--symptom-kind",
        "numeric_mismatch",
    )
    assert init_result.returncode == 0, f"stdout:\n{init_result.stdout}\nstderr:\n{init_result.stderr}"

    original = json.loads(state_path.read_text(encoding="utf-8"))
    patch_path.write_text(
        json.dumps({"execution_limits": {"hypotheses_per_round": 0, "attempts_per_hypothesis": 99}}),
        encoding="utf-8",
    )

    result = run_state_cli("patch", "--state-path", str(state_path), "--patch-path", str(patch_path))
    assert result.returncode != 0
    assert "execution_limits.hypotheses_per_round must be between 1 and 3" in result.stderr
    assert json.loads(state_path.read_text(encoding="utf-8")) == original


def test_state_cli_patch_appends_history_for_ledger_arrays(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    patch_path = tmp_path / "patch.json"

    init_result = run_state_cli(
        "init",
        "--state-path",
        str(state_path),
        "--op-name",
        "demo_op",
        "--symptom-kind",
        "mixed",
    )
    assert init_result.returncode == 0, f"stdout:\n{init_result.stdout}\nstderr:\n{init_result.stderr}"

    first_patch = {
        "memory_hits_used": [{"card_id": "memory/one", "confidence": 0.1}],
        "rounds": [{"id": 1, "hypotheses": [{"id": "H-1", "title": "first"}]}],
    }
    second_patch = {
        "memory_hits_used": [{"card_id": "memory/two", "confidence": 0.2}],
        "rounds": [{"id": 2, "hypotheses": [{"id": "H-2", "title": "second"}]}],
    }

    patch_path.write_text(json.dumps(first_patch), encoding="utf-8")
    first_result = run_state_cli("patch", "--state-path", str(state_path), "--patch-path", str(patch_path))
    assert first_result.returncode == 0, f"stdout:\n{first_result.stdout}\nstderr:\n{first_result.stderr}"

    patch_path.write_text(json.dumps(second_patch), encoding="utf-8")
    second_result = run_state_cli("patch", "--state-path", str(state_path), "--patch-path", str(patch_path))
    assert second_result.returncode == 0, f"stdout:\n{second_result.stdout}\nstderr:\n{second_result.stderr}"

    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert [item["card_id"] for item in payload["memory_hits_used"]] == ["memory/one", "memory/two"]
    assert [round_item["id"] for round_item in payload["rounds"]] == [1, 2]
    assert payload["rounds"][0]["hypotheses"][0]["id"] == "H-1"
    assert payload["rounds"][1]["hypotheses"][0]["id"] == "H-2"


def test_workspace_helper_prepare_copies_plain_workspace_and_emits_stable_manifest(tmp_path: Path) -> None:
    source_root = tmp_path / "source"
    workspace_root = tmp_path / "workspace"
    source_root.mkdir()
    (source_root / "src").mkdir()
    (source_root / "src" / "kernel.cpp").write_text("int main() { return 0; }\n", encoding="utf-8")
    (source_root / "notes.txt").write_text("precision hunter\n", encoding="utf-8")

    result = run_workspace_helper(
        "prepare",
        "--source-root",
        str(source_root),
        "--workspace-root",
        str(workspace_root),
        "--workspace-name",
        "R1H1",
    )

    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"

    manifest = json.loads(result.stdout)
    assert manifest == {
        "copy_mode": "copy",
        "source_root": str(source_root),
        "workspace_name": "R1H1",
        "workspace_root": str(workspace_root),
        "workspace_strategy": "copy",
        "workspace_type": "plain",
        "copied_file_count": 2,
        "snapshot_hash": manifest["snapshot_hash"],
    }
    assert len(manifest["snapshot_hash"]) == 64
    assert (workspace_root / "src" / "kernel.cpp").read_text(encoding="utf-8") == "int main() { return 0; }\n"
    assert (workspace_root / "notes.txt").read_text(encoding="utf-8") == "precision hunter\n"
    assert not (workspace_root / ".git").exists()


def test_snapshot_diff_capture_and_diff_on_plain_workspace(tmp_path: Path) -> None:
    workspace_root = tmp_path / "workspace"
    workspace_root.mkdir()
    (workspace_root / "alpha.txt").write_text("alpha\n", encoding="utf-8")
    (workspace_root / "beta.txt").write_text("beta\n", encoding="utf-8")

    baseline_path = tmp_path / "baseline.json"
    current_path = tmp_path / "current.json"

    capture_result = run_snapshot_diff(
        "capture",
        "--workspace-root",
        str(workspace_root),
        "--snapshot-path",
        str(baseline_path),
    )
    assert capture_result.returncode == 0, f"stdout:\n{capture_result.stdout}\nstderr:\n{capture_result.stderr}"

    baseline_text = baseline_path.read_text(encoding="utf-8")
    baseline = json.loads(baseline_text)
    assert baseline == json.loads(json.dumps(baseline, indent=2, sort_keys=True))
    assert baseline["workspace_root"] == str(workspace_root)
    assert baseline["workspace_type"] == "plain"

    (workspace_root / "beta.txt").write_text("beta updated\n", encoding="utf-8")
    (workspace_root / "gamma.txt").write_text("gamma\n", encoding="utf-8")
    (workspace_root / "alpha.txt").unlink()

    current_result = run_snapshot_diff(
        "capture",
        "--workspace-root",
        str(workspace_root),
        "--snapshot-path",
        str(current_path),
    )
    assert current_result.returncode == 0, f"stdout:\n{current_result.stdout}\nstderr:\n{current_result.stderr}"

    diff_result = run_snapshot_diff(
        "diff",
        "--baseline",
        str(baseline_path),
        "--current",
        str(current_path),
    )
    assert diff_result.returncode == 0, f"stdout:\n{diff_result.stdout}\nstderr:\n{diff_result.stderr}"

    diff_payload = json.loads(diff_result.stdout)
    assert diff_payload["baseline_hash"] == baseline["snapshot_hash"]
    assert diff_payload["current_hash"] == json.loads(current_path.read_text(encoding="utf-8"))["snapshot_hash"]
    assert diff_payload["added_paths"] == ["gamma.txt"]
    assert diff_payload["removed_paths"] == ["alpha.txt"]
    assert diff_payload["modified_paths"] == ["beta.txt"]
    assert diff_payload["workspace_type"] == "plain"
