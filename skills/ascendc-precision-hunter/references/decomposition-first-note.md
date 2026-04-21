# Decomposition-First Note

## Decomposition Gate

- when whole-op assembly is not ready
- when whole-op runner is unavailable
- when target-case localization needs ordered units
- when the first failing fragment boundary still lacks a reusable build/run/verify harness, bootstrap it with `ascendc-fragment-direct-invoke`

## Unit Graph

- prefer existing fragments
- otherwise split as `copy-in / compute / copy-out`
- recurse only inside complex `compute`

## Target Case Propagation

- one target case must propagate across every unit
- local smoke cases cannot replace target-case evidence

## Contract Levels

- source-faithful
- contract-faithful
- synthetic stand-in

## Decomposition Coverage

- `decomposition_coverage`
- `unit_id`
- `unit_kind`
- `case_id`
- `contract_level`
- `status`
- `evidence_ref`
- `owner_round`

## Assembly Readiness Gate

- key units passed for the target case
- no unexplained blocked units
- synthetic stand-in risks disclosed
