#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


PLACEHOLDER_RE = re.compile(r"{{\s*([a-zA-Z0-9_.]+)\s*}}")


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


def get_value(payload: dict[str, Any], key: str) -> Any:
    current: Any = payload
    for part in key.split("."):
        if not isinstance(current, dict) or part not in current:
            return ""
        current = current[part]
    return current


def normalize_payload(payload: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(payload)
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
    payload = normalize_payload(load_payload(args.payload))
    rendered = render_template(args.template.read_text(encoding="utf-8"), payload).rstrip() + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
