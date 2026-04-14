#!/usr/bin/env python3
"""Regression checks for kernel_direct_invoke.md workflow invariants.

These tests lock the workflow contract that currently regressed:
- the delegated design branch must rejoin at D2.5, not jump straight to D3
- the workflow must declare workflow_state.json and direct-mode gates
- the workflow must not claim fragment handling is identical to new_operator
"""

import re
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
WORKFLOW_PATH = (
    REPO_ROOT
    / "teams"
    / "ascendc-fusion-ops-team"
    / "references"
    / "workflows"
    / "kernel_direct_invoke.md"
)


def _load_workflow_text() -> str:
    assert WORKFLOW_PATH.exists(), f"Missing workflow file: {WORKFLOW_PATH}"
    return WORKFLOW_PATH.read_text(encoding="utf-8")


def _extract_section(text: str, heading_line: str) -> str:
    lines = text.splitlines()
    try:
        start_index = lines.index(heading_line)
    except ValueError as exc:
        raise AssertionError(f"Missing section heading: {heading_line}") from exc

    level = len(heading_line) - len(heading_line.lstrip("#"))
    body: list[str] = []

    for line in lines[start_index + 1 :]:
        if line.startswith("#"):
            next_level = len(line) - len(line.lstrip("#"))
            if next_level <= level:
                break
        body.append(line)

    return "\n".join(body)


def _code_blocks(text: str) -> list[str]:
    return re.findall(r"```(?:[\w+-]+)?\n(.*?)```", text, re.DOTALL)


def _workflow_has_command(text: str, pattern: str) -> bool:
    return any(re.search(pattern, block) for block in _code_blocks(text))


def test_d2_delegated_rejoins_at_d2_5_and_not_directly_d3() -> None:
    text = _load_workflow_text()
    delegated = _extract_section(text, "## D2-delegated：委托设计模式")

    delegated_lines = [line.strip() for line in delegated.splitlines() if line.strip()]
    d2_qc_line = next((i for i, line in enumerate(delegated_lines) if "D2-QC" in line), -1)
    assert d2_qc_line != -1, "Delegated design branch must rejoin at D2-QC before D2.5"

    d2_5_line = next((i for i, line in enumerate(delegated_lines) if "D2.5" in line), -1)
    assert d2_5_line != -1, "Delegated design branch must rejoin at D2.5"
    assert d2_qc_line < d2_5_line, "Delegated design branch must rejoin at D2-QC before D2.5"

    d3_line = next((i for i, line in enumerate(delegated_lines) if "D3" in line), -1)
    assert d3_line == -1 or d2_5_line < d3_line, (
        "Delegated design branch must not route to D3 before D2.5"
    )


def test_workflow_declares_state_file_command() -> None:
    text = _load_workflow_text()

    assert _workflow_has_command(
        text,
        r"--state-file\s+output/\{op_name\}/workflow_state\.json",
    ), (
        "Workflow must declare workflow_state.json in gate/state commands"
    )


def test_workflow_defines_d2_qc_section() -> None:
    text = _load_workflow_text()

    assert re.search(r"^##+\s+D2-QC[:：]", text, re.MULTILINE), (
        "Workflow must define an explicit D2-QC section for delegated re-entry"
    )


def test_workflow_declares_spec_confirmation_flag_command() -> None:
    text = _load_workflow_text()

    assert _workflow_has_command(text, r"--flag\s+spec_user_confirmed\b"), (
        "Workflow must record spec_user_confirmed via gate.state confirm"
    )


def test_workflow_declares_design_confirmation_flag_command() -> None:
    text = _load_workflow_text()

    assert _workflow_has_command(text, r"--flag\s+design_user_confirmed\b"), (
        "Workflow must record design_user_confirmed via gate.state confirm"
    )


def test_workflow_declares_cross_review_confirmation_command() -> None:
    text = _load_workflow_text()

    assert _workflow_has_command(text, r"confirm-cross-review"), (
        "Workflow must use a dedicated state command to confirm cross review PASS"
    )


def test_workflow_declares_fragment_mode_flag_command() -> None:
    text = _load_workflow_text()

    assert _workflow_has_command(text, r"derive-fragment-mode"), (
        "Workflow must derive fragment_mode from design.md via gate.state"
    )


def test_workflow_declares_fragment_mode_requires_fragment_table() -> None:
    text = _load_workflow_text()
    fragment_mode_section = _extract_section(text, "## D4.5：分段开发模式判定")

    assert "Kernel Decomposition" in fragment_mode_section
    assert "Fragment Table" in fragment_mode_section, (
        "Workflow must document fragment_mode as requiring a valid Fragment Table"
    )


def test_workflow_declares_post_fragment_batch_gate_command() -> None:
    text = _load_workflow_text()

    assert _workflow_has_command(text, r"--gate\s+post_fragment_batch\b"), (
        "Workflow must declare post_fragment_batch gate command"
    )


def test_workflow_declares_post_compile_direct_gate_command() -> None:
    text = _load_workflow_text()

    assert _workflow_has_command(text, r"--gate\s+post_compile_direct\b"), (
        "Workflow must declare post_compile_direct gate command"
    )


def test_fragment_step_is_not_described_as_identical_to_new_operator() -> None:
    text = _load_workflow_text()
    fragment = _extract_section(text, "### D4.5b：并行 Fragment 开发与验证")

    assert not re.search(r"new_operator\.md.*完全相同|完全相同.*new_operator\.md", fragment), (
        "Fragment workflow must be defined locally, not declared identical to new_operator.md"
    )


def test_fragment_batch_section_mentions_all_fragments_passed_flag() -> None:
    text = _load_workflow_text()
    fragment = _extract_section(text, "### D4.5b：并行 Fragment 开发与验证")

    assert "all_fragments_passed=true" in fragment, (
        "Workflow must document that post_fragment_batch writes all_fragments_passed=true"
    )


def test_workflow_uses_d2_confirm_step_name_consistently() -> None:
    text = _load_workflow_text()

    assert "D2.6" not in text


def test_d6_tester_prompt_requires_standardized_verify_output_and_freshness_guard() -> None:
    text = _load_workflow_text()
    tester = _extract_section(text, "## D6：Tester 调度")

    assert "标准化输出" in tester or "Verification PASSED/FAILED" in tester, (
        "D6 tester prompt must preserve the D7 standardized verify_result.py output schema"
    )
    assert "新鲜" in tester or "stale" in tester or "旧" in tester, (
        "D6 tester prompt must require freshness checks for output/output_*.bin"
    )
