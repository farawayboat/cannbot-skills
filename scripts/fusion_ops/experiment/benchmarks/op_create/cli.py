"""Benchmark CLI registration for op_create."""

from __future__ import annotations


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

_LEGACY_AGENT_COMMANDS = {"run", "auto", "resume"}
_LEGACY_SUPPORTED_RUNTIME_PROVIDER = "claude"


def register_commands(subparsers) -> None:
    """Bind the benchmark command names to routed dispatch."""

    for name, help_text in _COMMANDS.items():
        subparsers.add_parser(name, help=help_text)


def dispatch(args) -> int:
    """Bridge benchmark commands to the legacy root handlers for now."""

    from scripts.fusion_ops.experiment import __main__ as legacy_main

    handlers = {
        "run": legacy_main.cmd_run,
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
