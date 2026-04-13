#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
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
        reports.append(report)
    return reports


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
        return "ready_to_close", "master_recheck_complete"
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


def merge_reports(payload: dict[str, Any]) -> dict[str, Any]:
    reports = normalize_reports(payload.get("reports", []))
    best = choose_best_report(reports)
    best_verdict = str(best.get("verdict", "inconclusive"))
    status, recommended_next_action = classify_next_action(best_verdict)
    refuted_reports = [report for report in reports if report.get("verdict") == "refuted"]

    next_steps = dedupe_preserve_order(
        [str(best.get("next_step") or "")]
        + [str(report.get("next_step") or "") for report in refuted_reports]
    )

    return {
        "session": payload.get("session", {}),
        "symptom_kind": payload.get("symptom_kind", ""),
        "status": status,
        "best_verdict": best_verdict,
        "best_hypothesis_id": str(best.get("hypothesis_id", "")),
        "best_report": best,
        "summary": build_summary(best, len(refuted_reports)),
        "recommended_next_action": recommended_next_action,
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
