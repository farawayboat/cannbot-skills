# AscendC Operator Generation Platform Phase 4 Design

Date: 2026-04-20
Status: Draft for review
Scope: Add a platform-native `TuningGraph` for single-job, multi-candidate performance tuning and benchmark-based candidate selection. This phase does not add cross-job regression dashboards, CI batch tuning, or deployment work.

## 1. Goal

Phase 4 extends the operator platform from a correctness-closed-loop system into a performance-closed-loop system.

The platform must be able to:

- start from one existing job that already passes compile and precision
- derive three performance candidates from the same baseline implementation
- re-render and re-validate each candidate independently
- run a platform-native benchmark runner for each candidate
- rank candidates by `median latency`
- pause at `performance_candidate_review` so the caller can confirm or override the default winner

This phase stays intentionally narrow:

- it only tunes one job at a time
- it does not introduce cross-job leaderboards
- it does not reuse the existing `scripts/fusion_ops/experiment` benchmark framework directly
- it does not attempt free-form iterative performance search

## 2. Chosen Approach

### 2.1 Recommended approach

Phase 4 uses a dedicated `TuningGraph` inside `platforms/ascendc_operator_platform`.

The graph owns:

- candidate derivation
- candidate rendering
- compile and precision revalidation
- benchmark execution
- candidate ranking
- final human review

### 2.2 Rejected alternatives

#### Template-only tuning without a graph

This would be smaller, but it would make tuning feel like a sidecar script instead of a first-class platform workflow. It would also fit poorly with the existing `GenerationGraph` / `RepairGraph` / persistence / HITL architecture.

#### Free-form LLM performance exploration

This could improve performance ceilings later, but it is too unstable for the first tuning phase. It would raise correctness risk and make benchmark results harder to explain and debug.

## 3. Functional Boundaries

### 3.1 In scope

- a new `TuningGraph`
- one tuning request per existing job
- three candidate profiles: `safe`, `balanced`, `aggressive`
- candidate persistence and artifact storage
- benchmark execution with platform-native runner
- ranking by `median latency`
- `performance_candidate_review` wired into API-only HITL
- job summaries that expose tuning result state

### 3.2 Out of scope

- cross-job benchmark regression matrices
- NPU pool scheduling and distributed benchmark orchestration
- benchmark manifest systems
- historical leaderboard UI
- automatic iterative search beyond the three fixed profiles
- IDE-specific UI work

## 4. Core Architecture

Phase 4 adds a third main workflow beside generation and repair.

```mermaid
flowchart LR
    A[Validated Job State] --> B[TuningGraph]
    B --> C[Derive safe]
    B --> D[Derive balanced]
    B --> E[Derive aggressive]

    C --> F[Render Candidate]
    D --> G[Render Candidate]
    E --> H[Render Candidate]

    F --> I[Compile + Precision Revalidation]
    G --> J[Compile + Precision Revalidation]
    H --> K[Compile + Precision Revalidation]

    I --> L[Benchmark]
    J --> M[Benchmark]
    K --> N[Benchmark]

    L --> O[Rank by median latency]
    M --> O
    N --> O

    O --> P[performance_candidate_review]
    P --> Q[Finalize selection]
```

The key rule is that tuning only starts from a previously correct job. `TuningGraph` is not allowed to invent a new operator implementation from scratch. It may only derive candidate implementations from the accepted baseline.

## 5. Candidate Profiles

Phase 4 always derives the same three profile families.

### 5.1 `safe`

- minimal-risk performance adjustments
- small tiling or pipeline changes only
- preferred when stability matters more than peak speed

### 5.2 `balanced`

- moderate tiling, memory, and pipeline adjustments
- intended as the default middle ground

### 5.3 `aggressive`

- higher-risk performance choices
- may use more assertive tiling or buffering changes
- must still pass the same compile and precision gates as every other candidate

The profiles do not represent different operator semantics. They represent different performance strategies for the same operator job.

## 6. Data Model

Phase 4 introduces three new core models.

### 6.1 `TuningCandidate`

Represents one derived performance candidate for a job.

Required fields:

- `candidate_id`
- `parent_job_id`
- `profile`
- `workspace_dir`
- `status`
- `design_patch`
- `codegen_patch`
- `compile_passed`
- `precision_passed`
- `benchmark_summary`
- `rank`

### 6.2 `BenchmarkSummary`

Represents the benchmark output for one candidate.

Required fields:

- `iterations`
- `warmup_iterations`
- `latency_ms_median`
- `latency_ms_mean`
- `latency_ms_p95`
- `samples`
- `benchmark_passed`
- `failure_reason`

The ranking rule in Phase 4 only uses `latency_ms_median`, but the rest of the statistics are stored for future analysis and debugging.

### 6.3 `TuningResult`

Represents the final tuning summary for one job.

Required fields:

- `job_id`
- `candidate_ids`
- `ranked_candidates`
- `best_candidate_id`
- `selection_required`
- `selected_candidate_id`

### 6.4 `OperatorJobState` extensions

The main state model should only store a summary:

- `tuning_candidates: list[str]`
- `best_candidate_id: str | None`
- `selected_candidate_id: str | None`
- `tuning_status: str | None`

Detailed candidate data should live in metadata and artifact storage instead of being expanded directly inside the LangGraph checkpoint state.

## 7. `TuningGraph` Workflow

### 7.1 `validate_baseline`

The tuning request is valid only if the job:

- exists
- has a renderable workspace and artifacts
- has passed compile
- has passed precision

If any of these conditions fail, tuning must be rejected before candidate derivation starts.

### 7.2 `derive_candidates`

The graph derives three candidates:

- `safe`
- `balanced`
- `aggressive`

Each candidate must be a structured patch against the accepted baseline, not a fresh operator rewrite.

### 7.3 `render_candidate`

Each candidate is rendered into its own isolated workspace, for example under:

`.../jobs/<job_id>/candidates/<candidate_id>/`

Candidate workspaces must not reuse the main job workspace directly.

### 7.4 `revalidate_candidate`

Every candidate must rerun:

- compile validation
- precision validation

Candidates that fail either gate are eliminated before benchmark ranking.

### 7.5 `benchmark_candidate`

The benchmark runner is platform-native and local to this platform package. It is inspired by existing benchmark concepts in the repository, but it is not a thin wrapper around the `scripts/fusion_ops/experiment` framework.

For Phase 4, the benchmark runner should use:

- fixed warmup count
- fixed iteration count
- fixed input shape profile for the tuned job
- structured output that always includes `latency_ms_median`

### 7.6 `rank_candidates`

Ranking is deterministic:

1. filter out candidates that fail compile, precision, or benchmark
2. sort the remaining candidates by `latency_ms_median` ascending
3. assign the first candidate as `best_candidate_id`

If every candidate fails, the tuning attempt fails with a structured summary.

### 7.7 `performance_candidate_review`

Phase 3 introduced this HITL type. Phase 4 wires it into real tuning behavior.

The review payload must contain:

- candidate profile
- benchmark pass/fail status
- median latency
- rank
- default recommended candidate

The caller may:

- accept the default best candidate
- explicitly choose another valid candidate
- reject tuning and keep the original baseline job

## 8. Benchmark Semantics

### 8.1 Ranking metric

Phase 4 ranks candidates only by:

- `median latency`

This is a deliberate simplification. Weighted composite scoring is excluded from Phase 4.

### 8.2 Why `median latency`

The benchmark metric uses median latency because it is easier to interpret than a weighted score and less sensitive to noisy outliers than a simple average.

### 8.3 Failure handling

Benchmark failures must be explicit and structured. At minimum:

- malformed benchmark output
- timeout
- runtime execution failure
- no samples collected

These failures must mark the candidate as non-rankable.

## 9. Storage and API Behavior

### 9.1 Metadata store

Metadata storage must persist:

- tuning candidates
- tuning result summary
- candidate ranking order
- selected candidate

### 9.2 Artifact store

Artifact storage must persist:

- candidate workspaces
- candidate benchmark output
- candidate render snapshots

### 9.3 API additions

Phase 4 adds:

- `POST /jobs/{job_id}/tune`

Existing `GET /jobs/{job_id}` should be extended to include tuning summary fields.

The API remains page-less and HITL is still resumed through the existing `resume` mechanism.

## 10. Directory and Code Changes

Planned additions and modifications:

- `platforms/ascendc_operator_platform/app/models/tuning.py`
- `platforms/ascendc_operator_platform/app/runners/benchmark_runner.py`
- `platforms/ascendc_operator_platform/app/services/tuning_deriver.py`
- `platforms/ascendc_operator_platform/app/workflows/tuning.py`
- `platforms/ascendc_operator_platform/app/orchestrator.py`
- `platforms/ascendc_operator_platform/app/api.py`
- `platforms/ascendc_operator_platform/app/store/metadata.py`
- `platforms/ascendc_operator_platform/app/services/interrupts.py`

Planned tests:

- `tests/ascendc_operator_platform/test_tuning_models.py`
- `tests/ascendc_operator_platform/test_benchmark_runner.py`
- `tests/ascendc_operator_platform/test_tuning_graph.py`
- `tests/ascendc_operator_platform/test_tuning_api.py`

## 11. Implementation Sequence

### Batch 1: Candidate models and persistence

- add tuning models
- add metadata persistence for candidates and tuning result summaries
- add basic model and store tests

### Batch 2: Benchmark runner

- implement a platform-native benchmark runner
- define benchmark result structure
- test success, malformed output, and timeout paths

### Batch 3: `TuningGraph`

- add candidate derivation
- add per-candidate render and revalidation
- add benchmark execution and ranking
- add graph tests for success and all-failed scenarios

### Batch 4: HITL and API

- add `POST /jobs/{job_id}/tune`
- wire `performance_candidate_review`
- extend job summaries with tuning state
- add API tests for selection flow

## 12. Completion Criteria

Phase 4 is complete when all of the following are true:

- a compile-and-precision-passing job can enter tuning
- the platform derives `safe`, `balanced`, and `aggressive` candidates
- each candidate renders into an isolated workspace
- each candidate reruns compile and precision before benchmark
- each candidate benchmark records `median latency`
- candidates are ranked by `median latency` ascending
- `performance_candidate_review` allows the caller to select the final candidate
- `GET /jobs/{job_id}` exposes tuning summary fields

