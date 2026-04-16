"""Benchmark plugin registry."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BenchmarkPlugin:
    """Benchmark plugin metadata."""

    name: str
    description: str
    entrypoint: str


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
