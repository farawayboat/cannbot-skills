# Manifest Schema

`unit_manifest.json` is the identity card for one generated fragment scaffold. It must contain at least:

- `op_name`
- `fragment_name`
- `fragment_kind`
- `kernel_style`
- `inputs`
- `outputs`
- `source_units`
- `remote_exec_profile`

Recommended additional fields:

- `generator_version`
- `notes`

`case_registry.json` is the case index for the same scaffold. It must contain at least:

- `default_smoke_case`
- `default_target_case`
- `cases`

Each entry in `cases` must resolve to generated case metadata under `cases/` and must declare at least:

- shape parameters
- `seed`
- `tolerances`
- `tags`

This metadata is required so the scaffold can be consumed locally and by `ascendc-remote-exec` without a private case map.
