# Workflow

1. Identify the fragment boundary and decide whether it is an `existing-fragment` or a `synthetic-fragment`.
2. Declare `kernel_style` as either `asc-single-file` or `split-main-kernel`.
3. Declare the fragment interface: `inputs`, `outputs`, `smoke_case`, and `target_case`.
4. Generate the scaffold with `scripts/generate_fragment_scaffold.py`.
5. Verify that the generated scaffold contains the full standard harness before any execution starts: build files, runtime sources, manifests, scripts, case files, and the standard `input/` and `output/` directories.
6. Run local `scripts/gen_data.py` from the generated scaffold.
7. Run local `scripts/verify_result.py` against the generated harness contract first, then replace the scaffolded kernel/golden logic before treating the fragment as a semantic precision check.
8. Hand the generated fragment to `ascendc-remote-exec` for shared remote build/run/verify.

This workflow is scaffold-first. It does not perform assembly, and it does not replace decomposition-first diagnosis in `ascendc-precision-hunter`.
