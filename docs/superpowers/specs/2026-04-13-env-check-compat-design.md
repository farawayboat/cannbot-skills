# Env Check Compatibility Design

**Goal**

Make `scripts/fusion_ops/env_check.py` correctly recognize the CANN layout that exists on this machine and avoid false-negative environment failures before direct-invoke or full operator workflows start.

**Scope**

- Normalize a user-provided or environment-provided CANN path to the actual toolkit root when it points at an outer wrapper directory.
- Expand `ccec` discovery to cover the layouts already present in local CANN installs.
- Keep the existing CLI shape and fail-fast behavior.
- Sync only the setup docs/config examples that directly affect environment discovery.

**Non-Goals**

- No workflow, gate, or state-machine behavior changes.
- No broad refactor of `scripts/fusion_ops/config.py`.
- No attempt to standardize every historical CANN layout used elsewhere in the repository.

**Design**

1. Add a small path-resolution helper in `env_check.py` that:
   - accepts the provided `--cann-path` or `$ASCEND_HOME_PATH`
   - checks the path itself first
   - if it looks like an outer install directory, probes common nested toolkit roots such as `cann-*/` or `ascend-toolkit/latest`
   - returns the resolved toolkit root used for downstream checks
2. Expand `ccec` discovery to include the layouts observed locally:
   - `aarch64-linux/bin/ccec`
   - `tools/bisheng_compiler/bin/ccec`
   - existing legacy candidates remain supported
3. Improve CLI output so the check result reports the resolved toolkit root and the concrete `ccec` path that was found.
4. Update setup docs/example config to recommend the toolkit root instead of a wrapper directory.

**Verification**

- Add unit tests for path normalization and `ccec` discovery.
- Re-run the direct workflow regression tests that already passed on `master`.
- Re-run a real direct-invoke compile/run validation using a generated or rendered sample project after the env check fix.
