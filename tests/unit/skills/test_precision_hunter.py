"""CLI-first tests for the AscendC precision hunter skill scaffold."""

from __future__ import annotations

import json
import re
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
    body_lower = body.lower()

    assert frontmatter["name"] == "ascendc-precision-hunter"
    assert "AIC error" in frontmatter["description"]
    assert "rigid workflow" in body_lower
    assert "`multi-agent mode`" in body
    assert "`single-agent mode`" not in body
    assert "`preflight blocked`" in body
    assert "`full mode`" not in body
    assert "`degraded mode`" not in body
    assert "symptom-specific scout" in body
    assert "reclassify before building hypotheses" in body
    assert "scripts/state_cli.py" in body
    assert "scripts/workspace_helper.py" in body
    assert "scripts/memory_bridge.py" in body
    assert "scripts/closeout_lint.py" in body
    assert "references/runtime-modes.md" in body
    assert "references/observation-note.md" in body
    assert "references/aic-error-note.md" in body
    assert "references/hang-timeout-note.md" in body
    assert "references/all-zero-output-note.md" in body
    assert "references/numeric-mismatch-note.md" in body
    assert "references/vf-boundary-tail-mismatch-note.md" in body
    assert "references/experience-capture-note.md" in body
    assert "ascendc-remote-exec" in body
    assert "references/observation-playbook.md" not in body
    assert "runtime dependency is only `memory`" not in body_lower


def test_precision_hunter_reference_and_asset_files_exist() -> None:
    expected = [
        SKILL_ROOT / "references" / "workflow.md",
        SKILL_ROOT / "references" / "runtime-modes.md",
        SKILL_ROOT / "references" / "subagent-contract.md",
        SKILL_ROOT / "references" / "recheck-rules.md",
        SKILL_ROOT / "references" / "memory-schema.md",
        SKILL_ROOT / "references" / "escalation-protocol.md",
        SKILL_ROOT / "references" / "hypothesis-catalog.md",
        SKILL_ROOT / "references" / "observation-note.md",
        SKILL_ROOT / "references" / "aic-error-note.md",
        SKILL_ROOT / "references" / "hang-timeout-note.md",
        SKILL_ROOT / "references" / "all-zero-output-note.md",
        SKILL_ROOT / "references" / "numeric-mismatch-note.md",
        SKILL_ROOT / "references" / "vf-boundary-tail-mismatch-note.md",
        SKILL_ROOT / "references" / "experience-capture-note.md",
        SKILL_ROOT / "assets" / "schemas" / "state.schema.json",
        SKILL_ROOT / "assets" / "schemas" / "hypothesis.schema.json",
        SKILL_ROOT / "assets" / "schemas" / "subagent_report.schema.json",
        SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2",
        SKILL_ROOT / "assets" / "templates" / "session_report.md.j2",
        SKILL_ROOT / "scripts" / "closeout_lint.py",
    ]
    missing = [str(path.relative_to(REPO_ROOT)) for path in expected if not path.exists()]
    assert missing == []
    assert not (SKILL_ROOT / "references" / "observation-playbook.md").exists()


def test_precision_hunter_state_schema_declares_required_fields() -> None:
    schema = json.loads((SKILL_ROOT / "assets" / "schemas" / "state.schema.json").read_text(encoding="utf-8"))

    assert schema["type"] == "object"
    assert "mode" in schema["properties"]
    assert schema["properties"]["mode"]["enum"] == ["multi-agent"]
    assert "symptom_kind" in schema["properties"]
    assert "execution_limits" in schema["properties"]
    assert "session" in schema["required"]
    assert "mode" in schema["required"]
    assert "symptom_kind" in schema["required"]
    assert "execution_limits" in schema["required"]


def test_state_schema_tracks_round_state_machine_fields() -> None:
    schema = json.loads((SKILL_ROOT / "assets" / "schemas" / "state.schema.json").read_text(encoding="utf-8"))
    round_schema = schema["properties"]["rounds"]["items"]
    execution_limits = schema["properties"]["execution_limits"]

    assert round_schema["type"] == "object"
    assert round_schema["additionalProperties"] is True
    assert round_schema["properties"]["round_index"]["type"] == "integer"
    assert round_schema["properties"]["active_symptom_kind"]["type"] == "string"
    assert round_schema["properties"]["initial_symptom_kind"]["type"] == "string"
    assert round_schema["properties"]["round_goal"]["type"] == "string"
    assert round_schema["properties"]["scout_burst"]["type"] == "object"
    assert "summary" in round_schema["properties"]["scout_burst"]["required"]
    assert round_schema["properties"]["reclassification_history"]["type"] == "array"
    assert round_schema["properties"]["hypothesis_set"]["type"] == "array"
    assert round_schema["properties"]["wave1_result"]["type"] == "string"
    assert round_schema["properties"]["wave2_result"]["type"] == "string"
    assert round_schema["properties"]["round_outcome"]["type"] == "string"
    assert round_schema["properties"]["next_round_action"]["type"] == "string"
    assert execution_limits["properties"]["hypotheses_per_round"]["maximum"] == 5
    assert execution_limits["properties"]["attempts_per_hypothesis"]["maximum"] == 3
    assert execution_limits["properties"]["scouts_per_round"]["maximum"] == 5
    assert execution_limits["properties"]["initial_vanguards_per_hypothesis"]["maximum"] == 4
    assert execution_limits["properties"]["max_vanguards_per_hypothesis"]["maximum"] == 4
    assert set(execution_limits["required"]) == {
        "hypotheses_per_round",
        "attempts_per_hypothesis",
        "scouts_per_round",
        "initial_vanguards_per_hypothesis",
        "max_vanguards_per_hypothesis",
        "next_round_requires_new_evidence",
    }


def test_state_schema_tracks_decomposition_strategy_fields() -> None:
    schema = json.loads((SKILL_ROOT / "assets" / "schemas" / "state.schema.json").read_text(encoding="utf-8"))

    assert "strategy" in schema["properties"]
    assert "target_case" in schema["properties"]
    assert "decomposition_coverage" in schema["properties"]
    assert schema["properties"]["strategy"]["enum"] == ["whole-op", "decomposition-first"]
    assert schema["properties"]["decomposition_coverage"]["items"]["properties"]["unit_kind"]["type"] == "string"
    assert schema["then"]["properties"]["target_case"]["required"] == ["case_id"]


def test_state_cli_init_expands_execution_limits_for_scouts_and_vanguards(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"

    result = run_state_cli(
        "init",
        "--state-path",
        str(state_path),
        "--op-name",
        "demo_op",
        "--symptom-kind",
        "mixed",
    )

    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"

    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert payload["mode"] == "multi-agent"
    assert payload["execution_limits"] == {
        "hypotheses_per_round": 5,
        "attempts_per_hypothesis": 3,
        "scouts_per_round": 5,
        "initial_vanguards_per_hypothesis": 2,
        "max_vanguards_per_hypothesis": 4,
        "next_round_requires_new_evidence": True,
    }

    patch_path = tmp_path / "patch.json"
    for field, value, expected_error in (
        ("scouts_per_round", 0, "execution_limits.scouts_per_round must be between 1 and 5"),
        (
            "initial_vanguards_per_hypothesis",
            0,
            "execution_limits.initial_vanguards_per_hypothesis must be between 1 and 4",
        ),
        ("max_vanguards_per_hypothesis", 5, "execution_limits.max_vanguards_per_hypothesis must be between 1 and 4"),
    ):
        patch_path.write_text(json.dumps({"execution_limits": {field: value}}), encoding="utf-8")
        result = run_state_cli("patch", "--state-path", str(state_path), "--patch-path", str(patch_path))
        assert result.returncode != 0
        assert expected_error in result.stderr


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
    expected_verdicts = ["confirmed_fixed", "confirmed_unblocked", "candidate_fixed", "inconclusive", "refuted"]

    assert attempt_schema["type"] == "object"
    assert set(attempt_schema["required"]) == {"attempt_index", "summary", "diff_ref", "verdict"}
    assert attempt_schema["anyOf"] == [{"required": ["build_log_ref"]}, {"required": ["run_log_ref"]}]
    assert "build_log_ref" in attempt_schema["properties"]
    assert "run_log_ref" in attempt_schema["properties"]
    assert "diff_ref" in attempt_schema["properties"]
    assert schema["properties"]["verdict"]["enum"] == expected_verdicts
    assert attempt_schema["properties"]["verdict"]["enum"] == expected_verdicts
    assert attempt_schema["additionalProperties"] is False
    assert "changed_files" in attempt_schema["properties"]
    assert set(schema["required"]) == {
        "hypothesis_id",
        "agent_role",
        "round_index",
        "verdict",
        "attempts",
        "files_changed",
        "patch_summary",
    }
    assert "agent_role" in schema["properties"]
    assert "round_index" in schema["properties"]
    assert "attempt_verify_result" in schema["properties"]
    assert "round_recommendation" in schema["properties"]


def test_precision_hunter_subagent_contract_matches_schema_evidence_rules() -> None:
    contract = (SKILL_ROOT / "references" / "subagent-contract.md").read_text(encoding="utf-8")
    schema = json.loads((SKILL_ROOT / "assets" / "schemas" / "subagent_report.schema.json").read_text(encoding="utf-8"))

    assert "at least one of `build_log_ref` or `run_log_ref`" in contract
    assert "build fails before execution" in contract
    assert "build succeeds and the run fails" in contract
    assert schema["properties"]["attempts"]["items"]["anyOf"] == [{"required": ["build_log_ref"]}, {"required": ["run_log_ref"]}]


def test_precision_hunter_documents_memory_read_before_hypothesis_build() -> None:
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    memory_schema = (SKILL_ROOT / "references" / "memory-schema.md").read_text(encoding="utf-8")

    assert "Read relevant memory" in workflow
    assert "Build `3-5` mutually distinct hypotheses" in workflow
    assert workflow.index("Read relevant memory") < workflow.index("Build `3-5` mutually distinct hypotheses")
    assert "Grep memory/" in memory_schema
    assert "memory/CATALOG.md" in memory_schema
    assert "memory_hits_used" in memory_schema
    assert "master agent" in memory_schema.lower()


def test_precision_hunter_runtime_gate_routes_remote_execution_through_remote_exec() -> None:
    body = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    runtime_modes = (SKILL_ROOT / "references" / "runtime-modes.md").read_text(encoding="utf-8")

    assert "ascendc-remote-exec" in body
    assert "remote skill" in body.lower()
    assert "probe / prepare(sync) / run(build+execute+verify) / collect / cycle" in body
    assert "missing remote skill / remote execution path" in workflow.lower() or "remote skill" in workflow.lower()
    assert "probe / prepare / run / collect" in workflow
    assert "ascendc-remote-exec" in workflow
    assert "remote execution path" in runtime_modes.lower() or "remote skill" in runtime_modes.lower()


def test_numeric_mismatch_note_stays_generic_and_routes_vf_boundary_cases() -> None:
    numeric = (SKILL_ROOT / "references" / "numeric-mismatch-note.md").read_text(encoding="utf-8")

    assert "vf-boundary-tail-mismatch-note.md" in numeric
    assert "VF" in numeric
    assert "boundary-shaped" in numeric
    assert "lane-sensitive" in numeric
    assert "UpdateMask<T>(sreg)" not in numeric
    assert "float` 直 `DataCopy`" not in numeric


def test_precision_hunter_all_zero_note_covers_taxonomy_and_examples() -> None:
    text = (SKILL_ROOT / "references" / "all-zero-output-note.md").read_text(encoding="utf-8")
    lower = text.lower()

    assert "all-zero output" in lower
    assert "input not given" in lower
    assert "intermediate dataflow disconnected" in lower
    assert "final output write/copy-out path" in lower
    assert "kernel never really started" in lower
    assert "tiling error causes effective loop count to be zero" in lower
    assert "default localization order" in lower
    assert "PRINTF" in text
    assert "DumpTensor" in text
    assert "DumpTensor(" in text
    assert not re.search(r'DumpTensor\([^)]*"[^"]+"', text, flags=re.S)
    assert "SetGlobalBuffer" in text
    assert "ReinterpretCast<uint32_t>()" in text
    assert "GetValue" in text
    assert "SetValue" in text
    assert "PipeBarrier<PIPE_MTE2>()" in text
    assert "__dbg.SetValue(" in text
    assert "__ubDbg.GetValue(" in text
    assert "reinterpret_cast<__gm__ uint32_t*>" in text


def test_precision_hunter_requires_symptom_scout_before_multi_agent_dispatch() -> None:
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    runtime_modes = (SKILL_ROOT / "references" / "runtime-modes.md").read_text(encoding="utf-8")
    catalog = (SKILL_ROOT / "references" / "hypothesis-catalog.md").read_text(encoding="utf-8")
    workflow_lower = workflow.lower()
    runtime_modes_lower = runtime_modes.lower()
    catalog_lower = catalog.lower()

    assert "scout" in workflow_lower
    assert "build" in workflow_lower
    assert "scout burst" in workflow_lower
    assert workflow_lower.index("scout burst") < workflow_lower.index("build 3-5")
    assert "reclassify" in workflow_lower
    assert "return to step 3" in workflow_lower
    assert "scout" in runtime_modes_lower
    assert "attempt + verify" in runtime_modes_lower
    assert "preflight blocked" in runtime_modes_lower
    assert "scout" in catalog_lower
    assert "reclassify" in catalog_lower
    assert "hypotheses" in catalog_lower


def test_precision_hunter_round_state_machine_and_two_wave_pursuit() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    runtime_modes = (SKILL_ROOT / "references" / "runtime-modes.md").read_text(encoding="utf-8")
    subagent_contract = (SKILL_ROOT / "references" / "subagent-contract.md").read_text(encoding="utf-8")
    hypothesis_catalog = (SKILL_ROOT / "references" / "hypothesis-catalog.md").read_text(encoding="utf-8")
    skill_lower = skill.lower()
    workflow_lower = workflow.lower()
    runtime_modes_lower = runtime_modes.lower()
    subagent_contract_lower = subagent_contract.lower()
    hypothesis_catalog_lower = hypothesis_catalog.lower()

    assert "scout" in skill_lower
    assert "hypotheses" in skill_lower
    assert "scout burst" in skill_lower
    assert "build 3-5" in workflow_lower
    assert workflow_lower.index("scout burst") < workflow_lower.index("build 3-5")
    assert "reclassify" in skill_lower
    assert "attempt + verify" in skill_lower
    assert "two-wave" in skill_lower
    assert "3-5" in workflow_lower
    assert "scout burst" in workflow_lower
    assert "attempt + verify" in workflow_lower
    assert "reclassify" in workflow_lower
    assert "two-wave" in workflow_lower
    assert "3-5" in runtime_modes_lower
    assert "attempt + verify" in runtime_modes_lower
    assert "preflight blocked" in runtime_modes_lower
    assert "attempt + verify" in subagent_contract_lower
    assert "scout" in subagent_contract_lower
    assert "3-5" in hypothesis_catalog_lower
    assert "scout" in hypothesis_catalog_lower
    assert "reclassify" in hypothesis_catalog_lower


def test_precision_hunter_wording_uses_current_multi_agent_terms() -> None:
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    subagent_contract = (SKILL_ROOT / "references" / "subagent-contract.md").read_text(encoding="utf-8")

    assert "If step 8 below never happens" not in workflow
    assert "one completed symptom-specific `Scout Burst` observation before dispatch" in workflow
    assert "## Hunter Execution Requirement" in subagent_contract
    assert "## Full Mode Requirement" not in subagent_contract


def test_precision_hunter_docs_require_skill_source_disclosure() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")

    assert "runtime skill source" in skill
    assert "canonical skill source" in skill
    assert "drift status" in skill
    assert "`in-sync`" in skill
    assert "`drifted-but-compatible`" in skill
    assert "`drifted-risky`" in skill
    assert "`not-applicable`" in skill
    assert "## Skill Source Check" in workflow
    assert "`in-sync`" in workflow
    assert "`drifted-but-compatible`" in workflow
    assert "`drifted-risky`" in workflow
    assert "`not-applicable`" in workflow
    assert workflow.index("## Skill Source Check") < workflow.index("## Preflight Gate")


def test_precision_hunter_docs_default_hunter_subagent_support_and_runtime_glue() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    contract = (SKILL_ROOT / "references" / "subagent-contract.md").read_text(encoding="utf-8")

    assert "scripts/render_subagent_prompt.py" in skill
    assert "scripts/report_merge.py" in skill
    assert "scripts/render_subagent_prompt.py" in workflow
    assert "scripts/report_merge.py" in workflow
    assert "## Subagent Contract Check" not in workflow
    assert "contract-compatible adapter" in contract
    assert "hypothesis payload" in contract
    assert "report path" in contract
    assert "maximum of three attempts" in contract
    assert "cannot be treated as an official hunter subagent" in contract


def test_precision_hunter_requires_autonomous_attempt_verify_and_next_round_closure() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    runtime_modes = (SKILL_ROOT / "references" / "runtime-modes.md").read_text(encoding="utf-8")

    assert "high-confidence hypothesis must automatically advance to `attempt + verify`" in skill
    assert "execution-path ambiguity must be resolved locally before asking the user" in skill
    assert "discoverable default execution path" in workflow
    assert "verification fails or the symptom shifts" in workflow
    assert "start the next round with the new evidence" in workflow
    assert "execution-path ambiguity alone does not justify waiting for the user" in runtime_modes
    assert "`preflight blocked`" in runtime_modes


def test_precision_hunter_docs_define_decomposition_first_strategy() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    catalog = (SKILL_ROOT / "references" / "hypothesis-catalog.md").read_text(encoding="utf-8")
    numeric = (SKILL_ROOT / "references" / "numeric-mismatch-note.md").read_text(encoding="utf-8")
    decomp = (SKILL_ROOT / "references" / "decomposition-first-note.md").read_text(encoding="utf-8")

    assert "decomposition-first precision hunt" in skill.lower()
    assert "decomposition-first precision hunt" in workflow.lower()
    assert "decomposition-first precision hunt" in catalog.lower()
    assert "Decomposition Gate" in workflow
    assert "Assembly Readiness Gate" in workflow
    assert "first failing unit" in numeric.lower()
    assert "Target Case Propagation" in decomp
    assert "unit graph" in decomp.lower()
    assert "decomposition_coverage" in decomp


def test_precision_hunter_routes_direct_invoke_bootstrap_to_fragment_skill() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    decomp = (SKILL_ROOT / "references" / "decomposition-first-note.md").read_text(encoding="utf-8")

    assert "ascendc-fragment-direct-invoke" in skill
    assert "ascendc-fragment-direct-invoke" in workflow
    assert "ascendc-fragment-direct-invoke" in decomp


def test_precision_hunter_docs_define_root_cause_overlay_framework() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    catalog = (SKILL_ROOT / "references" / "hypothesis-catalog.md").read_text(encoding="utf-8")
    overlay = (SKILL_ROOT / "references" / "addressing-offset-note.md").read_text(encoding="utf-8")

    assert "root-cause overlay" in skill.lower()
    assert "overlay trigger check" in workflow.lower()
    assert "cross-cutting root-cause overlays" in catalog.lower()
    assert "ADDR-1" in overlay
    assert "addressing-offset overlay" in overlay


def test_precision_hunter_symptom_notes_hook_addressing_overlay() -> None:
    numeric = (SKILL_ROOT / "references" / "numeric-mismatch-note.md").read_text(encoding="utf-8")
    all_zero = (SKILL_ROOT / "references" / "all-zero-output-note.md").read_text(encoding="utf-8")
    aic = (SKILL_ROOT / "references" / "aic-error-note.md").read_text(encoding="utf-8")

    assert "addressing-offset overlay" in numeric
    assert "boundary" in numeric.lower()
    assert "addressing-offset overlay" in all_zero
    assert "partial-zero" in all_zero.lower()
    assert "addressing-offset overlay" in aic
    assert "tail" in aic.lower() or "boundary" in aic.lower()


def test_precision_hunter_catalog_lists_addr_templates() -> None:
    catalog = (SKILL_ROOT / "references" / "hypothesis-catalog.md").read_text(encoding="utf-8")

    assert "ADDR-1" in catalog
    assert "ADDR-2" in catalog
    assert "ADDR-3" in catalog
    assert "ADDR-4" in catalog
    assert "ADDR-5" in catalog
    assert "ADDR-6" in catalog


def test_precision_hunter_scenario_notes_define_entry_and_reclassification_rules() -> None:
    aic = (SKILL_ROOT / "references" / "aic-error-note.md").read_text(encoding="utf-8")
    hang = (SKILL_ROOT / "references" / "hang-timeout-note.md").read_text(encoding="utf-8")
    all_zero = (SKILL_ROOT / "references" / "all-zero-output-note.md").read_text(encoding="utf-8")
    numeric = (SKILL_ROOT / "references" / "numeric-mismatch-note.md").read_text(encoding="utf-8")

    for text in (aic, hang, all_zero, numeric):
        assert "## Pre-Dispatch Scout" in text
        assert "## Reclassification Triggers" in text

    assert "partial-zero or partially correct output is not an all-zero run" in all_zero.lower()
    assert "`numeric_mismatch`" in all_zero
    assert "`mixed`" in all_zero
    assert "partial-zero outputs or partially correct regions belong here" in numeric.lower()
    assert "first wrong region" in numeric.lower()


def test_precision_hunter_scenario_notes_define_attempt_and_verify_sections() -> None:
    aic = (SKILL_ROOT / "references" / "aic-error-note.md").read_text(encoding="utf-8")
    hang = (SKILL_ROOT / "references" / "hang-timeout-note.md").read_text(encoding="utf-8")
    all_zero = (SKILL_ROOT / "references" / "all-zero-output-note.md").read_text(encoding="utf-8")
    numeric = (SKILL_ROOT / "references" / "numeric-mismatch-note.md").read_text(encoding="utf-8")
    notes = [aic, hang, all_zero, numeric]

    for text in notes:
        lower = text.lower()
        assert "attempt + verify" in lower
        assert "attempt" in lower
        assert "verify" in lower
        assert "attempt shapes" in lower
        assert "verify expectations" in lower


STATE_CLI = SKILL_ROOT / "scripts" / "state_cli.py"
WORKSPACE_HELPER = SKILL_ROOT / "scripts" / "workspace_helper.py"
SNAPSHOT_DIFF = SKILL_ROOT / "scripts" / "snapshot_diff.py"
RECHECK_RUNNER = SKILL_ROOT / "scripts" / "recheck_runner.py"
MEMORY_BRIDGE = SKILL_ROOT / "scripts" / "memory_bridge.py"
RENDER_PROMPT = SKILL_ROOT / "scripts" / "render_subagent_prompt.py"
REPORT_MERGE = SKILL_ROOT / "scripts" / "report_merge.py"
CLOSEOUT_LINT = SKILL_ROOT / "scripts" / "closeout_lint.py"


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
    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    return result


def test_memory_bridge_write_pattern_creates_anchor_and_pattern_entry(tmp_path: Path) -> None:
    project_root = tmp_path / "project"

    result = run_ok(
        MEMORY_BRIDGE,
        "write-pattern",
        "--project-root",
        str(project_root),
        "--op-name",
        "demo_op",
        "--symptom-kind",
        "hang_timeout",
        "--fingerprint",
        "fp-demo-1",
        "--title",
        "Binary search isolated hang to tail loop",
        "--root-cause",
        "tail loop bound uses tile count instead of valid count",
        "--fix-summary",
        "guard tail path with validCount",
        "--session",
        "sess-demo",
        "--evidence",
        "output/demo/recheck_report.json",
    )

    created = Path(result.stdout.strip().splitlines()[-1])
    assert created.exists()
    assert "experience/patterns" in created.as_posix()

    anchor = project_root / "memory" / "core" / "concepts" / "precision-hunter-workflow.md"
    assert anchor.exists()

    body = created.read_text(encoding="utf-8")
    assert "[[core/concepts/precision-hunter-workflow]]" in body or "core/concepts/precision-hunter-workflow" in body
    assert "tail loop bound uses tile count instead of valid count" in body
    assert "guard tail path with validCount" in body


def test_memory_bridge_append_counter_example_updates_existing_pattern(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    created = Path(
        run_ok(
            MEMORY_BRIDGE,
            "write-pattern",
            "--project-root",
            str(project_root),
            "--op-name",
            "demo_op",
            "--symptom-kind",
            "numeric_mismatch",
            "--fingerprint",
            "fp-demo-2",
            "--title",
            "Tail padding mismatch",
            "--root-cause",
            "tail copy path skipped padding cleanup",
            "--fix-summary",
            "switch to DataCopyPad",
            "--session",
            "sess-demo",
            "--evidence",
            "output/demo/recheck_report.json",
        ).stdout.strip().splitlines()[-1]
    )

    run_ok(
        MEMORY_BRIDGE,
        "append-counter-example",
        "--entry-path",
        str(created),
        "--session",
        "sess-demo-2",
        "--summary",
        "memory-suggested fix failed on K=95 tail case",
        "--evidence",
        "output/demo/counter_example.json",
    )

    body = created.read_text(encoding="utf-8")
    assert "## Counter Examples" in body
    assert "K=95 tail case" in body
    assert "output/demo/counter_example.json" in body


def test_memory_bridge_append_counter_example_rejects_missing_entry_path(tmp_path: Path) -> None:
    missing = tmp_path / "missing.md"

    result = run_cli(
        MEMORY_BRIDGE,
        "append-counter-example",
        "--entry-path",
        str(missing),
        "--session",
        "sess-demo-3",
        "--summary",
        "missing path should fail",
        "--evidence",
        "output/demo/missing.json",
    )

    assert result.returncode != 0
    assert f"entry path does not exist: {missing}" in result.stderr


def test_memory_bridge_append_counter_example_rejects_non_pattern_entry(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    created = Path(
        run_ok(
            MEMORY_BRIDGE,
            "write-open-question",
            "--project-root",
            str(project_root),
            "--op-name",
            "demo_op",
            "--symptom-kind",
            "mixed",
            "--fingerprint",
            "fp-demo-4",
            "--title",
            "Open Question: non-pattern append should fail",
            "--session",
            "sess-demo",
            "--evidence",
            "output/demo/session_report.md",
        ).stdout.strip().splitlines()[-1]
    )

    result = run_cli(
        MEMORY_BRIDGE,
        "append-counter-example",
        "--entry-path",
        str(created),
        "--session",
        "sess-demo-4",
        "--summary",
        "decision entries must reject counter examples",
        "--evidence",
        "output/demo/non_pattern.json",
    )

    assert result.returncode != 0
    assert "counter-examples can only be appended to experience pattern entries" in result.stderr


def test_memory_bridge_repeated_counter_example_appends_stay_within_section(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    created = Path(
        run_ok(
            MEMORY_BRIDGE,
            "write-pattern",
            "--project-root",
            str(project_root),
            "--op-name",
            "demo_op",
            "--symptom-kind",
            "numeric_mismatch",
            "--fingerprint",
            "fp-demo-5",
            "--title",
            "Repeated counter example placement",
            "--root-cause",
            "first pattern body",
            "--fix-summary",
            "first fix summary",
            "--session",
            "sess-demo",
            "--evidence",
            "output/demo/recheck_report.json",
        ).stdout.strip().splitlines()[-1]
    )

    run_ok(
        MEMORY_BRIDGE,
        "append-counter-example",
        "--entry-path",
        str(created),
        "--session",
        "sess-demo-5a",
        "--summary",
        "first counter example",
        "--evidence",
        "output/demo/first_counter.json",
    )

    created.write_text(
        created.read_text(encoding="utf-8").rstrip() + "\n\n## Afterword\n\n- keep me after counter examples\n",
        encoding="utf-8",
    )

    run_ok(
        MEMORY_BRIDGE,
        "append-counter-example",
        "--entry-path",
        str(created),
        "--session",
        "sess-demo-5b",
        "--summary",
        "second counter example",
        "--evidence",
        "output/demo/second_counter.json",
    )

    body = created.read_text(encoding="utf-8")
    counter_start = body.index("## Counter Examples")
    afterword_start = body.index("## Afterword")
    counter_section = body[counter_start:afterword_start]
    afterword_section = body[afterword_start:]

    assert "first counter example" in counter_section
    assert "second counter example" in counter_section
    assert "second counter example" not in afterword_section


def test_memory_bridge_write_open_question_creates_decision_entry(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    created = Path(
        run_ok(
            MEMORY_BRIDGE,
            "write-open-question",
            "--project-root",
            str(project_root),
            "--op-name",
            "demo_op",
            "--symptom-kind",
            "mixed",
            "--fingerprint",
            "fp-demo-3",
            "--title",
            "Open Question: mixed runtime and numeric drift",
            "--session",
            "sess-demo",
            "--evidence",
            "output/demo/session_report.md",
        ).stdout.strip().splitlines()[-1]
    )

    assert created.exists()
    assert "experience/decisions" in created.as_posix()
    body = created.read_text(encoding="utf-8")
    assert "[[core/concepts/precision-hunter-workflow]]" in body or "core/concepts/precision-hunter-workflow" in body
    assert "Open Question: mixed runtime and numeric drift" in body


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
    assert payload["mode"] == "multi-agent"
    assert payload["session"]["op_name"] == "demo_op"
    assert payload["session"]["status"] == "running"
    assert payload["symptom_kind"] == "aic_error"
    assert payload["rounds"] == []
    assert payload["execution_limits"] == {
        "hypotheses_per_round": 5,
        "attempts_per_hypothesis": 3,
        "scouts_per_round": 5,
        "initial_vanguards_per_hypothesis": 2,
        "max_vanguards_per_hypothesis": 4,
        "next_round_requires_new_evidence": True,
    }


def test_state_cli_init_sets_default_strategy_and_accepts_target_case_patch(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    patch_path = tmp_path / "patch.json"

    result = run_state_cli(
        "init",
        "--state-path",
        str(state_path),
        "--op-name",
        "demo_op",
        "--symptom-kind",
        "numeric_mismatch",
    )

    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"

    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert payload["strategy"] == "whole-op"
    assert payload["target_case"] == {}
    assert payload["decomposition_coverage"] == []

    patch_path.write_text(
        json.dumps(
            {
                "strategy": "decomposition-first",
                "target_case": {"case_id": "small_bs_3079", "shape": {"bs": 3079, "d": 4096}},
                "decomposition_coverage": [
                    {
                        "unit_id": "compute_cube_mm_rms",
                        "unit_kind": "fragment",
                        "case_id": "small_bs_3079",
                        "contract_level": "source-faithful",
                        "status": "passed",
                        "evidence_ref": "logs/r1/compute_cube_mm_rms.json",
                        "owner_round": 1,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    result = run_state_cli("patch", "--state-path", str(state_path), "--patch-path", str(patch_path))
    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"

    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert payload["strategy"] == "decomposition-first"
    assert payload["target_case"]["case_id"] == "small_bs_3079"
    assert payload["decomposition_coverage"][0]["unit_kind"] == "fragment"

    invalid_state_path = tmp_path / "invalid_state.json"
    result = run_state_cli(
        "init",
        "--state-path",
        str(invalid_state_path),
        "--op-name",
        "demo_op",
        "--symptom-kind",
        "numeric_mismatch",
    )
    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"

    patch_path.write_text(json.dumps({"strategy": "decomposition-first"}), encoding="utf-8")
    result = run_state_cli("patch", "--state-path", str(invalid_state_path), "--patch-path", str(patch_path))
    assert result.returncode != 0
    assert "strategy decomposition-first requires target_case.case_id" in result.stderr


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
                "rounds": [
                    {
                        "round_index": 1,
                        "active_symptom_kind": "numeric_mismatch",
                        "initial_symptom_kind": "numeric_mismatch",
                        "round_goal": "track first divergence",
                        "scout_burst": {"summary": "baseline"},
                        "reclassification_history": [],
                        "hypothesis_set": [{"id": "H-1", "title": "tail drift"}],
                        "wave1_result": "wave1 narrowed to tail drift",
                        "wave2_result": "wave2 promoted fix candidate",
                        "round_outcome": "in_progress",
                        "next_round_action": "continue",
                    }
                ],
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
    assert payload["rounds"][0]["round_index"] == 1
    assert payload["rounds"][0]["hypothesis_set"][0]["id"] == "H-1"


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
    assert "execution_limits.hypotheses_per_round must be between 1 and 5" in result.stderr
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
        "rounds": [
            {
                "round_index": 1,
                "active_symptom_kind": "numeric_mismatch",
                "initial_symptom_kind": "numeric_mismatch",
                "round_goal": "first pass",
                "scout_burst": {"summary": "first"},
                "reclassification_history": [],
                "hypothesis_set": [{"id": "H-1", "title": "first"}],
                "wave1_result": "wave1 first result",
                "wave2_result": "wave2 first result",
                "round_outcome": "in_progress",
                "next_round_action": "continue",
            }
        ],
    }
    second_patch = {
        "memory_hits_used": [{"card_id": "memory/two", "confidence": 0.2}],
        "rounds": [
            {
                "round_index": 2,
                "active_symptom_kind": "mixed",
                "initial_symptom_kind": "numeric_mismatch",
                "round_goal": "second pass",
                "scout_burst": {"summary": "second"},
                "reclassification_history": [{"from": "numeric_mismatch", "to": "mixed"}],
                "hypothesis_set": [{"id": "H-2", "title": "second"}],
                "wave1_result": "wave1 second result",
                "wave2_result": "wave2 second result",
                "round_outcome": "in_progress",
                "next_round_action": "continue",
            }
        ],
    }

    patch_path.write_text(json.dumps(first_patch), encoding="utf-8")
    first_result = run_state_cli("patch", "--state-path", str(state_path), "--patch-path", str(patch_path))
    assert first_result.returncode == 0, f"stdout:\n{first_result.stdout}\nstderr:\n{first_result.stderr}"

    patch_path.write_text(json.dumps(second_patch), encoding="utf-8")
    second_result = run_state_cli("patch", "--state-path", str(state_path), "--patch-path", str(patch_path))
    assert second_result.returncode == 0, f"stdout:\n{second_result.stdout}\nstderr:\n{second_result.stderr}"

    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert [item["card_id"] for item in payload["memory_hits_used"]] == ["memory/one", "memory/two"]
    assert [round_item["round_index"] for round_item in payload["rounds"]] == [1, 2]
    assert payload["rounds"][0]["hypothesis_set"][0]["id"] == "H-1"
    assert payload["rounds"][1]["hypothesis_set"][0]["id"] == "H-2"


def test_state_cli_show_restores_legacy_state_without_memory_hits_used(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    state_path.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "session": {
                    "id": "pl-demo",
                    "op_name": "demo_op",
                    "started_at": "2026-04-13T00:00:00Z",
                    "updated_at": "2026-04-13T00:00:00Z",
                    "status": "running",
                },
                "symptom_kind": "numeric_mismatch",
                "rounds": [],
                "execution_limits": {
                    "hypotheses_per_round": 3,
                    "attempts_per_hypothesis": 3,
                    "next_round_requires_new_evidence": True,
                },
            }
        ),
        encoding="utf-8",
    )

    result = run_state_cli("show", "--state-path", str(state_path))
    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    payload = json.loads(result.stdout)
    assert payload["mode"] == "multi-agent"
    assert payload["memory_hits_used"] == []
    assert payload["execution_limits"] == {
        "hypotheses_per_round": 3,
        "attempts_per_hypothesis": 3,
        "scouts_per_round": 5,
        "initial_vanguards_per_hypothesis": 2,
        "max_vanguards_per_hypothesis": 4,
        "next_round_requires_new_evidence": True,
    }


def test_state_cli_show_rejects_legacy_single_agent_mode(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    state_path.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "session": {
                    "id": "pl-demo",
                    "op_name": "demo_op",
                    "started_at": "2026-04-21T00:00:00Z",
                    "updated_at": "2026-04-21T00:00:00Z",
                    "status": "running",
                },
                "mode": "single-agent",
                "symptom_kind": "numeric_mismatch",
                "rounds": [],
                "execution_limits": {
                    "hypotheses_per_round": 5,
                    "attempts_per_hypothesis": 3,
                    "scouts_per_round": 5,
                    "initial_vanguards_per_hypothesis": 2,
                    "max_vanguards_per_hypothesis": 4,
                    "next_round_requires_new_evidence": True,
                },
            }
        ),
        encoding="utf-8",
    )

    result = run_state_cli("show", "--state-path", str(state_path))
    assert result.returncode != 0
    assert "legacy single-agent state is no longer supported" in result.stderr


def test_workspace_helper_prepare_copies_plain_workspace_and_emits_stable_manifest(tmp_path: Path) -> None:
    source_root = tmp_path / "source"
    workspace_root = tmp_path / "workspace"
    source_root.mkdir()
    (source_root / "src").mkdir()
    (source_root / "src" / "kernel.cpp").write_text("int main() { return 0; }\n", encoding="utf-8")
    (source_root / "notes.txt").write_text("precision hunter\n", encoding="utf-8")
    (source_root / ".git").mkdir()
    (source_root / ".git" / "config").write_text("[core]\nrepositoryformatversion = 0\n", encoding="utf-8")

    result = run_workspace_helper(
        "prepare",
        "--source",
        str(source_root),
        "--workspace-root",
        str(workspace_root),
        "--round-id",
        "R1",
        "--hypothesis-id",
        "H1",
    )

    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"

    manifest = json.loads(result.stdout)
    assert manifest["workspace"] == str(workspace_root / "R1_H1")
    assert manifest["mode"] == "copy"
    assert manifest["source"] == str(source_root)
    assert manifest["workspace"].endswith("R1_H1")
    assert len(manifest["snapshot_hash"]) == 64
    assert (workspace_root / "R1_H1" / "src" / "kernel.cpp").read_text(encoding="utf-8") == "int main() { return 0; }\n"
    assert (workspace_root / "R1_H1" / "notes.txt").read_text(encoding="utf-8") == "precision hunter\n"
    assert not (workspace_root / "R1_H1" / ".git").exists()


def test_workspace_helper_prepare_skips_nested_workspace_root_inside_source(tmp_path: Path) -> None:
    source_root = tmp_path / "source"
    workspace_root = source_root / ".precision-hunter-workspaces"
    source_root.mkdir()
    workspace_root.mkdir()
    (source_root / "src").mkdir()
    (source_root / "src" / "kernel.cpp").write_text("int main() { return 0; }\n", encoding="utf-8")
    (workspace_root / "old_round").mkdir()
    (workspace_root / "old_round" / "artifact.txt").write_text("stale\n", encoding="utf-8")

    result = run_workspace_helper(
        "prepare",
        "--source",
        str(source_root),
        "--workspace-root",
        str(workspace_root),
        "--round-id",
        "R1",
        "--hypothesis-id",
        "H1",
    )

    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    target = workspace_root / "R1_H1"
    assert target.is_dir()
    assert not (target / ".precision-hunter-workspaces").exists()


def test_snapshot_diff_capture_and_diff_on_plain_workspace(tmp_path: Path) -> None:
    workspace_root = tmp_path / "workspace"
    workspace_root.mkdir()
    (workspace_root / ".git").mkdir()
    (workspace_root / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    target = workspace_root / "kernel.asc"
    target.write_text("before\n", encoding="utf-8")
    removed = workspace_root / "removed.asc"
    removed.write_text("remove me\n", encoding="utf-8")

    capture_result = run_snapshot_diff(
        "capture",
        "--workspace",
        str(workspace_root),
        "--label",
        "before",
    )
    assert capture_result.returncode == 0, f"stdout:\n{capture_result.stdout}\nstderr:\n{capture_result.stderr}"

    removed.unlink()
    target.write_text("after\n", encoding="utf-8")
    (workspace_root / "added.asc").write_text("new\n", encoding="utf-8")

    diff_result = run_snapshot_diff(
        "diff",
        "--workspace",
        str(workspace_root),
        "--from-label",
        "before",
    )
    assert diff_result.returncode == 0, f"stdout:\n{diff_result.stdout}\nstderr:\n{diff_result.stderr}"

    diff_payload = json.loads(diff_result.stdout)
    assert diff_payload["changed_files"] == ["added.asc", "kernel.asc", "removed.asc"]
    assert diff_payload["summary"] == {"added": 1, "modified": 1, "removed": 1}
    assert ".git/HEAD" not in diff_payload["changed_files"]


def test_snapshot_diff_rejects_missing_label(tmp_path: Path) -> None:
    workspace_root = tmp_path / "workspace"
    workspace_root.mkdir()
    (workspace_root / "kernel.asc").write_text("before\n", encoding="utf-8")

    result = run_snapshot_diff(
        "diff",
        "--workspace",
        str(workspace_root),
        "--from-label",
        "missing",
    )

    assert result.returncode != 0
    assert "snapshot label does not exist: missing" in result.stderr


def write_fake_operator_project(
    root: Path,
    *,
    run_mode: str,
    with_verify: bool,
    emit_output: bool = True,
    build_mode: str = "ok",
    verify_passes: bool = True,
) -> None:
    root.mkdir(parents=True, exist_ok=True)
    build_script = (
        "#!/usr/bin/env bash\n"
        "set -eu\n"
        f"mode={build_mode}\n"
        "if [ \"$mode\" = timeout ]; then sleep 2; exit 0; fi\n"
        "mkdir -p build\n"
        "exit 0\n"
    )
    (root / "build.sh").write_text(build_script, encoding="utf-8")
    run_script = (
        "#!/usr/bin/env bash\n"
        "set -eu\n"
        "mkdir -p output\n"
        f"mode={run_mode}\n"
        "if [ \"$mode\" = timeout ]; then sleep 2; exit 0; fi\n"
        "if [ \"$mode\" = aic_error ]; then echo \"AIC error\" >&2; exit 1; fi\n"
    )
    if emit_output:
        run_script += "printf 'ok' > output/result.txt\n"
    run_script += "exit 0\n"
    (root / "run.sh").write_text(run_script, encoding="utf-8")
    if with_verify:
        verify_body = "PASS" if verify_passes else "FAIL"
        (root / "verify.py").write_text(
            "from pathlib import Path\n"
            "path = Path('output/result.txt')\n"
            f"print('{verify_body}' if path.exists() else 'FAIL')\n" if verify_passes else "print('FAIL')\n",
            encoding="utf-8",
        )


def test_recheck_runner_rejects_invalid_symptom_kind_at_cli_boundary(tmp_path: Path) -> None:
    project = tmp_path / "project"
    write_fake_operator_project(project, run_mode="ok", with_verify=False)

    result = run_cli(
        RECHECK_RUNNER,
        "--workspace",
        str(project),
        "--symptom-kind",
        "bogus_kind",
        "--build-cmd",
        "bash build.sh",
        "--run-cmd",
        "bash run.sh",
        "--required-output",
        "output/result.txt",
    )

    assert result.returncode != 0
    assert "invalid choice" in result.stderr


def test_recheck_runner_reports_verify_failure(tmp_path: Path) -> None:
    project = tmp_path / "project"
    write_fake_operator_project(project, run_mode="ok", with_verify=True, verify_passes=False)

    result = run_cli(
        RECHECK_RUNNER,
        "--workspace",
        str(project),
        "--symptom-kind",
        "numeric_mismatch",
        "--build-cmd",
        "bash build.sh",
        "--run-cmd",
        "bash run.sh",
        "--verify-cmd",
        "python3 verify.py",
        "--required-output",
        "output/result.txt",
    )

    payload = json.loads(result.stdout)
    assert payload["status"] == "fail"
    assert payload["confidence"] == "candidate_fixed"
    assert payload["failed_cases"][-1] == "verify failed"


def test_recheck_runner_does_not_report_missing_output_when_build_times_out(tmp_path: Path) -> None:
    project = tmp_path / "project"
    write_fake_operator_project(project, run_mode="ok", with_verify=False, build_mode="timeout")

    result = run_cli(
        RECHECK_RUNNER,
        "--workspace",
        str(project),
        "--symptom-kind",
        "numeric_mismatch",
        "--build-cmd",
        "bash build.sh",
        "--run-cmd",
        "bash run.sh",
        "--required-output",
        "output/result.txt",
        "--timeout-seconds",
        "1",
    )

    payload = json.loads(result.stdout)
    assert payload["status"] == "fail"
    assert payload["runtime_symptom"] == "hang_timeout"
    assert payload["failed_cases"] == ["build timed out"]


def test_recheck_runner_returns_confirmed_fixed_for_numeric_case(tmp_path: Path) -> None:
    project = tmp_path / "project"
    write_fake_operator_project(project, run_mode="ok", with_verify=True)

    result = run_ok(
        RECHECK_RUNNER,
        "--workspace",
        str(project),
        "--symptom-kind",
        "numeric_mismatch",
        "--build-cmd",
        "bash build.sh",
        "--run-cmd",
        "bash run.sh",
        "--verify-cmd",
        "python3 verify.py",
        "--required-output",
        "output/result.txt",
    )

    payload = json.loads(result.stdout)
    assert payload["status"] == "pass"
    assert payload["confidence"] == "confirmed_fixed"
    assert payload["runtime_symptom"] == ""
    assert payload["failed_cases"] == []


def test_recheck_runner_accepts_bracketed_pass_output_from_verify(tmp_path: Path) -> None:
    project = tmp_path / "project"
    write_fake_operator_project(project, run_mode="ok", with_verify=True)
    (project / "verify.py").write_text(
        "from pathlib import Path\n"
        "path = Path('output/result.txt')\n"
        "print('[PASS] verified' if path.exists() else '[FAIL] missing output')\n",
        encoding="utf-8",
    )

    result = run_ok(
        RECHECK_RUNNER,
        "--workspace",
        str(project),
        "--symptom-kind",
        "numeric_mismatch",
        "--build-cmd",
        "bash build.sh",
        "--run-cmd",
        "bash run.sh",
        "--verify-cmd",
        "python3 verify.py",
        "--required-output",
        "output/result.txt",
    )

    payload = json.loads(result.stdout)
    assert payload["status"] == "pass"
    assert payload["confidence"] == "confirmed_fixed"
    assert payload["failed_cases"] == []


def test_recheck_runner_returns_confirmed_unblocked_for_runtime_case_without_verify(tmp_path: Path) -> None:
    project = tmp_path / "project"
    write_fake_operator_project(project, run_mode="ok", with_verify=False)

    result = run_ok(
        RECHECK_RUNNER,
        "--workspace",
        str(project),
        "--symptom-kind",
        "hang_timeout",
        "--build-cmd",
        "bash build.sh",
        "--run-cmd",
        "bash run.sh",
        "--required-output",
        "output/result.txt",
    )

    payload = json.loads(result.stdout)
    assert payload["status"] == "pass"
    assert payload["confidence"] == "confirmed_unblocked"
    assert payload["runtime_symptom"] == ""
    assert payload["failed_cases"] == []


def test_recheck_runner_marks_fail_for_runtime_error(tmp_path: Path) -> None:
    project = tmp_path / "project"
    write_fake_operator_project(project, run_mode="aic_error", with_verify=False)

    result = run_cli(
        RECHECK_RUNNER,
        "--workspace",
        str(project),
        "--symptom-kind",
        "aic_error",
        "--build-cmd",
        "bash build.sh",
        "--run-cmd",
        "bash run.sh",
        "--required-output",
        "output/result.txt",
    )

    payload = json.loads(result.stdout)
    assert payload["status"] == "fail"
    assert payload["confidence"] == "candidate_fixed"
    assert payload["runtime_symptom"] == "aic_error"
    assert "run" in payload["failed_cases"][0]


def test_recheck_runner_marks_fail_when_required_output_is_missing(tmp_path: Path) -> None:
    project = tmp_path / "project"
    write_fake_operator_project(project, run_mode="ok", with_verify=False, emit_output=False)

    result = run_cli(
        RECHECK_RUNNER,
        "--workspace",
        str(project),
        "--symptom-kind",
        "numeric_mismatch",
        "--build-cmd",
        "bash build.sh",
        "--run-cmd",
        "bash run.sh",
        "--required-output",
        "output/result.txt",
    )

    payload = json.loads(result.stdout)
    assert payload["status"] == "fail"
    assert payload["confidence"] == "candidate_fixed"
    assert payload["runtime_symptom"] == "no_output"
    assert payload["failed_cases"] == ["missing required output: output/result.txt"]


def test_render_subagent_prompt_includes_observation_plan_and_attempt_limit(tmp_path: Path) -> None:
    payload_path = tmp_path / "payload.json"
    payload_path.write_text(
        json.dumps(
            {
                "system_summary": "Investigate demo_op",
                "hypothesis_id": "H1",
                "hypothesis_title": "Tail loop hang",
                "root_cause_theory": "tail loop bound uses tile count",
                "expected_fix_area": "kernel tail branch",
                "verification_criterion": "hang disappears and output/result.txt exists",
                "observation_plan": [
                    "First PRINTF loop bounds.",
                    "Then early-return at tail branch if the bounds look wrong.",
                ],
                "workspace_path": "/tmp/workspaces/R1H1",
                "attempts_max": 3,
                "report_path": "output/session/R1H1/report.json",
                "agent_role": "vanguard_hound",
                "round_index": 1,
            }
        ),
        encoding="utf-8",
    )

    result = run_ok(
        RENDER_PROMPT,
        "--template",
        str(SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2"),
        "--payload",
        str(payload_path),
    )
    text = result.stdout
    lower = text.lower()
    assert "tail loop hang" in lower
    assert "observation" in lower
    assert "attempts_max" in lower
    assert "3" in text
    assert "report.json" in text
    assert "vanguard_hound" in text


def test_render_subagent_prompt_distinguishes_falcon_and_hound_missions(tmp_path: Path) -> None:
    base_payload = {
        "system_summary": "Investigate demo_op",
        "symptom_kind": "aic_error",
        "hypothesis_id": "H1",
        "hypothesis_title": "Role-specific mission",
        "root_cause_theory": "role-aware prompt should differ by subagent",
        "expected_fix_area": "prompt and report assets",
        "verification_criterion": "rendered prompt reflects the assigned role",
        "observation_plan": [
            "Capture symptom-specific evidence first.",
            "Then switch to the hypothesis pursuit role.",
        ],
        "workspace_path": "/tmp/workspaces/R1H1",
        "attempts_max": 3,
        "report_path": "output/session/R1H1/report.json",
        "round_index": 2,
    }

    scout_payload = tmp_path / "scout_payload.json"
    scout_payload.write_text(json.dumps({**base_payload, "agent_role": "scout_falcon"}), encoding="utf-8")
    scout_text = run_ok(
        RENDER_PROMPT,
        "--template",
        str(SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2"),
        "--payload",
        str(scout_payload),
    ).stdout

    hound_payload = tmp_path / "hound_payload.json"
    hound_payload.write_text(json.dumps({**base_payload, "agent_role": "vanguard_hound"}), encoding="utf-8")
    hound_text = run_ok(
        RENDER_PROMPT,
        "--template",
        str(SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2"),
        "--payload",
        str(hound_payload),
    ).stdout

    assert scout_text != hound_text
    assert "scout_falcon" in scout_text
    assert "vanguard_hound" in hound_text
    assert "round 2" in scout_text.lower()
    assert "round 2" in hound_text.lower()
    assert "reclassify" in scout_text.lower()
    assert "attempt + verify" in hound_text.lower()
    assert "do not stop at diagnosis" in hound_text.lower()

    scout_bad_summary = tmp_path / "scout_bad_summary.json"
    scout_bad_summary.write_text(
        json.dumps(
            {
                "agent_role": "scout_falcon",
                "round_index": 2,
                "system_summary": ["Investigate demo_op"],
                "symptom_kind": "aic_error",
                "workspace_path": "/tmp/workspaces/R1H1",
                "report_path": "output/session/R1H1/report.json",
                "observation_plan": ["Capture symptom-specific evidence first."],
            }
        ),
        encoding="utf-8",
    )
    scout_bad_summary_result = run_cli(
        RENDER_PROMPT,
        "--template",
        str(SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2"),
        "--payload",
        str(scout_bad_summary),
    )
    assert scout_bad_summary_result.returncode != 0
    assert "system_summary must be a string" in scout_bad_summary_result.stderr

    scout_bad_plan = tmp_path / "scout_bad_plan.json"
    scout_bad_plan.write_text(
        json.dumps(
            {
                "agent_role": "scout_falcon",
                "round_index": 2,
                "system_summary": "Investigate demo_op",
                "symptom_kind": "aic_error",
                "workspace_path": "/tmp/workspaces/R1H1",
                "report_path": "output/session/R1H1/report.json",
                "observation_plan": 3,
            }
        ),
        encoding="utf-8",
    )
    scout_bad_plan_result = run_cli(
        RENDER_PROMPT,
        "--template",
        str(SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2"),
        "--payload",
        str(scout_bad_plan),
    )
    assert scout_bad_plan_result.returncode != 0
    assert "observation_plan must be a string or a list" in scout_bad_plan_result.stderr

    scout_bad_plan_item = tmp_path / "scout_bad_plan_item.json"
    scout_bad_plan_item.write_text(
        json.dumps(
            {
                "agent_role": "scout_falcon",
                "round_index": 2,
                "system_summary": "Investigate demo_op",
                "symptom_kind": "aic_error",
                "workspace_path": "/tmp/workspaces/R1H1",
                "report_path": "output/session/R1H1/report.json",
                "observation_plan": ["Capture symptom-specific evidence first.", 123],
            }
        ),
        encoding="utf-8",
    )
    scout_bad_plan_item_result = run_cli(
        RENDER_PROMPT,
        "--template",
        str(SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2"),
        "--payload",
        str(scout_bad_plan_item),
    )
    assert scout_bad_plan_item_result.returncode != 0
    assert "observation_plan[1] must be a string" in scout_bad_plan_item_result.stderr

    scout_bad_symptom = tmp_path / "scout_bad_symptom.json"
    scout_bad_symptom.write_text(
        json.dumps(
            {
                "agent_role": "scout_falcon",
                "round_index": 2,
                "system_summary": "Investigate demo_op",
                "symptom_kind": ["aic_error"],
                "workspace_path": "/tmp/workspaces/R1H1",
                "report_path": "output/session/R1H1/report.json",
                "observation_plan": ["Capture symptom-specific evidence first."],
            }
        ),
        encoding="utf-8",
    )
    scout_bad_symptom_result = run_cli(
        RENDER_PROMPT,
        "--template",
        str(SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2"),
        "--payload",
        str(scout_bad_symptom),
    )
    assert scout_bad_symptom_result.returncode != 0
    assert "symptom_kind must be a string" in scout_bad_symptom_result.stderr

    scout_bad_round_index = tmp_path / "scout_bad_round_index.json"
    scout_bad_round_index.write_text(
        json.dumps(
            {
                "agent_role": "scout_falcon",
                "round_index": 0,
                "system_summary": "Investigate demo_op",
                "symptom_kind": "aic_error",
                "workspace_path": "/tmp/workspaces/R1H1",
                "report_path": "output/session/R1H1/report.json",
                "observation_plan": ["Capture symptom-specific evidence first."],
            }
        ),
        encoding="utf-8",
    )
    scout_bad_round_index_result = run_cli(
        RENDER_PROMPT,
        "--template",
        str(SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2"),
        "--payload",
        str(scout_bad_round_index),
    )
    assert scout_bad_round_index_result.returncode != 0
    assert "round_index must be >= 1" in scout_bad_round_index_result.stderr

    scout_missing_symptom = tmp_path / "scout_missing_symptom.json"
    scout_missing_symptom.write_text(
        json.dumps(
            {
                "agent_role": "scout_falcon",
                "round_index": 2,
                "system_summary": "Investigate demo_op",
                "hypothesis_id": "H1",
                "hypothesis_title": "Role-specific mission",
                "root_cause_theory": "role-aware prompt should differ by subagent",
                "expected_fix_area": "prompt and report assets",
                "verification_criterion": "rendered prompt reflects the assigned role",
                "observation_plan": ["Capture symptom-specific evidence first."],
                "workspace_path": "/tmp/workspaces/R1H1",
                "attempts_max": 3,
                "report_path": "output/session/R1H1/report.json",
            }
        ),
        encoding="utf-8",
    )
    scout_missing = run_cli(
        RENDER_PROMPT,
        "--template",
        str(SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2"),
        "--payload",
        str(scout_missing_symptom),
    )
    assert scout_missing.returncode != 0
    assert "scout_falcon" in scout_missing.stderr
    assert "symptom_kind" in scout_missing.stderr

    hound_missing_title = tmp_path / "hound_missing_title.json"
    hound_missing_title.write_text(
        json.dumps(
            {
                "agent_role": "vanguard_hound",
                "round_index": 2,
                "system_summary": "Investigate demo_op",
                "hypothesis_id": "H1",
                "root_cause_theory": "role-aware prompt should differ by subagent",
                "expected_fix_area": "prompt and report assets",
                "verification_criterion": "rendered prompt reflects the assigned role",
                "observation_plan": ["Capture symptom-specific evidence first."],
                "workspace_path": "/tmp/workspaces/R1H1",
                "attempts_max": 3,
                "report_path": "output/session/R1H1/report.json",
            }
        ),
        encoding="utf-8",
    )
    hound_missing = run_cli(
        RENDER_PROMPT,
        "--template",
        str(SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2"),
        "--payload",
        str(hound_missing_title),
    )
    assert hound_missing.returncode != 0
    assert "vanguard_hound" in hound_missing.stderr
    assert "hypothesis_title" in hound_missing.stderr

    hound_bad_title = tmp_path / "hound_bad_title.json"
    hound_bad_title.write_text(
        json.dumps(
            {
                "agent_role": "vanguard_hound",
                "round_index": 2,
                "system_summary": "Investigate demo_op",
                "hypothesis_id": "H1",
                "hypothesis_title": 123,
                "root_cause_theory": "role-aware prompt should differ by subagent",
                "expected_fix_area": "prompt and report assets",
                "verification_criterion": "rendered prompt reflects the assigned role",
                "observation_plan": ["Capture symptom-specific evidence first."],
                "workspace_path": "/tmp/workspaces/R1H1",
                "attempts_max": 3,
                "report_path": "output/session/R1H1/report.json",
            }
        ),
        encoding="utf-8",
    )
    hound_bad_title_result = run_cli(
        RENDER_PROMPT,
        "--template",
        str(SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2"),
        "--payload",
        str(hound_bad_title),
    )
    assert hound_bad_title_result.returncode != 0
    assert "hypothesis_title must be a string" in hound_bad_title_result.stderr

    hound_bad_attempts = tmp_path / "hound_bad_attempts.json"
    hound_bad_attempts.write_text(
        json.dumps(
            {
                "agent_role": "vanguard_hound",
                "round_index": 2,
                "system_summary": "Investigate demo_op",
                "hypothesis_id": "H1",
                "hypothesis_title": "Role-specific mission",
                "root_cause_theory": "role-aware prompt should differ by subagent",
                "expected_fix_area": "prompt and report assets",
                "verification_criterion": "rendered prompt reflects the assigned role",
                "observation_plan": ["Capture symptom-specific evidence first."],
                "workspace_path": "/tmp/workspaces/R1H1",
                "attempts_max": "3",
                "report_path": "output/session/R1H1/report.json",
            }
        ),
        encoding="utf-8",
    )
    hound_bad_attempts_result = run_cli(
        RENDER_PROMPT,
        "--template",
        str(SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2"),
        "--payload",
        str(hound_bad_attempts),
    )
    assert hound_bad_attempts_result.returncode != 0
    assert "attempts_max must be an integer" in hound_bad_attempts_result.stderr


def test_precision_hunter_requires_role_and_round_metadata() -> None:
    schema = json.loads((SKILL_ROOT / "assets" / "schemas" / "subagent_report.schema.json").read_text(encoding="utf-8"))
    session_template = (SKILL_ROOT / "assets" / "templates" / "session_report.md.j2").read_text(encoding="utf-8")

    assert set(schema["required"]) == {
        "hypothesis_id",
        "agent_role",
        "round_index",
        "verdict",
        "attempts",
        "files_changed",
        "patch_summary",
    }
    assert "agent_role" in schema["properties"]
    assert "round_index" in schema["properties"]
    assert "attempt_verify_result" in schema["properties"]
    assert "round_recommendation" in schema["properties"]

    lower = session_template.lower()
    assert "## scout summary" in lower
    assert "## reclassification history" in lower
    assert "## hound attempt matrix" in lower
    assert "## verify matrix" in lower
    assert "## next-round gate" in lower
    assert "- Round:" not in session_template
    assert "- Role:" not in session_template
    assert "{{ summary }}" in session_template
    assert "{{ reclassification_history_block }}" in session_template
    assert "{{ next_steps_block }}" in session_template
    assert "{{ recommended_next_action }}" in session_template


def test_report_merge_prefers_confirmed_over_candidate_and_keeps_refuted(tmp_path: Path) -> None:
    reports_path = tmp_path / "reports.json"
    reports_path.write_text(
        json.dumps(
            {
                "session": {"op_name": "demo_op", "status": "running"},
                "symptom_kind": "hang_timeout",
                "reports": [
                    {
                        "hypothesis_id": "H1",
                        "title": "Tail loop bound",
                        "verdict": "candidate_fixed",
                        "summary": "run passed in child workspace",
                        "next_step": "run clean recheck on unseen case",
                    },
                    {
                        "hypothesis_id": "H2",
                        "title": "Missing sync",
                        "verdict": "refuted",
                        "summary": "PRINTF disproved missing sync theory",
                        "evidence": ["logs/H2-attempt1.log"],
                        "next_step": "avoid reusing this path without new evidence",
                    },
                    {
                        "hypothesis_id": "H3",
                        "title": "Tail branch early return",
                        "verdict": "confirmed_unblocked",
                        "summary": "hang removed in clean recheck",
                        "next_step": "capture final patch and close runtime symptom",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    result = run_ok(REPORT_MERGE, "--reports", str(reports_path))
    payload = json.loads(result.stdout)
    assert payload["best_verdict"] == "confirmed_unblocked"
    assert payload["best_hypothesis_id"] == "H3"
    assert payload["refuted_ids"] == ["H2"]
    assert payload["recommended_next_action"] == "memory_write_pattern"
    assert payload["refuted_reports"][0]["evidence"] == ["logs/H2-attempt1.log"]
    assert "avoid reusing this path without new evidence" in payload["next_steps"]


def test_report_merge_candidate_fixed_branch_requests_master_recheck(tmp_path: Path) -> None:
    reports_path = tmp_path / "reports.json"
    reports_path.write_text(
        json.dumps(
            {
                "session": {"op_name": "demo_op", "status": "running"},
                "symptom_kind": "numeric_mismatch",
                "reports": [
                    {
                        "hypothesis_id": "H1",
                        "title": "Tail padding fix",
                        "verdict": "candidate_fixed",
                        "summary": "child workspace verify passed",
                        "next_step": "run clean recheck on unseen case",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    payload = json.loads(run_ok(REPORT_MERGE, "--reports", str(reports_path)).stdout)
    assert payload["best_verdict"] == "candidate_fixed"
    assert payload["status"] == "awaiting_master_recheck"
    assert payload["recommended_next_action"] == "run_master_recheck"
    assert payload["next_steps"] == ["run clean recheck on unseen case"]


def test_report_merge_round_outcome_with_scout_summary_and_next_round_gate(tmp_path: Path) -> None:
    reclassify_reports_path = tmp_path / "reclassify_reports.json"
    reclassify_reports_path.write_text(
        json.dumps(
            {
                "session": {"op_name": "demo_op", "status": "running"},
                "symptom_kind": "hang_timeout",
                "reports": [
                    {
                        "hypothesis_id": "S1",
                        "agent_role": "scout_falcon",
                        "round_index": 1,
                        "verdict": "refuted",
                        "summary": "Scout evidence contradicts hang_timeout and points to numeric_mismatch.",
                        "round_recommendation": "reclassify symptom to numeric_mismatch",
                        "symptom_kind": "numeric_mismatch",
                        "attempts": [
                            {
                                "attempt_index": 1,
                                "summary": "captured first mismatch region",
                                "diff_ref": "logs/S1/diff-1.txt",
                                "verdict": "refuted",
                                "run_log_ref": "logs/S1/run-1.log",
                            }
                        ],
                        "files_changed": ["notes/scout.md"],
                        "patch_summary": "updated symptom classification",
                    },
                    {
                        "hypothesis_id": "H1",
                        "agent_role": "vanguard_hound",
                        "round_index": 1,
                        "verdict": "confirmed_unblocked",
                        "summary": "runtime no longer hangs after queue drain fix",
                        "attempt_verify_result": "runtime completed without stall",
                        "attempts": [
                            {
                                "attempt_index": 1,
                                "summary": "drained queue before tail branch",
                                "diff_ref": "logs/H1/diff-1.txt",
                                "verdict": "confirmed_unblocked",
                                "run_log_ref": "logs/H1/run-1.log",
                            }
                        ],
                        "files_changed": ["src/queue_fix.cc"],
                        "patch_summary": "drain queue before tail branch",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    reclassify_payload = json.loads(run_ok(REPORT_MERGE, "--reports", str(reclassify_reports_path)).stdout)

    assert reclassify_payload["scout_summary"]
    assert reclassify_payload["symptom_reclassification"] == "reclassify"
    assert reclassify_payload["round_outcome"] == "reclassify"
    assert reclassify_payload["next_round_gate"] == "restart_from_classify"
    assert reclassify_payload["status"] == "needs_next_round"
    assert reclassify_payload["recommended_next_action"] == "restart_from_classify"
    assert "numeric_mismatch" in reclassify_payload["reclassification_history_block"]

    scout_only_template = (SKILL_ROOT / "assets" / "templates" / "session_report.md.j2").read_text(encoding="utf-8")

    assert "## Round Overview" in scout_only_template
    assert "## Decomposition Summary" in scout_only_template
    assert "## Assembly Readiness" in scout_only_template
    assert "## Scout Summary" in scout_only_template
    assert "## Symptom Reclassification" in scout_only_template
    assert "## Hound Attempt Matrix" in scout_only_template
    assert "## Verify Matrix" in scout_only_template
    assert "## Next-Round Gate" in scout_only_template

    scout_only_reports_path = tmp_path / "scout_only_reports.json"
    scout_only_reports_path.write_text(
        json.dumps(
            {
                "session": {"op_name": "demo_op", "status": "running"},
                "symptom_kind": "hang_timeout",
                "reports": [
                    {
                        "hypothesis_id": "S1",
                        "agent_role": "scout_falcon",
                        "round_index": 1,
                        "verdict": "inconclusive",
                        "summary": "Scout evidence supports continuing hang_timeout.",
                        "round_recommendation": "continue current symptom",
                        "symptom_kind": "hang_timeout",
                        "attempts": [
                            {
                                "attempt_index": 1,
                                "summary": "confirmed current symptom remains active",
                                "diff_ref": "logs/S1/diff-1.txt",
                                "verdict": "inconclusive",
                                "run_log_ref": "logs/S1/run-1.log",
                            }
                        ],
                        "files_changed": ["notes/scout.md"],
                        "patch_summary": "kept the current symptom classification",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    scout_only_payload = json.loads(run_ok(REPORT_MERGE, "--reports", str(scout_only_reports_path)).stdout)

    assert scout_only_payload.get("attempted_patches") == []
    assert scout_only_payload.get("verify_results") == []

    fixed_reports_path = tmp_path / "fixed_reports.json"
    fixed_reports_path.write_text(
        json.dumps(
            {
                "session": {"op_name": "demo_op", "status": "running"},
                "symptom_kind": "hang_timeout",
                "reports": [
                    {
                        "hypothesis_id": "H2",
                        "agent_role": "vanguard_hound",
                        "round_index": 1,
                        "verdict": "confirmed_unblocked",
                        "summary": "runtime completed after queue drain fix",
                        "attempt_verify_result": "runtime completed without stall",
                        "attempts": [
                            {
                                "attempt_index": 1,
                                "summary": "drained queue before tail branch",
                                "diff_ref": "logs/H2/diff-1.txt",
                                "verdict": "confirmed_unblocked",
                                "run_log_ref": "logs/H2/run-1.log",
                            }
                        ],
                        "files_changed": ["src/queue_fix.cc"],
                        "patch_summary": "drain queue before tail branch",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    fixed_payload = json.loads(run_ok(REPORT_MERGE, "--reports", str(fixed_reports_path)).stdout)

    assert fixed_payload["round_outcome"] == "fixed"
    assert fixed_payload["next_round_gate"] == "ready_to_close"
    assert fixed_payload["status"] == "ready_to_close"
    assert fixed_payload["recommended_next_action"] == "memory_write_pattern"

    reports_path = tmp_path / "reports.json"
    reports_path.write_text(
        json.dumps(
            {
                "session": {"op_name": "demo_op", "status": "running"},
                "symptom_kind": "hang_timeout",
                "reports": [
                    {
                        "hypothesis_id": "S1",
                        "agent_role": "scout_falcon",
                        "round_index": 1,
                        "verdict": "inconclusive",
                        "summary": "Scout evidence supports continuing hang_timeout.",
                        "round_recommendation": "continue current symptom",
                        "symptom_kind": "hang_timeout",
                        "attempts": [
                            {
                                "attempt_index": 1,
                                "summary": "confirmed current symptom remains active",
                                "diff_ref": "logs/S1/diff-1.txt",
                                "verdict": "inconclusive",
                                "run_log_ref": "logs/S1/run-1.log",
                            }
                        ],
                        "files_changed": ["notes/scout.md"],
                        "patch_summary": "kept the current symptom classification",
                    },
                    {
                        "hypothesis_id": "H1",
                        "agent_role": "vanguard_hound",
                        "round_index": 1,
                        "verdict": "confirmed_unblocked",
                        "summary": "verify passed after guarded tail patch",
                        "attempt_verify_result": "verify passed on clean recheck",
                        "attempts": [
                            {
                                "attempt_index": 1,
                                "summary": "guarded tail copy",
                                "diff_ref": "logs/H1/diff-1.txt",
                                "verdict": "confirmed_unblocked",
                                "build_log_ref": "logs/H1/build-1.log",
                            }
                        ],
                        "files_changed": ["src/fix_tail.cu"],
                        "patch_summary": "guard tail copy with valid length",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    payload = json.loads(run_ok(REPORT_MERGE, "--reports", str(reports_path)).stdout)

    assert payload.get("scout_summary")
    assert payload.get("symptom_reclassification") == "continue_current_symptom"
    assert payload.get("attempted_patches")
    assert payload.get("verify_results")
    assert payload.get("best_verdict") == "confirmed_unblocked"
    assert payload.get("round_outcome") == "fixed"
    assert payload.get("next_round_gate") == "ready_to_close"
    assert "## Round Overview" in scout_only_template
    assert "## Scout Summary" in scout_only_template
    assert "## Symptom Reclassification" in scout_only_template
    assert "## Hound Attempt Matrix" in scout_only_template
    assert "## Verify Matrix" in scout_only_template
    assert "## Next-Round Gate" in scout_only_template


def test_report_merge_rejects_unknown_verdict(tmp_path: Path) -> None:
    reports_path = tmp_path / "reports.json"
    reports_path.write_text(
        json.dumps(
            {
                "reports": [
                    {
                        "hypothesis_id": "H1",
                        "title": "Bogus verdict case",
                        "verdict": "totally_fixed_for_real",
                        "summary": "invalid verdict should fail",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    result = run_cli(REPORT_MERGE, "--reports", str(reports_path))
    assert result.returncode != 0
    assert "unknown verdict" in result.stderr


def test_report_merge_downgrades_root_cause_only_hound_report(tmp_path: Path) -> None:
    reports_path = tmp_path / "reports.json"
    reports_path.write_text(
        json.dumps(
            {
                "session": {"op_name": "demo_op", "status": "running"},
                "symptom_kind": "numeric_mismatch",
                "reports": [
                    {
                        "hypothesis_id": "H1",
                        "agent_role": "vanguard_hound",
                        "round_index": 1,
                        "verdict": "candidate_fixed",
                        "summary": "identified likely root cause in tail padding path",
                        "attempts": [
                            {
                                "attempt_index": 1,
                                "summary": "read code and isolated the tail path",
                                "diff_ref": "logs/H1/diff-1.txt",
                                "verdict": "candidate_fixed",
                                "run_log_ref": "logs/H1/run-1.log",
                            }
                        ],
                        "files_changed": [],
                        "patch_summary": "no patch applied yet",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    payload = json.loads(run_ok(REPORT_MERGE, "--reports", str(reports_path)).stdout)
    assert payload["best_verdict"] == "inconclusive"
    assert payload["round_outcome"] == "inconclusive"
    assert payload["status"] == "needs_next_round"
    assert payload["recommended_next_action"] == "next_round_or_close"
    assert "Attempt + verify closure missing" in payload["summary"]


def test_report_merge_surfaces_first_failing_unit_for_decomposition_runs(tmp_path: Path) -> None:
    reports_path = tmp_path / "reports.json"
    reports_path.write_text(
        json.dumps(
            {
                "session": {"op_name": "demo_op", "status": "running"},
                "symptom_kind": "numeric_mismatch",
                "strategy": "decomposition-first",
                "target_case": {"case_id": "small_bs_3079"},
                "decomposition_coverage": [
                    {
                        "unit_id": "copy_x_and_params",
                        "unit_kind": "fragment",
                        "case_id": "small_bs_3079",
                        "contract_level": "source-faithful",
                        "status": "passed",
                        "owner_round": 1,
                    },
                    {
                        "unit_id": "compute_mix_pre_post",
                        "unit_kind": "fragment",
                        "case_id": "small_bs_3079",
                        "contract_level": "source-faithful",
                        "status": "failed",
                        "owner_round": 2,
                    },
                ],
                "reports": [],
            }
        ),
        encoding="utf-8",
    )

    payload = json.loads(run_ok(REPORT_MERGE, "--reports", str(reports_path)).stdout)
    assert payload["strategy"] == "decomposition-first"
    assert payload["first_failing_unit"]["unit_id"] == "compute_mix_pre_post"
    assert payload["assembly_readiness"]["status"] == "not_ready"
    assert "compute_mix_pre_post" in payload["decomposition_summary_block"]


def test_closeout_lint_accepts_multi_agent_candidate_with_complete_round_ledger(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    merged_path = tmp_path / "merged.json"

    state_path.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "mode": "multi-agent",
                "session": {
                    "id": "pl-demo",
                    "op_name": "demo_op",
                    "started_at": "2026-04-20T00:00:00Z",
                    "updated_at": "2026-04-20T00:10:00Z",
                    "status": "running",
                },
                "symptom_kind": "numeric_mismatch",
                "memory_hits_used": [],
                "rounds": [
                    {
                        "round_index": 1,
                        "active_symptom_kind": "numeric_mismatch",
                        "initial_symptom_kind": "numeric_mismatch",
                        "round_goal": "localize first wrong region",
                        "scout_burst": {"summary": "first wrong region is post tail"},
                        "reclassification_history": [],
                        "hypothesis_set": [{"id": "H1", "title": "tail padding drift"}],
                        "wave1_result": "wave1 kept H1 alive",
                        "wave2_result": "wave2 produced a candidate patch",
                        "round_outcome": "inconclusive",
                        "next_round_action": "run_master_recheck",
                    }
                ],
                "execution_limits": {
                    "hypotheses_per_round": 5,
                    "attempts_per_hypothesis": 3,
                    "scouts_per_round": 5,
                    "initial_vanguards_per_hypothesis": 2,
                    "max_vanguards_per_hypothesis": 4,
                    "next_round_requires_new_evidence": True,
                },
            }
        ),
        encoding="utf-8",
    )
    merged_path.write_text(
        json.dumps(
            {
                "best_verdict": "candidate_fixed",
                "round_outcome": "inconclusive",
                "next_round_gate": "open_next_round_with_new_evidence",
                "recommended_next_action": "run_master_recheck",
            }
        ),
        encoding="utf-8",
    )

    result = run_cli(CLOSEOUT_LINT, "--state", str(state_path), "--merged-report", str(merged_path))
    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"


def test_closeout_lint_rejects_legacy_single_agent_state(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    merged_path = tmp_path / "merged.json"

    state_path.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "mode": "single-agent",
                "session": {
                    "id": "pl-demo",
                    "op_name": "demo_op",
                    "started_at": "2026-04-21T00:00:00Z",
                    "updated_at": "2026-04-21T00:10:00Z",
                    "status": "running",
                },
                "symptom_kind": "numeric_mismatch",
                "memory_hits_used": [],
                "rounds": [],
                "execution_limits": {
                    "hypotheses_per_round": 5,
                    "attempts_per_hypothesis": 3,
                    "scouts_per_round": 5,
                    "initial_vanguards_per_hypothesis": 2,
                    "max_vanguards_per_hypothesis": 4,
                    "next_round_requires_new_evidence": True,
                },
            }
        ),
        encoding="utf-8",
    )
    merged_path.write_text(
        json.dumps(
            {
                "best_verdict": "candidate_fixed",
                "round_outcome": "fixed",
                "recommended_next_action": "run_master_recheck",
            }
        ),
        encoding="utf-8",
    )

    result = run_cli(CLOSEOUT_LINT, "--state", str(state_path), "--merged-report", str(merged_path))
    assert result.returncode != 0
    assert "legacy single-agent state is no longer supported" in result.stderr


def test_closeout_lint_rejects_preflight_blocked_closeout(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    merged_path = tmp_path / "merged.json"

    state_path.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "mode": "multi-agent",
                "session": {
                    "id": "pl-demo",
                    "op_name": "demo_op",
                    "started_at": "2026-04-21T00:00:00Z",
                    "updated_at": "2026-04-21T00:10:00Z",
                    "status": "running",
                },
                "symptom_kind": "numeric_mismatch",
                "memory_hits_used": [],
                "rounds": [],
                "execution_limits": {
                    "hypotheses_per_round": 5,
                    "attempts_per_hypothesis": 3,
                    "scouts_per_round": 5,
                    "initial_vanguards_per_hypothesis": 2,
                    "max_vanguards_per_hypothesis": 4,
                    "next_round_requires_new_evidence": True,
                },
            }
        ),
        encoding="utf-8",
    )
    merged_path.write_text(
        json.dumps(
            {
                "best_verdict": "candidate_fixed",
                "round_outcome": "fixed",
                "recommended_next_action": "ready_to_close",
            }
        ),
        encoding="utf-8",
    )

    result = run_cli(CLOSEOUT_LINT, "--state", str(state_path), "--merged-report", str(merged_path))
    assert result.returncode != 0
    assert "preflight blocked or non-executed runs cannot close out as hunter" in result.stderr


def test_closeout_lint_requires_first_failing_unit_and_assembly_readiness_for_decomposition(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    merged_path = tmp_path / "merged.json"

    state_path.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "mode": "multi-agent",
                "strategy": "decomposition-first",
                "session": {
                    "id": "pl-demo",
                    "op_name": "demo_op",
                    "started_at": "2026-04-20T00:00:00Z",
                    "updated_at": "2026-04-20T00:10:00Z",
                    "status": "running",
                },
                "symptom_kind": "numeric_mismatch",
                "memory_hits_used": [],
                "target_case": {"case_id": "small_bs_3079"},
                "decomposition_coverage": [],
                "rounds": [
                    {
                        "round_index": 1,
                        "active_symptom_kind": "numeric_mismatch",
                        "initial_symptom_kind": "numeric_mismatch",
                        "round_goal": "find first failing unit",
                        "scout_burst": {"summary": "first wrong region points to fragment boundary"},
                        "reclassification_history": [],
                        "hypothesis_set": [{"id": "H1", "title": "upstream fragment drift"}],
                        "wave1_result": "wave1 narrowed to compute path",
                        "wave2_result": "wave2 still needs a failing unit",
                        "round_outcome": "inconclusive",
                        "next_round_action": "continue_decomposition",
                    }
                ],
                "execution_limits": {
                    "hypotheses_per_round": 5,
                    "attempts_per_hypothesis": 3,
                    "scouts_per_round": 5,
                    "initial_vanguards_per_hypothesis": 2,
                    "max_vanguards_per_hypothesis": 4,
                    "next_round_requires_new_evidence": True,
                },
            }
        ),
        encoding="utf-8",
    )
    merged_path.write_text(
        json.dumps(
            {
                "best_verdict": "candidate_fixed",
                "round_outcome": "inconclusive",
                "recommended_next_action": "run_master_recheck",
                "strategy": "decomposition-first",
                "assembly_readiness": {
                    "ready": False,
                    "status": "not_ready",
                    "reason": "coverage is still incomplete",
                    "target_case": "small_bs_3079",
                },
            }
        ),
        encoding="utf-8",
    )

    result = run_cli(CLOSEOUT_LINT, "--state", str(state_path), "--merged-report", str(merged_path))
    assert result.returncode != 0
    assert "decomposition-first closeout requires decomposition coverage" in result.stderr
    assert "first failing unit must be recorded" in result.stderr
    assert "decomposition-first closeout requires assembly readiness to reach ready_to_assemble" in result.stderr


def test_closeout_lint_accepts_ready_to_assemble_decomposition_closeout(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    merged_path = tmp_path / "merged.json"

    state_path.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "mode": "multi-agent",
                "strategy": "decomposition-first",
                "session": {
                    "id": "pl-demo",
                    "op_name": "demo_op",
                    "started_at": "2026-04-20T00:00:00Z",
                    "updated_at": "2026-04-20T00:10:00Z",
                    "status": "running",
                },
                "symptom_kind": "numeric_mismatch",
                "memory_hits_used": [],
                "target_case": {"case_id": "small_bs_3079"},
                "decomposition_coverage": [
                    {
                        "unit_id": "copy_x_and_params",
                        "unit_kind": "fragment",
                        "case_id": "small_bs_3079",
                        "contract_level": "source-faithful",
                        "status": "passed",
                        "owner_round": 1,
                    },
                    {
                        "unit_id": "compute_mix_pre_post",
                        "unit_kind": "fragment",
                        "case_id": "small_bs_3079",
                        "contract_level": "source-faithful",
                        "status": "passed",
                        "owner_round": 2,
                    },
                ],
                "rounds": [
                    {
                        "round_index": 2,
                        "active_symptom_kind": "numeric_mismatch",
                        "initial_symptom_kind": "numeric_mismatch",
                        "round_goal": "finish decomposition coverage",
                        "scout_burst": {"summary": "all target units now pass"},
                        "reclassification_history": [],
                        "hypothesis_set": [{"id": "H2", "title": "tail path fully validated"}],
                        "wave1_result": "wave1 cleared remaining unit coverage",
                        "wave2_result": "wave2 promoted assembly readiness",
                        "round_outcome": "fixed",
                        "next_round_action": "run_master_recheck",
                    }
                ],
                "execution_limits": {
                    "hypotheses_per_round": 5,
                    "attempts_per_hypothesis": 3,
                    "scouts_per_round": 5,
                    "initial_vanguards_per_hypothesis": 2,
                    "max_vanguards_per_hypothesis": 4,
                    "next_round_requires_new_evidence": True,
                },
            }
        ),
        encoding="utf-8",
    )
    merged_path.write_text(
        json.dumps(
            {
                "best_verdict": "candidate_fixed",
                "round_outcome": "fixed",
                "recommended_next_action": "run_master_recheck",
                "strategy": "decomposition-first",
                "target_case": {"case_id": "small_bs_3079"},
                "first_failing_unit": {},
                "assembly_readiness": {
                    "ready": True,
                    "status": "ready_to_assemble",
                    "reason": "key units passed for the target case",
                    "target_case": "small_bs_3079",
                },
            }
        ),
        encoding="utf-8",
    )

    result = run_cli(CLOSEOUT_LINT, "--state", str(state_path), "--merged-report", str(merged_path))
    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"


def test_closeout_lint_rejects_confirmed_closeout_without_recheck(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    merged_path = tmp_path / "merged.json"

    state_path.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "mode": "multi-agent",
                "session": {
                    "id": "pl-demo",
                    "op_name": "demo_op",
                    "started_at": "2026-04-20T00:00:00Z",
                    "updated_at": "2026-04-20T00:10:00Z",
                    "status": "running",
                },
                "symptom_kind": "hang_timeout",
                "memory_hits_used": [],
                "rounds": [
                    {
                        "round_index": 1,
                        "active_symptom_kind": "hang_timeout",
                        "initial_symptom_kind": "hang_timeout",
                        "round_goal": "remove stall",
                        "scout_burst": {"summary": "stall confirmed after launch"},
                        "reclassification_history": [],
                        "hypothesis_set": [{"id": "H1", "title": "queue drain"}],
                        "wave1_result": "wave1 identified queue drain fix",
                        "wave2_result": "wave2 reported clean runtime",
                        "round_outcome": "fixed",
                        "next_round_action": "ready_to_close",
                    }
                ],
                "execution_limits": {
                    "hypotheses_per_round": 5,
                    "attempts_per_hypothesis": 3,
                    "scouts_per_round": 5,
                    "initial_vanguards_per_hypothesis": 2,
                    "max_vanguards_per_hypothesis": 4,
                    "next_round_requires_new_evidence": True,
                },
            }
        ),
        encoding="utf-8",
    )
    merged_path.write_text(
        json.dumps(
            {
                "best_verdict": "confirmed_unblocked",
                "round_outcome": "fixed",
                "next_round_gate": "ready_to_close",
                "recommended_next_action": "memory_write_pattern",
            }
        ),
        encoding="utf-8",
    )

    result = run_cli(CLOSEOUT_LINT, "--state", str(state_path), "--merged-report", str(merged_path))
    assert result.returncode != 0
    assert "confirmed verdict requires clean recheck evidence" in result.stderr


def test_end_to_end_merge_output_matches_session_report_shape(tmp_path: Path) -> None:
    source = tmp_path / "target"
    write_fake_operator_project(source, run_mode="ok", with_verify=True)
    state_path = tmp_path / "output" / "session" / "state.json"

    run_ok(
        STATE_CLI,
        "init",
        "--state-path",
        str(state_path),
        "--op-name",
        "demo_op",
        "--symptom-kind",
        "numeric_mismatch",
    )
    prepare = json.loads(
        run_ok(
            WORKSPACE_HELPER,
            "prepare",
            "--source",
            str(source),
            "--workspace-root",
            str(tmp_path / "workspaces"),
            "--round-id",
            "R1",
            "--hypothesis-id",
            "H1",
        ).stdout
    )
    workspace = Path(prepare["workspace"])
    recheck = json.loads(
        run_ok(
            RECHECK_RUNNER,
            "--workspace",
            str(workspace),
            "--symptom-kind",
            "numeric_mismatch",
            "--build-cmd",
            "bash build.sh",
            "--run-cmd",
            "bash run.sh",
            "--verify-cmd",
            "python3 verify.py",
            "--required-output",
            "output/result.txt",
        ).stdout
    )

    reports_path = tmp_path / "reports.json"
    reports_path.write_text(
        json.dumps(
            {
                "session": json.loads(state_path.read_text(encoding="utf-8"))["session"],
                "symptom_kind": "numeric_mismatch",
                "reports": [
                    {
                        "hypothesis_id": "H1",
                        "title": "Verify clean workspace fix",
                        "verdict": recheck["confidence"],
                        "summary": "master recheck passed",
                        "evidence": ["output/session/R1/H1/recheck_report.json"],
                        "next_step": "write memory pattern and close session",
                    },
                    {
                        "hypothesis_id": "H2",
                        "title": "Wrong tiling theory",
                        "verdict": "refuted",
                        "summary": "DumpTensor disproved the tiling mismatch theory",
                        "evidence": ["output/session/R1/H2/attempt1.log"],
                        "next_step": "keep as counter-example guidance",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    merge = json.loads(run_ok(REPORT_MERGE, "--reports", str(reports_path)).stdout)
    assert merge["best_verdict"] == "confirmed_fixed"
    assert merge["status"] == "ready_to_close"
    assert merge["recommended_next_action"] == "memory_write_pattern"
    assert merge["session"]["op_name"] == "demo_op"
    assert merge["symptom_kind"] == "numeric_mismatch"
    assert merge["summary"]
    assert merge["refuted_reports"][0]["hypothesis_id"] == "H2"
    assert "counter-example guidance" in "\n".join(merge["next_steps"])
