"""Built-in benchmark bootstrap surface."""

from __future__ import annotations


def load_builtin_benchmarks() -> None:
    """Safe hook for built-in benchmark registration.

    This is intentionally a no-op until concrete benchmark packages are
    available to import.
    """

    return None
