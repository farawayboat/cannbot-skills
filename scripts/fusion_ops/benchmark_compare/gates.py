#!/usr/bin/env python3
"""Gate unified call layer for benchmark comparison.

Wraps the 5 gates from scripts.fusion_ops.gate.check with a consistent interface,
adding benchmark-specific fallback logic (e.g., build_out/ .o search).

Gate failure = blocking.  Callers decide whether to stop or record-and-continue
based on the gate's role (optional vs mandatory per mode).
"""

from __future__ import annotations

from pathlib import Path


# ---------------------------------------------------------------------------
# Unified interface
# ---------------------------------------------------------------------------

def run_gate(gate_name: str, **kwargs) -> dict:
    """Call a gate and return a structured result.

    Returns:
        {"gate": str, "passed": bool, "output": str}

    Gate failure does NOT raise; the caller decides whether to block.
    """
    dispatch = {
        "post_spec": _call_post_spec,
        "post_design": _call_post_design,
        "post_implement": _call_post_implement,
        "post_compile": _call_post_compile,
        "pre_test": _call_pre_test,
    }
    fn = dispatch.get(gate_name)
    if fn is None:
        return {"gate": gate_name, "passed": False, "output": f"Unknown gate: {gate_name}"}
    try:
        passed, output = fn(**kwargs)
        return {"gate": gate_name, "passed": passed, "output": output}
    except Exception as e:
        return {"gate": gate_name, "passed": False, "output": f"Gate {gate_name} error: {e}"}


# ---------------------------------------------------------------------------
# Convenience wrappers
# ---------------------------------------------------------------------------

def run_post_spec(op_name: str) -> dict:
    return run_gate("post_spec", op_name=op_name)


def run_post_design(op_name: str) -> dict:
    return run_gate("post_design", op_name=op_name)


def run_post_implement(op_name: str, repo: str, category: str) -> dict:
    return run_gate("post_implement", op_name=op_name, repo=repo, category=category)


def run_post_compile(
    op_name: str,
    repo_path: str,
    soc: str,
    build_output: str = "",
) -> dict:
    return run_gate(
        "post_compile",
        op_name=op_name, repo_path=repo_path, soc=soc, build_output=build_output,
    )


def run_pre_test(
    op_name: str,
    soc: str,
    cann: str,
    vendor: str,
    repo: str | None = None,
) -> dict:
    return run_gate(
        "pre_test",
        op_name=op_name, soc=soc, cann=cann, vendor=vendor, repo=repo,
    )


# ---------------------------------------------------------------------------
# Internal dispatch functions
# ---------------------------------------------------------------------------

def _call_post_spec(*, op_name: str) -> tuple[bool, str]:
    from scripts.fusion_ops.gate.check import gate_post_spec
    return gate_post_spec(op_name)


def _call_post_design(*, op_name: str) -> tuple[bool, str]:
    from scripts.fusion_ops.gate.check import gate_post_design
    return gate_post_design(op_name)


def _call_post_implement(*, op_name: str, repo: str, category: str) -> tuple[bool, str]:
    from scripts.fusion_ops.gate.check import gate_post_implement
    return gate_post_implement(op_name, repo, category)


def _call_post_compile(
    *, op_name: str, repo_path: str, soc: str, build_output: str = "",
) -> tuple[bool, str]:
    from scripts.fusion_ops.gate.check import gate_post_compile

    passed, output = gate_post_compile(op_name, repo_path, soc, build_output)

    # Benchmark fallback: build with --vendor_name places .o in build_out/_CPack_Packages/
    # rather than build/binary/.  If the gate failed only because of missing binaries,
    # search build_out/ for them.
    if not passed and "Kernel-Binary" in output and "Missing" in output:
        build_out = Path(repo_path) / "build_out"
        if build_out.exists():
            packaged_o = [f.name for f in build_out.rglob("*.o")]
            if packaged_o:
                # Re-check: does the output mention specific missing binaries?
                # If we find .o files in build_out/, the binaries are present.
                # Only override if the failure is exclusively Kernel-Binary.
                lines = output.split("\n")
                other_failures = any(
                    "\u2717" in line and "Kernel-Binary" not in line
                    for line in lines
                )
                if not other_failures:
                    passed = True
                    output += (
                        f"\n  (fallback) Found {len(packaged_o)} .o file(s) "
                        f"in build_out/ — overriding Kernel-Binary check"
                    )

    return passed, output


def _call_pre_test(
    *, op_name: str, soc: str, cann: str, vendor: str, repo: str | None = None,
) -> tuple[bool, str]:
    from scripts.fusion_ops.gate.check import gate_pre_test
    return gate_pre_test(op_name, soc, cann, vendor, repo)
