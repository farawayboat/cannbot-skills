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

## Query a job

```bash
curl http://127.0.0.1:8000/jobs/<job_id>
```

## Run tests

```bash
python3 -m pytest tests/ascendc_operator_platform -v
```
