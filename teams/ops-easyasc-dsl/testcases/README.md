# Testcases Guide

This directory holds the repository's automated pytest coverage.
Use it for stable regression checks, not for one-off manual runners.

## Directory layout

| Subdirectory | Scope |
|---|---|
| `tensor_buffer/` | Tensor, DBuff, TBuff, QBuff, GMTensor features |
| `datamove/` | Memory transfer sim + codegen (GM↔UB, UB↔L1, L1↔L0, L0C↔*) |
| `cube/` | Matmul shortcut and kernel-level integration |
| `sim_micro/` | Micro instruction simulator (cast, dup, mask, compare, gather, etc.) |
| `sync/` | Autosync events, wait/barrier primitives, flags, counter lifetimes |
| `sort/` | mergesort4, mergesort_2seq, sort32 sim + codegen |
| `var/` | Var dtype, iadd, VarList, simulator value I/O |
| `simulator/` | General simulator infrastructure (helpers, runtime, dump, trace) |
| `codegen/` | Code generation and translation regression |
| `opexec/` | OpExec framework, tools, API exports |
| `parser/` | Split, pruning, scope, and control-flow rewriting |

## What belongs here

- parser, splitting, pruning, and codegen regression tests
- simulator semantics and runtime invariant checks
- synchronization coverage such as autosync, barriers, atomics, and coordination helpers
- tool-level CLI and metadata regression tests

## What does not belong here

- manual runners or compile/integration demos that should be invoked explicitly
  - keep those under `demo/a2/` or `demo/a5/`
- intentionally failing manual repros or negative validation samples
  - keep those under `demo/a5/negative_cases/` unless a future a2-specific negative bucket is introduced
- disposable scratch scripts
- root-level ad-hoc test runners

If a useful root-level script appears during development, either:
1. convert it into a focused pytest test here, or
2. move it under `demo/a2/` or `demo/a5/` if it is intentionally manual/integration-style
3. move it under `demo/a5/negative_cases/` if it is intentionally expected to fail

## Authoring guidance

- prefer focused tests over giant all-in-one reproductions
- use `tmp_path` for generated outputs instead of writing artifacts into the repository tree
- place reusable kernel assets alongside their consuming test (co-located in the same subfolder)
- when moving files around, update the tests and docs that reference them
