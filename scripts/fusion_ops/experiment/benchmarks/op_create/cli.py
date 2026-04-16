"""Benchmark CLI registration for op_create."""

from __future__ import annotations

from pathlib import Path

from scripts.fusion_ops.config import cfg

from .generator import generate_ai_version
from .manifest import load_spec


_COMMANDS = {
    "run": "Full experiment: generate + evaluate + report",
    "eval": "Evaluate only (skip generation)",
    "report": "Regenerate summary from existing reports",
    "status": "Show experiment progress",
    "analyze": "Run deep analysis on existing gen_results",
    "optimize": "Run optimizer agent on analysis results",
    "auto": "Closed-loop: run → analyze → optimize → re-run all",
    "qualify": "Pre-scan operators: compile check + performance baseline",
    "resume": "Resume an interrupted experiment run",
}

_LEGACY_AGENT_COMMANDS = {"auto", "resume"}
_LEGACY_SUPPORTED_RUNTIME_PROVIDER = "claude"


def cmd_run(args) -> int:
    """Run op generation for a v2 op_create manifest."""

    manifest = getattr(args, "benchmark_spec", None)
    if manifest is None:
        manifest = load_spec(Path(args.manifest))

    operators = [op for op in manifest.spec.operators if not getattr(args, "op", None) or op.op_name == args.op]
    if not operators:
        print("No operators selected.")
        return 0

    manifest_label = manifest.meta.get("experiment_id")
    if not manifest_label:
        manifest_path = getattr(args, "manifest", None)
        manifest_label = Path(manifest_path).stem if manifest_path else "op_create"

    print(f"Benchmark: {manifest_label}")
    print(f"Operators: {[op.op_name for op in operators]}")

    for operator in operators:
        result = generate_ai_version(operator, manifest, output_dir=cfg.output_dir / operator.op_name)
        print(f"  [{operator.op_name}] {result['status']} ({result['session']['runtime']})")

    return 0


def register_commands(subparsers) -> None:
    """Bind the benchmark command names to routed dispatch."""

    for name, help_text in _COMMANDS.items():
        subparsers.add_parser(name, help=help_text)


def dispatch(args) -> int:
    """Route run to the benchmark package and bridge the rest for now."""

    from scripts.fusion_ops.experiment import __main__ as legacy_main

    handlers = {
        "run": cmd_run,
        "eval": legacy_main.cmd_eval,
        "report": legacy_main.cmd_report,
        "status": legacy_main.cmd_status,
        "analyze": legacy_main.cmd_analyze,
        "optimize": legacy_main.cmd_optimize,
        "auto": legacy_main.cmd_auto,
        "qualify": legacy_main.cmd_qualify,
        "resume": legacy_main.cmd_resume,
    }
    command = getattr(args, "command", None)
    envelope = getattr(args, "envelope", None)
    if command in _LEGACY_AGENT_COMMANDS and envelope is not None:
        provider = envelope.runtime.provider.strip().lower()
        if provider != _LEGACY_SUPPORTED_RUNTIME_PROVIDER:
            raise ValueError(
                "legacy bridge only supports runtime.provider='claude' "
                f"for {command}; got {envelope.runtime.provider!r}"
            )
    handler = handlers.get(command)
    if handler is None:
        raise ValueError(f"unsupported op_create command: {command!r}")
    return handler(args)
