"""Benchmark plugin registry."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol


class SubparsersAction(Protocol):
    """Public typing surface for benchmark command registration."""

    def add_parser(self, name: str, **kwargs) -> object:
        """Register a parser and return the created parser."""


@dataclass(frozen=True)
class BenchmarkPlugin:
    """Benchmark plugin metadata."""

    name: str
    register_commands: Callable[[SubparsersAction], None]
    load_spec: Callable[[Path], object]
    dispatch: Callable[[object], int]


_REGISTRY: dict[str, BenchmarkPlugin] = {}


def register_benchmark(plugin: BenchmarkPlugin) -> BenchmarkPlugin:
    if plugin.name in _REGISTRY:
        raise ValueError(f"benchmark already registered: {plugin.name}")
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
