---
name: ascendc-fragment-direct-invoke
description: Use when an AscendC operator fragment needs a direct invoke scaffold that can be generated quickly and plugged into shared remote build/run/verify.
---

# AscendC Fragment Direct Invoke

Use this skill to bootstrap a direct invoke scaffold for one operator fragment. It is the scaffold companion for decomposition-first precision hunts, not a replacement for `ascendc-precision-hunter`.

## When To Use

- whole-op assembly is not ready yet
- one `existing-fragment` needs its own build/run/verify loop
- one `synthetic-fragment` has to be carved out from a larger operator boundary
- the resulting scaffold must hand off cleanly to `ascendc-remote-exec`

## Usage Contract

This skill is scaffold-first. It defines how to describe a fragment, how to generate the harness with `scripts/generate_fragment_scaffold.py`, and how to keep the generated layout compatible with shared remote execution.
The generated scaffold validates the direct-invoke harness contract out of the box by exercising the declared `inputs` and `outputs`. It does not infer fragment-specific semantics automatically; real compute logic and golden generation still need to be filled in before treating the scaffold as a precision oracle.

## Input Model

- `op_name`
- `fragment_name`
- `fragment_kind`: `existing-fragment` or `synthetic-fragment`
- `kernel_style`: `asc-single-file` or `split-main-kernel`
- `inputs`
- `outputs`
- `smoke_case`
- `target_case`

The generator entrypoint is `scripts/generate_fragment_scaffold.py`. The first generated artifacts that other tools depend on are `unit_manifest.json` and `case_registry.json`.

## Output Contract

The generated fragment scaffold must be predictable and reusable. The standard harness must include:

- `CMakeLists.txt`
- `build.sh`
- `data_utils.h`
- `main.cpp`
- `<fragment>_kernel.cpp` or `<fragment>.asc`
- `scripts/gen_data.py`
- `scripts/verify_result.py`
- `cases/smoke.json`
- `cases/target.json`
- `input/`
- `output/`
- `validation_report.md`
- `unit_manifest.json`
- `case_registry.json`

This Task 2 skeleton only defines the contract and reference notes. The generator, templates, and remote profile arrive in later tasks.

## Integration

`ascendc-fragment-direct-invoke` is designed to hand generated fragments to `ascendc-remote-exec` rather than inventing a private remote runner. Once the scaffold exists, the shared remote profile layer should be able to drive build/run/verify without operator-specific wrappers.

## References

- [Workflow](references/workflow.md)
- [Manifest Schema](references/manifest-schema.md)
- [Case Contract Note](references/case-contract-note.md)
