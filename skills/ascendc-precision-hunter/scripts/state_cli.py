#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_EXECUTION_LIMITS = {
    "hypotheses_per_round": 5,
    "attempts_per_hypothesis": 3,
    "scouts_per_round": 5,
    "initial_vanguards_per_hypothesis": 2,
    "max_vanguards_per_hypothesis": 4,
    "next_round_requires_new_evidence": True,
}
VALID_MODES = {"multi-agent"}
VALID_SYMPTOM_KINDS = {"numeric_mismatch", "aic_error", "hang_timeout", "no_output", "mixed"}
APPEND_ONLY_LIST_FIELDS = {"rounds", "memory_hits_used"}
OPTIONAL_TOP_LEVEL_DEFAULTS = {
    "memory_hits_used": [],
    "strategy": "whole-op",
    "target_case": {},
    "decomposition_coverage": [],
}
ROUND_REQUIRED_FIELDS = {
    "round_index",
    "active_symptom_kind",
    "initial_symptom_kind",
    "round_goal",
    "scout_burst",
    "reclassification_history",
    "hypothesis_set",
    "wave1_result",
    "wave2_result",
    "round_outcome",
    "next_round_action",
}


LEGACY_SINGLE_AGENT_ERROR = (
    "legacy single-agent state is no longer supported; rerun hunter preflight and create a new multi-agent state"
)


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
        tmp_path = Path(handle.name)
    os.replace(tmp_path, path)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def schema_error(message: str) -> ValueError:
    return ValueError(message)


def validate_bounded_int(value: Any, field_name: str, *, minimum: int, maximum: int) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise schema_error(f"{field_name} must be an integer")
    if value < minimum or value > maximum:
        raise schema_error(f"{field_name} must be between {minimum} and {maximum}")


def _clone_default(default: Any) -> Any:
    if isinstance(default, list):
        return list(default)
    if isinstance(default, dict):
        return dict(default)
    return default


def validate_mode(mode: Any) -> None:
    if mode == "single-agent":
        raise schema_error(LEGACY_SINGLE_AGENT_ERROR)
    if mode not in VALID_MODES:
        raise schema_error(f"invalid mode: {mode}")


def validate_target_case(target_case: Any, *, strategy: str) -> None:
    if not isinstance(target_case, dict):
        raise schema_error("target_case must be a JSON object")
    if "case_id" in target_case and not isinstance(target_case["case_id"], str):
        raise schema_error("target_case.case_id must be a string")
    if "shape" in target_case and not isinstance(target_case["shape"], dict):
        raise schema_error("target_case.shape must be a JSON object")
    if strategy == "decomposition-first" and not target_case.get("case_id"):
        raise schema_error("strategy decomposition-first requires target_case.case_id")


def validate_decomposition_coverage_item(item: Any, index: int) -> None:
    if not isinstance(item, dict):
        raise schema_error(f"decomposition_coverage[{index}] must be an object")
    required = {"unit_id", "unit_kind", "case_id", "contract_level", "status", "owner_round"}
    missing = sorted(field for field in required if field not in item)
    if missing:
        raise schema_error(f"decomposition_coverage[{index}] is missing required fields: {', '.join(missing)}")
    for field in ("unit_id", "unit_kind", "case_id", "contract_level", "status"):
        if not isinstance(item[field], str):
            raise schema_error(f"decomposition_coverage[{index}].{field} must be a string")
    if "evidence_ref" in item and not isinstance(item["evidence_ref"], str):
        raise schema_error(f"decomposition_coverage[{index}].evidence_ref must be a string")
    if not isinstance(item["owner_round"], int) or isinstance(item["owner_round"], bool):
        raise schema_error(f"decomposition_coverage[{index}].owner_round must be an integer")
    if item["owner_round"] < 1:
        raise schema_error(f"decomposition_coverage[{index}].owner_round must be at least 1")


def validate_round(item: Any, index: int) -> None:
    if not isinstance(item, dict):
        raise schema_error(f"rounds[{index}] must be an object")
    missing = sorted(field for field in ROUND_REQUIRED_FIELDS if field not in item)
    if missing:
        raise schema_error(f"rounds[{index}] is missing required fields: {', '.join(missing)}")
    if not isinstance(item["round_index"], int) or isinstance(item["round_index"], bool):
        raise schema_error(f"rounds[{index}].round_index must be an integer")
    for field in ("active_symptom_kind", "initial_symptom_kind", "round_goal", "round_outcome", "next_round_action"):
        if not isinstance(item[field], str):
            raise schema_error(f"rounds[{index}].{field} must be a string")
    for field in ("wave1_result", "wave2_result"):
        if not isinstance(item[field], str):
            raise schema_error(f"rounds[{index}].{field} must be a string")
    for field in ("active_symptom_kind", "initial_symptom_kind"):
        if item[field] not in VALID_SYMPTOM_KINDS:
            raise schema_error(f"invalid rounds[{index}].{field}: {item[field]}")
    if not isinstance(item["scout_burst"], dict):
        raise schema_error(f"rounds[{index}].scout_burst must be a JSON object")
    scout_summary = item["scout_burst"].get("summary")
    if not isinstance(scout_summary, str):
        raise schema_error(f"rounds[{index}].scout_burst.summary must be a string")
    if not isinstance(item["reclassification_history"], list):
        raise schema_error(f"rounds[{index}].reclassification_history must be an array")
    if not isinstance(item["hypothesis_set"], list):
        raise schema_error(f"rounds[{index}].hypothesis_set must be an array")


def validate_state(payload: Any) -> None:
    if not isinstance(payload, dict):
        raise schema_error("state must be a JSON object")

    required_top_level = {"schema_version", "session", "mode", "symptom_kind", "rounds", "execution_limits"}
    missing = sorted(required_top_level - payload.keys())
    if missing:
        raise schema_error(f"state is missing required fields: {', '.join(missing)}")

    if payload["schema_version"] != "1":
        raise schema_error("schema_version must be '1'")

    validate_mode(payload.get("mode"))

    if payload["symptom_kind"] not in VALID_SYMPTOM_KINDS:
        raise schema_error(f"invalid symptom_kind: {payload['symptom_kind']}")

    session = payload["session"]
    if not isinstance(session, dict):
        raise schema_error("session must be a JSON object")
    required_session = {"id", "op_name", "started_at", "updated_at", "status"}
    missing_session = sorted(required_session - session.keys())
    if missing_session:
        raise schema_error(f"session is missing required fields: {', '.join(missing_session)}")
    for field in ("id", "op_name", "started_at", "updated_at"):
        if not isinstance(session[field], str):
            raise schema_error(f"session.{field} must be a string")
    if session["status"] not in {"running", "awaiting_user", "closed_success", "closed_giveup"}:
        raise schema_error(f"invalid session.status: {session['status']}")

    if not isinstance(payload["rounds"], list):
        raise schema_error("rounds must be an array")
    memory_hits_used = payload.get("memory_hits_used", [])
    if not isinstance(memory_hits_used, list):
        raise schema_error("memory_hits_used must be an array")
    strategy = payload.get("strategy")
    if strategy not in {"whole-op", "decomposition-first"}:
        raise schema_error(f"invalid strategy: {strategy}")
    validate_target_case(payload.get("target_case"), strategy=strategy)
    decomposition_coverage = payload.get("decomposition_coverage", [])
    if not isinstance(decomposition_coverage, list):
        raise schema_error("decomposition_coverage must be an array")
    for index, item in enumerate(payload["rounds"]):
        validate_round(item, index)

    for index, item in enumerate(memory_hits_used):
        if not isinstance(item, dict):
            raise schema_error(f"memory_hits_used[{index}] must be an object")
        if "card_id" not in item or "confidence" not in item:
            raise schema_error(f"memory_hits_used[{index}] must include card_id and confidence")
        if not isinstance(item["card_id"], str):
            raise schema_error(f"memory_hits_used[{index}].card_id must be a string")
        if not isinstance(item["confidence"], (int, float)) or isinstance(item["confidence"], bool):
            raise schema_error(f"memory_hits_used[{index}].confidence must be a number")
    for index, item in enumerate(decomposition_coverage):
        validate_decomposition_coverage_item(item, index)

    execution_limits = payload["execution_limits"]
    if not isinstance(execution_limits, dict):
        raise schema_error("execution_limits must be a JSON object")
    required_limits = {
        "hypotheses_per_round",
        "attempts_per_hypothesis",
        "scouts_per_round",
        "initial_vanguards_per_hypothesis",
        "max_vanguards_per_hypothesis",
        "next_round_requires_new_evidence",
    }
    missing_limits = sorted(required_limits - execution_limits.keys())
    if missing_limits:
        raise schema_error(f"execution_limits is missing required fields: {', '.join(missing_limits)}")
    validate_bounded_int(
        execution_limits["hypotheses_per_round"],
        "execution_limits.hypotheses_per_round",
        minimum=1,
        maximum=5,
    )
    validate_bounded_int(
        execution_limits["attempts_per_hypothesis"],
        "execution_limits.attempts_per_hypothesis",
        minimum=1,
        maximum=3,
    )
    validate_bounded_int(
        execution_limits["scouts_per_round"],
        "execution_limits.scouts_per_round",
        minimum=1,
        maximum=5,
    )
    validate_bounded_int(
        execution_limits["initial_vanguards_per_hypothesis"],
        "execution_limits.initial_vanguards_per_hypothesis",
        minimum=1,
        maximum=4,
    )
    validate_bounded_int(
        execution_limits["max_vanguards_per_hypothesis"],
        "execution_limits.max_vanguards_per_hypothesis",
        minimum=1,
        maximum=4,
    )
    if not isinstance(execution_limits["next_round_requires_new_evidence"], bool):
        raise schema_error("execution_limits.next_round_requires_new_evidence must be a boolean")


def load_state(state_path: Path) -> dict[str, Any]:
    payload = normalize_state(read_state(state_path))
    validate_state(payload)
    return payload


def normalize_state(payload: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(payload)
    if "mode" not in normalized:
        normalized["mode"] = "multi-agent"
    for key, default in OPTIONAL_TOP_LEVEL_DEFAULTS.items():
        if key not in normalized:
            normalized[key] = _clone_default(default)
    execution_limits = normalized.get("execution_limits")
    if isinstance(execution_limits, dict):
        merged_limits = dict(DEFAULT_EXECUTION_LIMITS)
        merged_limits.update(execution_limits)
        normalized["execution_limits"] = merged_limits
    return normalized


def merge_patch(base: Any, patch: Any) -> Any:
    if isinstance(base, dict) and isinstance(patch, dict):
        merged = dict(base)
        for key, value in patch.items():
            if key in APPEND_ONLY_LIST_FIELDS and isinstance(merged.get(key), list) and isinstance(value, list):
                # History ledgers are append-only. Patching a list extends the existing history
                # instead of replacing it so prior rounds / memory hits are not lost.
                merged[key] = merged[key] + value
                continue
            merged[key] = merge_patch(merged.get(key), value)
        return merged
    return patch


def build_session_id(op_name: str) -> str:
    timestamp = now_iso().replace(":", "-")
    return f"pl-{timestamp}-{op_name}"


def build_initial_state(
    state_path: Path,
    op_name: str,
    symptom_kind: str,
    *,
    mode: str = "multi-agent",
    workspace_root: str | None = None,
    symptom_fingerprint: str = "",
) -> dict[str, Any]:
    timestamp = now_iso()
    session: dict[str, Any] = {
        "id": build_session_id(op_name),
        "op_name": op_name,
        "started_at": timestamp,
        "updated_at": timestamp,
        "status": "running",
        "state_path": str(state_path),
    }
    if workspace_root is not None:
        session["workspace_root"] = workspace_root

    return {
        "schema_version": "1",
        "mode": mode,
        "session": session,
        "symptom_kind": symptom_kind,
        "symptom_fingerprint": symptom_fingerprint,
        "memory_hits_used": [],
        "strategy": "whole-op",
        "target_case": {},
        "decomposition_coverage": [],
        "rounds": [],
        "execution_limits": dict(DEFAULT_EXECUTION_LIMITS),
    }


def write_state(state_path: Path, payload: dict[str, Any]) -> dict[str, Any]:
    payload = normalize_state(dict(payload))
    session = dict(payload.get("session", {}))
    session["updated_at"] = now_iso()
    payload["session"] = session
    validate_state(payload)
    atomic_write_json(state_path, payload)
    return payload


def read_state(state_path: Path) -> dict[str, Any]:
    if not state_path.exists():
        raise FileNotFoundError(f"state file does not exist: {state_path}")
    payload = load_json(state_path)
    if not isinstance(payload, dict):
        raise ValueError("state file must contain a JSON object")
    return payload


def cmd_init(args: argparse.Namespace) -> int:
    if args.symptom_kind not in VALID_SYMPTOM_KINDS:
        raise ValueError(
            f"invalid symptom_kind: {args.symptom_kind}. expected one of: {', '.join(sorted(VALID_SYMPTOM_KINDS))}"
        )
    validate_mode(args.mode)
    payload = build_initial_state(
        args.state_path,
        args.op_name,
        args.symptom_kind,
        mode=args.mode,
        workspace_root=args.workspace_root,
        symptom_fingerprint=args.symptom_fingerprint or "",
    )
    write_state(args.state_path, payload)
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    payload = load_state(args.state_path)
    json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


def cmd_patch(args: argparse.Namespace) -> int:
    base = load_state(args.state_path)
    patch = load_json(args.patch_path)
    if not isinstance(patch, dict):
        raise ValueError("patch file must contain a JSON object")
    merged = merge_patch(base, patch)
    write_state(args.state_path, merged)
    return 0


def cmd_close(args: argparse.Namespace) -> int:
    payload = load_state(args.state_path)
    session = dict(payload.get("session", {}))
    session["status"] = args.status
    payload["session"] = session
    write_state(args.state_path, payload)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Precision hunter session state CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="initialize a new state file")
    init_parser.add_argument("--state-path", type=Path, required=True)
    init_parser.add_argument("--op-name", required=True)
    init_parser.add_argument("--symptom-kind", required=True)
    init_parser.add_argument("--mode", default="multi-agent")
    init_parser.add_argument("--workspace-root")
    init_parser.add_argument("--symptom-fingerprint")
    init_parser.set_defaults(func=cmd_init)

    show_parser = subparsers.add_parser("show", help="print a state file as JSON")
    show_parser.add_argument("--state-path", type=Path, required=True)
    show_parser.set_defaults(func=cmd_show)

    patch_parser = subparsers.add_parser("patch", help="apply a JSON patch to a state file")
    patch_parser.add_argument("--state-path", type=Path, required=True)
    patch_parser.add_argument("--patch-path", type=Path, required=True)
    patch_parser.set_defaults(func=cmd_patch)

    close_parser = subparsers.add_parser("close", help="mark a session as closed")
    close_parser.add_argument("--state-path", type=Path, required=True)
    close_parser.add_argument(
        "--status",
        choices=("closed_success", "closed_giveup", "awaiting_user"),
        default="closed_success",
    )
    close_parser.set_defaults(func=cmd_close)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (FileNotFoundError, ValueError) as exc:
        parser.error(str(exc))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
