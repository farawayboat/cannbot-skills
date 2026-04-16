"""Benchmark plugin registry."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class BenchmarkPlugin:
    """Benchmark plugin metadata."""

    name: str
    register_commands: Callable[[argparse._SubParsersAction], None]
    load_spec: Callable[[Path], object]
    dispatch: Callable[[argparse.Namespace], int]


_REGISTRY: dict[str, BenchmarkPlugin] = {}


def register_benchmark(plugin: BenchmarkPlugin) -> BenchmarkPlugin:
    _REGISTRY[plugin.name] = plugin
    return plugin


def get_benchmark(name: str) -> BenchmarkPlugin:
    try:
        return _REGISTRY[name]
    except KeyError as exc:
        raise KeyError(f"unknown benchmark: {name}") from exc


def list_benchmarks() -> dict[str, BenchmarkPlugin]:
    return dict(_REGISTRY)


def clear_registry() -> None:
    _REGISTRY.clear()
