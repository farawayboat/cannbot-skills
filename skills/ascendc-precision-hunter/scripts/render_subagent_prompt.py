#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


PLACEHOLDER_RE = re.compile(r"{{\s*([a-zA-Z0-9_.]+)\s*}}")


ROLE_METADATA: dict[str, dict[str, str]] = {
    "scout_falcon": {
        "role_title": "Scout Falcon",
        "role_mission": "Capture symptom-specific scout evidence, validate or refute the active symptom, and reclassify when the burst contradicts the note.",
        "role_focus": "scout summary and reclassification",
        "role_note": "Stay on symptom confirmation first. Collect the smallest clue that proves or overturns the active symptom kind before any hypothesis pursuit, then reclassify if the scout burst disagrees.",
    },
    "vanguard_hound": {
        "role_title": "Vanguard Hound",
        "role_mission": "Own one hypothesis, drive attempt + verify closure, and escalate or confirm the path with clean evidence.",
        "role_focus": "attempt + verify closure",
        "role_note": "Keep the hypothesis moving. Do not stop at diagnosis. If the next step is locally executable, make the narrowest change, rerun the evidence loop, and report the result with traceable verification.",
    },
}

COMMON_REQUIRED_FIELDS = (
    "system_summary",
    "workspace_path",
    "report_path",
    "observation_plan",
)
ROLE_REQUIRED_FIELDS = {
    "scout_falcon": ("symptom_kind",),
    "vanguard_hound": (
        "hypothesis_id",
        "hypothesis_title",
        "attempts_max",
        "verification_criterion",
    ),
}


def load_payload(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    return payload


def build_observation_plan_block(value: Any) -> str:
    if isinstance(value, list):
        lines = [f"- {item}" for item in value]
        return "\n".join(lines)
    if value in (None, ""):
        return "- No observation plan provided."
    return f"- {value}"


def ensure_string_field(payload: dict[str, Any], field: str) -> None:
    value = payload.get(field)
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a string")


def ensure_int_field(payload: dict[str, Any], field: str) -> None:
    value = payload.get(field)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{field} must be an integer")


def ensure_string_or_list_field(payload: dict[str, Any], field: str) -> None:
    value = payload.get(field)
    if not isinstance(value, (str, list)):
        raise ValueError(f"{field} must be a string or a list")


def ensure_string_list_items(payload: dict[str, Any], field: str) -> None:
    value = payload.get(field)
    if not isinstance(value, list):
        return
    for index, item in enumerate(value):
        if not isinstance(item, str):
            raise ValueError(f"{field}[{index}] must be a string")


def get_value(payload: dict[str, Any], key: str) -> Any:
    current: Any = payload
    for part in key.split("."):
        if not isinstance(current, dict) or part not in current:
            return ""
        current = current[part]
    return current


def normalize_payload(payload: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(payload)
    agent_role = str(normalized.get("agent_role", "")).strip()
    if agent_role not in ROLE_METADATA:
        raise ValueError(f"invalid agent_role: {agent_role or '<missing>'}")
    round_index = normalized.get("round_index")
    if not isinstance(round_index, int) or isinstance(round_index, bool):
        raise ValueError("round_index must be an integer")
    if round_index < 1:
        raise ValueError("round_index must be >= 1")

    missing_fields = [field for field in COMMON_REQUIRED_FIELDS if normalized.get(field) in (None, "")]
    missing_fields.extend(field for field in ROLE_REQUIRED_FIELDS[agent_role] if normalized.get(field) in (None, ""))
    if missing_fields:
        raise ValueError(f"{agent_role} requires: {', '.join(missing_fields)}")

    ensure_string_field(normalized, "system_summary")
    ensure_string_field(normalized, "workspace_path")
    ensure_string_field(normalized, "report_path")
    ensure_string_or_list_field(normalized, "observation_plan")
    ensure_string_list_items(normalized, "observation_plan")
    if agent_role == "scout_falcon":
        ensure_string_field(normalized, "symptom_kind")
    else:
        ensure_string_field(normalized, "hypothesis_id")
        ensure_string_field(normalized, "hypothesis_title")
        ensure_string_field(normalized, "verification_criterion")
        ensure_int_field(normalized, "attempts_max")

    normalized["agent_role"] = agent_role
    normalized["round_index"] = round_index
    normalized["role_title"] = ROLE_METADATA[agent_role]["role_title"]
    normalized["role_mission"] = ROLE_METADATA[agent_role]["role_mission"]
    normalized["role_focus"] = ROLE_METADATA[agent_role]["role_focus"]
    normalized["role_note"] = ROLE_METADATA[agent_role]["role_note"]
    normalized["round_label"] = f"Round {round_index}"
    normalized.setdefault("root_cause_theory", "")
    normalized.setdefault("expected_fix_area", "")
    normalized.setdefault("verification_criterion", "")
    normalized.setdefault("workspace_path", "")
    normalized["observation_plan_block"] = build_observation_plan_block(normalized.get("observation_plan"))
    return normalized


def render_template(template_text: str, payload: dict[str, Any]) -> str:
    def replace(match: re.Match[str]) -> str:
        value = get_value(payload, match.group(1))
        if isinstance(value, list):
            return ", ".join(str(item) for item in value)
        if isinstance(value, dict):
            return json.dumps(value, ensure_ascii=False, sort_keys=True)
        return str(value)

    return PLACEHOLDER_RE.sub(replace, template_text)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Render the precision hunter subagent prompt template")
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--payload", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        payload = normalize_payload(load_payload(args.payload))
    except ValueError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    rendered = render_template(args.template.read_text(encoding="utf-8"), payload).rstrip() + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
