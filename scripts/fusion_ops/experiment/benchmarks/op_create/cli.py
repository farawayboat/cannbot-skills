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


def register_commands(subparsers) -> None:
    """Bind the benchmark command names to routed dispatch."""

    for name, help_text in _COMMANDS.items():
        subparsers.add_parser(name, help=help_text)


def dispatch(args) -> int:
    """Placeholder benchmark dispatcher until the full workflow lands."""

    raise NotImplementedError(
        f"op_create command {getattr(args, 'command', None)!r} is scaffolded but not implemented yet"
    )
