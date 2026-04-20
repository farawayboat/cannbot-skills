#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


VERDICT_ORDER = {
    "confirmed_fixed": 4,
    "confirmed_unblocked": 3,
    "candidate_fixed": 2,
    "inconclusive": 1,
    "refuted": 0,
}
VERDICT_ALIASES = {
    "fixed": "candidate_fixed",
    "not_fixed": "refuted",
    "blocked": "inconclusive",
    "needs_more_evidence": "inconclusive",
}
ALLOWED_VERDICTS = frozenset(VERDICT_ORDER)
CLOSURE_VERDICTS = frozenset({"candidate_fixed", "confirmed_fixed", "confirmed_unblocked"})


def load_payload(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("reports payload must be a JSON object")
    return payload


def normalize_verdict(verdict: Any) -> str:
    raw = str(verdict or "").strip()
    normalized = VERDICT_ALIASES.get(raw, raw)
    if normalized not in ALLOWED_VERDICTS:
        raise ValueError(f"unknown verdict: {raw}")
    return normalized


def normalize_reports(items: Any) -> list[dict[str, Any]]:
    if not isinstance(items, list):
        raise ValueError("reports must be an array")
    reports: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("each report must be an object")
        report = dict(item)
        report["verdict"] = normalize_verdict(report.get("verdict"))
        report = enforce_attempt_verify_closure(report)
        reports.append(report)
    return reports


def enforce_attempt_verify_closure(report: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(report)
    role = str(normalized.get("agent_role") or "").strip()
    verdict = str(normalized.get("verdict") or "inconclusive")
    if role != "vanguard_hound" or verdict not in CLOSURE_VERDICTS:
        return normalized

    attempts = normalized.get("attempts")
    attempt_verify_result = str(normalized.get("attempt_verify_result") or "").strip()
    if isinstance(attempts, list) and attempts and attempt_verify_result:
        return normalized

    summary = str(normalized.get("summary") or "").strip()
    suffix = "Attempt + verify closure missing; downgraded to inconclusive."
    normalized["verdict"] = "inconclusive"
    normalized["summary"] = f"{summary} {suffix}".strip()
    normalized["round_recommendation"] = str(
        normalized.get("round_recommendation") or "complete attempt + verify before closeout"
    )
    normalized["next_step"] = str(normalized.get("next_step") or "complete attempt + verify before closeout")
    return normalized


def partition_reports(reports: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    scouts: list[dict[str, Any]] = []
    hounds: list[dict[str, Any]] = []
    others: list[dict[str, Any]] = []
    for report in reports:
        role = str(report.get("agent_role") or "vanguard_hound")
        if role == "scout_falcon":
            scouts.append(report)
        elif role == "vanguard_hound":
            hounds.append(report)
        else:
            others.append(report)
    return scouts, hounds, others


def dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            ordered.append(item)
    return ordered


def choose_best_report(reports: list[dict[str, Any]]) -> dict[str, Any]:
    if not reports:
        return {
            "hypothesis_id": "",
            "title": "",
            "verdict": "inconclusive",
            "summary": "No child reports were available.",
        }
    return max(
        reports,
        key=lambda item: (
            VERDICT_ORDER.get(str(item.get("verdict")), -1),
            str(item.get("hypothesis_id", "")),
        ),
    )


def classify_next_action(best_verdict: str) -> tuple[str, str]:
    if best_verdict == "confirmed_fixed":
        return "ready_to_close", "memory_write_pattern"
    if best_verdict == "confirmed_unblocked":
        return "ready_to_close", "memory_write_pattern"
    if best_verdict == "candidate_fixed":
        return "awaiting_master_recheck", "run_master_recheck"
    return "needs_next_round", "next_round_or_close"


def build_summary(best: dict[str, Any], refuted_count: int) -> str:
    verdict = str(best.get("verdict", "inconclusive"))
    hypothesis_id = str(best.get("hypothesis_id", ""))
    title = str(best.get("title") or "")
    summary = str(best.get("summary") or "").strip()
    subject = f"{hypothesis_id}: {title}".strip(": ")
    if subject:
        return f"Best verdict `{verdict}` from {subject}. {summary} Refuted hypotheses: {refuted_count}."
    return f"Best verdict `{verdict}`. {summary} Refuted hypotheses: {refuted_count}."


def build_bullet_block(items: list[str], empty_message: str) -> str:
    if not items:
        return f"- {empty_message}"
    return "\n".join(f"- {item}" for item in items)


def normalize_decomposition_coverage(items: Any) -> list[dict[str, Any]]:
    if not isinstance(items, list):
        return []

    coverage: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        entry = dict(item)
        entry["unit_id"] = str(entry.get("unit_id") or "").strip()
        entry["unit_kind"] = str(entry.get("unit_kind") or "").strip()
        entry["case_id"] = str(entry.get("case_id") or "").strip()
        entry["contract_level"] = str(entry.get("contract_level") or "").strip()
        entry["status"] = str(entry.get("status") or "untested").strip().lower() or "untested"
        entry["evidence_ref"] = str(entry.get("evidence_ref") or "").strip()
        owner_round = entry.get("owner_round")
        if isinstance(owner_round, str) and owner_round.isdigit():
            entry["owner_round"] = int(owner_round)
        coverage.append(entry)
    return coverage


def _format_unit(entry: dict[str, Any]) -> str:
    bits = [
        str(entry.get("unit_id") or "").strip(),
        str(entry.get("unit_kind") or "").strip(),
        str(entry.get("case_id") or "").strip(),
    ]
    bits = [bit for bit in bits if bit]
    if not bits:
        return "unit"

    label = " / ".join(bits)
    contract_level = str(entry.get("contract_level") or "").strip()
    status = str(entry.get("status") or "").strip()
    details: list[str] = []
    if contract_level:
        details.append(contract_level)
    if status:
        details.append(status)
    owner_round = entry.get("owner_round")
    if owner_round not in (None, ""):
        details.append(f"round {owner_round}")
    evidence_ref = str(entry.get("evidence_ref") or "").strip()
    if evidence_ref:
        details.append(f"evidence: {evidence_ref}")
    if details:
        return f"{label} ({'; '.join(details)})"
    return label


def choose_first_by_status(coverage: list[dict[str, Any]], status: str) -> dict[str, Any]:
    for item in coverage:
        if str(item.get("status") or "").strip().lower() == status:
            return item
    return {}


def choose_all_passed_prefix(coverage: list[dict[str, Any]]) -> list[dict[str, Any]]:
    prefix: list[dict[str, Any]] = []
    for item in coverage:
        if str(item.get("status") or "").strip().lower() == "passed":
            prefix.append(item)
            continue
        break
    return prefix


def choose_blocked_units(coverage: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [item for item in coverage if str(item.get("status") or "").strip().lower() == "blocked"]


def choose_synthetic_risks(coverage: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        item
        for item in coverage
        if str(item.get("contract_level") or "").strip().lower() == "synthetic stand-in"
    ]


def build_decomposition_summary_block(
    strategy: str,
    target_case: Any,
    coverage: list[dict[str, Any]],
    first_failing_unit: dict[str, Any],
    first_untested_unit: dict[str, Any],
    all_passed_prefix: list[dict[str, Any]],
    blocked_units: list[dict[str, Any]],
) -> str:
    if strategy != "decomposition-first":
        return "- Decomposition-first strategy not active in this session."

    target_case_obj = target_case if isinstance(target_case, dict) else {}
    case_id = str(target_case_obj.get("case_id") or "").strip()
    lines = [
        f"- Target case: {case_id or 'missing'}",
        f"- Coverage entries: {len(coverage)}",
        f"- First failing unit: {_format_unit(first_failing_unit) if first_failing_unit else 'none recorded'}",
        f"- First untested unit: {_format_unit(first_untested_unit) if first_untested_unit else 'none recorded'}",
        f"- All-passed prefix: {', '.join(item.get('unit_id', '') for item in all_passed_prefix) if all_passed_prefix else 'none'}",
        f"- Blocked units: {', '.join(item.get('unit_id', '') for item in blocked_units) if blocked_units else 'none'}",
    ]
    return "\n".join(lines)


def build_assembly_readiness(
    strategy: str,
    target_case: Any,
    coverage: list[dict[str, Any]],
    first_failing_unit: dict[str, Any],
    first_untested_unit: dict[str, Any],
    blocked_units: list[dict[str, Any]],
    synthetic_risks: list[dict[str, Any]],
) -> dict[str, Any]:
    target_case_obj = target_case if isinstance(target_case, dict) else {}
    case_id = str(target_case_obj.get("case_id") or "").strip()
    passed_units = [item for item in coverage if str(item.get("status") or "").strip().lower() == "passed"]
    ready = (
        strategy == "decomposition-first"
        and bool(case_id)
        and bool(coverage)
        and not blocked_units
        and not first_failing_unit
        and not first_untested_unit
        and bool(passed_units)
    )
    if not ready:
        if strategy != "decomposition-first":
            reason = "decomposition-first strategy is not active"
        elif not case_id:
            reason = "target case is missing"
        elif not coverage:
            reason = "decomposition coverage is missing"
        elif first_failing_unit:
            reason = f"first failing unit remains open: {first_failing_unit.get('unit_id', '')}"
        elif first_untested_unit:
            reason = f"untested unit remains open: {first_untested_unit.get('unit_id', '')}"
        elif blocked_units:
            reason = f"blocked units remain: {', '.join(str(item.get('unit_id') or '') for item in blocked_units if item.get('unit_id'))}"
        else:
            reason = "no passed units are available for assembly"
    else:
        reason = "key units passed for the target case"

    return {
        "ready": ready,
        "status": "ready_to_assemble" if ready else "not_ready",
        "reason": reason,
        "target_case": case_id,
        "passed_units": passed_units,
        "blocked_units": blocked_units,
        "synthetic_risks": synthetic_risks,
        "first_failing_unit": first_failing_unit,
        "first_untested_unit": first_untested_unit,
    }


def build_assembly_readiness_block(assembly_readiness: dict[str, Any]) -> str:
    ready = bool(assembly_readiness.get("ready"))
    reason = str(assembly_readiness.get("reason") or "").strip()
    target_case = str(assembly_readiness.get("target_case") or "").strip()
    passed_units = assembly_readiness.get("passed_units") or []
    blocked_units = assembly_readiness.get("blocked_units") or []
    synthetic_risks = assembly_readiness.get("synthetic_risks") or []
    first_failing_unit = assembly_readiness.get("first_failing_unit") or {}
    first_untested_unit = assembly_readiness.get("first_untested_unit") or {}

    lines = [
        f"- Ready to assemble: {'yes' if ready else 'no'}",
        f"- Target case: {target_case or 'missing'}",
        f"- Reason: {reason or 'not recorded'}",
        f"- Passed units: {', '.join(item.get('unit_id', '') for item in passed_units) if passed_units else 'none'}",
        f"- Blocked units: {', '.join(item.get('unit_id', '') for item in blocked_units) if blocked_units else 'none'}",
        f"- Synthetic stand-in risks: {', '.join(_format_unit(item) for item in synthetic_risks) if synthetic_risks else 'none'}",
        f"- First failing unit: {_format_unit(first_failing_unit) if first_failing_unit else 'none recorded'}",
        f"- First untested unit: {_format_unit(first_untested_unit) if first_untested_unit else 'none recorded'}",
    ]
    return "\n".join(lines)


def build_refuted_reports_block(refuted_reports: list[dict[str, Any]]) -> str:
    if not refuted_reports:
        return "- No refuted hypotheses in this round."

    lines: list[str] = []
    for report in refuted_reports:
        evidence = report.get("evidence") or []
        evidence_text = ", ".join(str(item) for item in evidence) if isinstance(evidence, list) and evidence else "none"
        lines.append(
            f"- {report.get('hypothesis_id', '')}: {report.get('summary', '')} (evidence: {evidence_text})".rstrip()
        )
    return "\n".join(lines)


def build_scout_summary(scout_reports: list[dict[str, Any]]) -> str:
    if not scout_reports:
        return "No scout reports were available."

    lines: list[str] = []
    for report in scout_reports:
        hypothesis_id = str(report.get("hypothesis_id", ""))
        summary = str(report.get("summary") or "").strip()
        recommendation = str(report.get("round_recommendation") or report.get("next_step") or "").strip()
        parts = [part for part in (hypothesis_id, summary) if part]
        line = ": ".join(parts) if len(parts) > 1 else (parts[0] if parts else "Scout report")
        if recommendation:
            line = f"{line} (recommendation: {recommendation})"
        lines.append(line)
    return " ".join(lines)


def _extract_reclassification_target(initial_symptom: str, scout_reports: list[dict[str, Any]]) -> tuple[str, str]:
    for report in scout_reports:
        reason = str(report.get("summary") or report.get("round_recommendation") or "").strip()
        candidates = [
            report.get("reclassified_symptom_kind"),
            report.get("symptom_kind"),
            report.get("active_symptom_kind"),
        ]
        for candidate in candidates:
            target = str(candidate or "").strip()
            if target and target != initial_symptom:
                return target, reason

        recommendation = str(report.get("round_recommendation") or "").strip()
        match = re.search(r"reclassif(?:y|ication)(?:\s+symptom)?(?:\s+(?:to|as))?\s+([A-Za-z0-9_-]+)", recommendation, re.I)
        if match:
            return match.group(1), reason or recommendation
        match = re.search(r"reclassif(?:y|ication)(?:\s+to|\s+as)?\s+([A-Za-z0-9_-]+)", reason, re.I)
        if match:
            return match.group(1), reason
    return "", ""


def build_symptom_reclassification(initial_symptom: str, scout_reports: list[dict[str, Any]]) -> str:
    target, reason = _extract_reclassification_target(initial_symptom, scout_reports)
    if target:
        return "reclassify"
    return "continue_current_symptom"


def build_symptom_reclassification_block(initial_symptom: str, scout_reports: list[dict[str, Any]]) -> str:
    target, reason = _extract_reclassification_target(initial_symptom, scout_reports)
    if target:
        detail = f"{initial_symptom} -> {target}"
        if reason:
            detail = f"{detail}: {reason}"
        return f"- reclassify ({detail})"
    return "- continue_current_symptom"


def build_reclassification_history_block(
    initial_symptom: str, scout_reports: list[dict[str, Any]], refuted_reports: list[dict[str, Any]]
) -> str:
    lines: list[str] = []
    symptom_block = build_symptom_reclassification_block(initial_symptom, scout_reports)
    if symptom_block and symptom_block != "- continue_current_symptom":
        lines.append(symptom_block)
    refuted_block = build_refuted_reports_block(refuted_reports)
    if refuted_block and refuted_block != "- No refuted hypotheses in this round.":
        lines.append(refuted_block)
    if not lines:
        return "- No reclassification history recorded."
    return "\n".join(lines)


def build_attempted_patches(hound_reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    attempts: list[dict[str, Any]] = []
    for report in hound_reports:
        report_attempts = report.get("attempts")
        if isinstance(report_attempts, list) and report_attempts:
            source_attempts = [item for item in report_attempts if isinstance(item, dict)]
        else:
            source_attempts = [None]

        for attempt in source_attempts:
            attempt_index = int((attempt or {}).get("attempt_index") or report.get("round_index") or len(attempts) + 1)
            summary = str((attempt or {}).get("summary") or report.get("patch_summary") or report.get("summary") or "").strip()
            diff_ref = str((attempt or {}).get("diff_ref") or report.get("diff_ref") or "").strip()
            changed_files_source = (attempt or {}).get("changed_files") or report.get("files_changed") or []
            changed_files = dedupe_preserve_order([str(item) for item in changed_files_source if item])
            attempts.append(
                {
                    "hypothesis_id": str(report.get("hypothesis_id", "")),
                    "agent_role": str(report.get("agent_role") or "vanguard_hound"),
                    "round_index": report.get("round_index"),
                    "attempt_index": attempt_index,
                    "summary": summary,
                    "diff_ref": diff_ref,
                    "verdict": normalize_verdict((attempt or {}).get("verdict") or report.get("verdict")),
                    "changed_files": changed_files,
                }
            )
    return attempts


def build_attempted_patches_block(attempted_patches: list[dict[str, Any]]) -> str:
    if not attempted_patches:
        return "- No attempted patches were recorded."

    lines: list[str] = []
    for item in attempted_patches:
        changed_files = item.get("changed_files") or []
        detail_bits = []
        if item.get("diff_ref"):
            detail_bits.append(f"diff: {item['diff_ref']}")
        if changed_files:
            detail_bits.append(f"files: {', '.join(str(x) for x in changed_files)}")
        suffix = f" ({'; '.join(detail_bits)})" if detail_bits else ""
        lines.append(
            f"- {item.get('hypothesis_id', '')} attempt {item.get('attempt_index', '')}: {item.get('summary', '')} "
            f"[{item.get('verdict', '')}]{suffix}".rstrip()
        )
    return "\n".join(lines)


def build_verify_results(hound_reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for report in hound_reports:
        results.append(
            {
                "hypothesis_id": str(report.get("hypothesis_id", "")),
                "agent_role": str(report.get("agent_role") or "vanguard_hound"),
                "round_index": report.get("round_index"),
                "verdict": normalize_verdict(report.get("verdict")),
                "result": str(report.get("attempt_verify_result") or report.get("verify_result") or report.get("summary") or "").strip(),
                "patch_summary": str(report.get("patch_summary") or "").strip(),
            }
        )
    return results


def build_verify_results_block(verify_results: list[dict[str, Any]]) -> str:
    if not verify_results:
        return "- No verify results were recorded."

    lines: list[str] = []
    for item in verify_results:
        lines.append(
            f"- {item.get('hypothesis_id', '')}: {item.get('result', '')} [{item.get('verdict', '')}]".rstrip()
        )
    return "\n".join(lines)


def merge_reports(payload: dict[str, Any]) -> dict[str, Any]:
    reports = normalize_reports(payload.get("reports", []))
    scout_reports, hound_reports, other_reports = partition_reports(reports)
    analysis_reports = hound_reports or other_reports or scout_reports or reports
    best = choose_best_report(analysis_reports)
    best_verdict = str(best.get("verdict", "inconclusive"))
    status, recommended_next_action = classify_next_action(best_verdict)
    refuted_reports = [report for report in analysis_reports if report.get("verdict") == "refuted"]
    scout_summary = build_scout_summary(scout_reports)
    symptom_reclassification = build_symptom_reclassification(str(payload.get("symptom_kind", "")), scout_reports)
    attempted_patches = build_attempted_patches(hound_reports)
    verify_results = build_verify_results(hound_reports)
    strategy = str(payload.get("strategy") or "whole-op").strip() or "whole-op"
    target_case = payload.get("target_case") if isinstance(payload.get("target_case"), dict) else {}
    decomposition_coverage = normalize_decomposition_coverage(payload.get("decomposition_coverage", []))
    first_failing_unit = choose_first_by_status(decomposition_coverage, "failed")
    first_untested_unit = choose_first_by_status(decomposition_coverage, "untested")
    all_passed_prefix = choose_all_passed_prefix(decomposition_coverage)
    blocked_units = choose_blocked_units(decomposition_coverage)
    synthetic_risks = choose_synthetic_risks(decomposition_coverage)
    assembly_readiness = build_assembly_readiness(
        strategy,
        target_case,
        decomposition_coverage,
        first_failing_unit,
        first_untested_unit,
        blocked_units,
        synthetic_risks,
    )

    round_outcome = "inconclusive"
    if symptom_reclassification == "reclassify":
        round_outcome = "reclassify"
    elif best_verdict in {"confirmed_fixed", "confirmed_unblocked"}:
        round_outcome = "fixed"
    elif best_verdict == "refuted":
        round_outcome = "refuted"

    next_round_gate = {
        "fixed": "ready_to_close",
        "reclassify": "restart_from_classify",
        "refuted": "open_next_round_with_new_evidence",
        "inconclusive": "open_next_round_with_new_evidence",
    }[round_outcome]

    if round_outcome == "fixed":
        status = "ready_to_close"
        recommended_next_action = "memory_write_pattern"
    elif round_outcome == "reclassify":
        status = "needs_next_round"
        recommended_next_action = "restart_from_classify"
    elif round_outcome == "refuted":
        status = "needs_next_round"
        recommended_next_action = "open_next_round_with_new_evidence"

    next_steps = dedupe_preserve_order(
        [str(best.get("next_step") or "")]
        + [str(report.get("next_step") or "") for report in refuted_reports]
        + [str(report.get("next_step") or report.get("round_recommendation") or "") for report in scout_reports]
    )

    return {
        "session": payload.get("session", {}),
        "symptom_kind": payload.get("symptom_kind", ""),
        "strategy": strategy,
        "target_case": target_case,
        "decomposition_coverage": decomposition_coverage,
        "first_failing_unit": first_failing_unit,
        "first_untested_unit": first_untested_unit,
        "all_passed_prefix": all_passed_prefix,
        "blocked_units": blocked_units,
        "assembly_readiness": assembly_readiness,
        "status": status,
        "best_verdict": best_verdict,
        "best_hypothesis_id": str(best.get("hypothesis_id", "")),
        "best_report": best,
        "summary": build_summary(best, len(refuted_reports)),
        "recommended_next_action": recommended_next_action,
        "scout_reports": scout_reports,
        "hound_reports": hound_reports,
        "scout_summary": scout_summary,
        "scout_summary_block": build_bullet_block([scout_summary], "No scout reports were available."),
        "symptom_reclassification": symptom_reclassification,
        "symptom_reclassification_block": build_symptom_reclassification_block(str(payload.get("symptom_kind", "")), scout_reports),
        "reclassification_history_block": build_reclassification_history_block(
            str(payload.get("symptom_kind", "")), scout_reports, refuted_reports
        ),
        "attempted_patches": attempted_patches,
        "attempted_patches_block": build_attempted_patches_block(attempted_patches),
        "verify_results": verify_results,
        "verify_results_block": build_verify_results_block(verify_results),
        "decomposition_summary_block": build_decomposition_summary_block(
            strategy,
            target_case,
            decomposition_coverage,
            first_failing_unit,
            first_untested_unit,
            all_passed_prefix,
            blocked_units,
        ),
        "assembly_readiness_block": build_assembly_readiness_block(assembly_readiness),
        "round_outcome": round_outcome,
        "next_round_gate": next_round_gate,
        "next_steps": next_steps,
        "next_steps_block": build_bullet_block(next_steps, "No further guidance recorded."),
        "refuted_ids": [str(report.get("hypothesis_id", "")) for report in refuted_reports],
        "refuted_reports": refuted_reports,
        "refuted_reports_block": build_refuted_reports_block(refuted_reports),
        "reports": reports,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Merge precision hunter child reports")
    parser.add_argument("--reports", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        merged = merge_reports(load_payload(args.reports))
    except ValueError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1

    rendered = json.dumps(merged, ensure_ascii=False, indent=2) + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
