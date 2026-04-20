Headless platform core for AscendC operator generation.

Phase 1 contains:

- structured job state models
- generation and repair graphs
- hard gate service
- local metadata and artifact stores
- FastAPI API

## Install

```bash
python3 -m pip install -e platforms/ascendc_operator_platform
```

## Run the API

```bash
uvicorn platforms.ascendc_operator_platform.app.main:app --reload
```

## API surface

```bash
curl http://127.0.0.1:8000/jobs/<job_id>
```

The API is API-only HITL. Job responses include:

- raw persisted job state fields
- `runtime`: execution metadata including graph type, pause state, resume count, and checkpoint id
- `state_summary`: layered summary such as `PAUSED`, `READY_FOR_COMPILE`, or `PAUSED_CANCEL_REQUESTED`
- `interrupt`: the current interrupt envelope when the graph is paused

Key endpoints:

- `POST /jobs` creates a job and returns a runtime-aware summary. Supported platform pairs continue directly; unsupported `(target_soc, kernel_mode)` pairs pause for HITL and return `runtime.is_paused=true` plus an `interrupt`.
- `GET /jobs/{job_id}` returns the current job state with `runtime`, `state_summary`, and `interrupt`.
- `POST /jobs/{job_id}/repair` runs repair only for jobs already in a failed state and supports API-driven HITL pauses/resumes. Other job states are rejected with `409 Conflict`.
- `POST /jobs/{job_id}/resume` resumes either generation or repair with a structured decision payload:

```json
{
  "decision": {
    "action": "select",
    "selected_option": "ascend950-dag",
    "fields": {
      "operator_family": "demo"
    },
    "comment": "use dag"
  }
}
```

The API also accepts the legacy flat body for compatibility. Resume inputs are validated against the active interrupt and invalid client payloads return `422 Unprocessable Entity`.

- `GET /jobs/{job_id}/history` returns summary history entries, not raw checkpoint internals.
- `POST /jobs/{job_id}/cancel` marks `cancel_requested=true` and updates runtime/history summaries without introducing a terminal canceled status.
- Once a job is cancellation-requested, later `POST /jobs/{job_id}/resume` and `POST /jobs/{job_id}/repair` calls are rejected with `409 Conflict`.
- `POST /jobs/{job_id}/tune` runs tuning only for a `SUCCEEDED`, renderable baseline job that already has workspace/artifacts, spec/design/codegen state, and compile/precision reports in addition to passed compile and precision gates. It derives `safe`, `balanced`, and `aggressive` candidates, ranks passing candidates by median latency, exposes `best_candidate_id`, `selected_candidate_id`, and `tuning_status` in job summaries, and, when at least one candidate survives ranking, pauses at `performance_candidate_review` so the caller can confirm or override the default best candidate before final selection.

## Run tests

```bash
python3 -m pytest tests/ascendc_operator_platform -v
```
