"""Built-in benchmark bootstrap surface."""

from __future__ import annotations


def load_builtin_benchmarks() -> None:
    """Register benchmark plugins that ship with the framework."""

    from .op_create import OP_CREATE_PLUGIN
    from ..registry import list_benchmarks, register_benchmark

    if OP_CREATE_PLUGIN.name not in list_benchmarks():
        register_benchmark(OP_CREATE_PLUGIN)
