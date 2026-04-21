# Case Contract Note

Every generated fragment scaffold must ship with at least:

- one `smoke` case
- one `target` case

Each generated case file must declare:

- `case_id`
- shape parameters
- `seed`
- `dtype`
- `layout`
- `tolerances`

`scripts/gen_data.py` must read case metadata from the generated case files or `case_registry.json`. It must not hard-code a private case map that hides the scaffold contract from callers.

`smoke` is the minimal confidence case for quick bring-up. `target` is the case that represents the real investigation or validation shape and should be the default handoff case for remote execution.
