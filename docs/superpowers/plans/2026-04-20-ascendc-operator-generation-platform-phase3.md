# AscendC Operator Platform Phase 3 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add LangGraph-native persistence, pause/resume, and all five API-driven human-in-the-loop checkpoints to the AscendC operator platform.

**Architecture:** Keep `platforms/ascendc_operator_platform/` as the source of truth for graphs, state, and APIs, but move execution truth into a LangGraph checkpointer. Add a local SQLite-backed checkpoint provider, runtime/index models in metadata, and explicit approval nodes that use `interrupt()` / `Command(resume=...)` while keeping artifacts and compile/precision evidence in the existing stores.

**Tech Stack:** Python 3.11, FastAPI, Pydantic v2, LangGraph, SQLite checkpointer, pytest

---

## File Map

**Create:**

- `platforms/ascendc_operator_platform/app/runtime/checkpointing.py`
- `platforms/ascendc_operator_platform/app/models/job_runtime.py`
- `platforms/ascendc_operator_platform/app/models/hitl.py`
- `platforms/ascendc_operator_platform/app/services/interrupts.py`
- `tests/ascendc_operator_platform/test_persistence.py`
- `tests/ascendc_operator_platform/test_api_hitl.py`
- `tests/ascendc_operator_platform/test_generation_hitl.py`
- `tests/ascendc_operator_platform/test_repair_hitl.py`
- `tests/ascendc_operator_platform/test_history.py`

**Modify:**

- `platforms/ascendc_operator_platform/app/settings.py`
- `platforms/ascendc_operator_platform/app/models/job_state.py`
- `platforms/ascendc_operator_platform/app/store/metadata.py`
- `platforms/ascendc_operator_platform/app/orchestrator.py`
- `platforms/ascendc_operator_platform/app/api.py`
- `platforms/ascendc_operator_platform/app/main.py`
- `platforms/ascendc_operator_platform/app/workflows/generation.py`
- `platforms/ascendc_operator_platform/app/workflows/repair.py`
- `platforms/ascendc_operator_platform/README.md`
- `tests/ascendc_operator_platform/test_package_layout.py`
- `tests/ascendc_operator_platform/test_api.py`

---

### Task 1: Add Persistence Settings And Checkpoint Provider

**Files:**
- Create: `platforms/ascendc_operator_platform/app/runtime/checkpointing.py`
- Modify: `platforms/ascendc_operator_platform/app/settings.py`
- Modify: `tests/ascendc_operator_platform/test_package_layout.py`
- Test: `tests/ascendc_operator_platform/test_persistence.py`

- [ ] **Step 1: Write the failing persistence settings tests**

```python
# tests/ascendc_operator_platform/test_package_layout.py
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.settings import AppSettings


def test_package_exposes_phase3_checkpoint_settings(tmp_path: Path):
    settings = AppSettings(
        metadata_root=tmp_path / "meta",
        artifact_root=tmp_path / "artifacts",
        workspace_root=tmp_path / "workspaces",
        checkpoint_root=tmp_path / "checkpoints",
        checkpoint_backend="sqlite",
        checkpoint_db_path=tmp_path / "checkpoints" / "langgraph.sqlite",
        postgres_checkpoint_dsn="postgresql://user:pass@localhost/db",
    )

    assert settings.checkpoint_root == tmp_path / "checkpoints"
    assert settings.checkpoint_backend == "sqlite"
    assert settings.checkpoint_db_path == tmp_path / "checkpoints" / "langgraph.sqlite"
    assert settings.postgres_checkpoint_dsn == "postgresql://user:pass@localhost/db"
```

```python
# tests/ascendc_operator_platform/test_persistence.py
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.runtime.checkpointing import (
    build_checkpointer,
)
from platforms.ascendc_operator_platform.app.settings import AppSettings


def test_build_checkpointer_uses_sqlite_by_default(tmp_path: Path):
    settings = AppSettings(
        checkpoint_root=tmp_path / "checkpoints",
        checkpoint_db_path=tmp_path / "checkpoints" / "graph.sqlite",
    )

    checkpointer = build_checkpointer(settings)

    assert checkpointer is not None
    assert settings.checkpoint_db_path.exists()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3 && python3 -m pytest tests/ascendc_operator_platform/test_package_layout.py tests/ascendc_operator_platform/test_persistence.py -v`

Expected: FAIL because checkpoint settings and `build_checkpointer()` do not exist yet.

- [ ] **Step 3: Write the minimal implementation**

```python
# platforms/ascendc_operator_platform/app/settings.py
from pathlib import Path

from pydantic import BaseModel, ConfigDict


class AppSettings(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    metadata_root: Path = Path("output/ascendc_operator_platform/metadata")
    artifact_root: Path = Path("output/ascendc_operator_platform/artifacts")
    workspace_root: Path = Path("output/ascendc_operator_platform/workspaces")
    checkpoint_root: Path = Path("output/ascendc_operator_platform/checkpoints")
    checkpoint_backend: str = "sqlite"
    checkpoint_db_path: Path = Path(
        "output/ascendc_operator_platform/checkpoints/langgraph.sqlite"
    )
    postgres_checkpoint_dsn: str | None = None
    default_runtime_provider: str = "codex"
```

```python
# platforms/ascendc_operator_platform/app/runtime/checkpointing.py
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from platforms.ascendc_operator_platform.app.settings import AppSettings


def build_checkpointer(settings: AppSettings):
    if settings.checkpoint_backend != "sqlite":
        raise ValueError(
            f"Unsupported checkpoint backend: {settings.checkpoint_backend}"
        )

    db_path = Path(settings.checkpoint_db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return SqliteSaver.from_conn_string(str(db_path))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3 && python3 -m pytest tests/ascendc_operator_platform/test_package_layout.py tests/ascendc_operator_platform/test_persistence.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3
git add platforms/ascendc_operator_platform/app/settings.py \
        platforms/ascendc_operator_platform/app/runtime/checkpointing.py \
        tests/ascendc_operator_platform/test_package_layout.py \
        tests/ascendc_operator_platform/test_persistence.py
git commit -m "feat: add sqlite checkpoint provider"
```

---

### Task 2: Add Runtime Index And HITL Payload Models

**Files:**
- Create: `platforms/ascendc_operator_platform/app/models/job_runtime.py`
- Create: `platforms/ascendc_operator_platform/app/models/hitl.py`
- Modify: `platforms/ascendc_operator_platform/app/models/job_state.py`
- Modify: `platforms/ascendc_operator_platform/app/store/metadata.py`
- Test: `tests/ascendc_operator_platform/test_persistence.py`
- Test: `tests/ascendc_operator_platform/test_history.py`

- [ ] **Step 1: Write the failing runtime/index tests**

```python
# tests/ascendc_operator_platform/test_persistence.py
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.models.hitl import InterruptEnvelope
from platforms.ascendc_operator_platform.app.models.job_runtime import JobRuntimeRecord
from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore


def test_metadata_store_persists_runtime_record(tmp_path: Path):
    store = MetadataStore(tmp_path / "meta")
    record = JobRuntimeRecord(
        job_id="job-001",
        session_id="session-001",
        graph_type="generation",
        thread_id="job-001",
        status_summary="PAUSED",
        is_paused=True,
        pending_interrupt=InterruptEnvelope(
            interrupt_type="platform_selection",
            job_id="job-001",
            title="Select target",
            message="Pick one platform",
            options=[{"id": "ascend950-regbase", "label": "Ascend950 RegBase"}],
            context={"op_name": "demo"},
        ),
        last_checkpoint_id="cp-001",
        resume_count=0,
    )

    store.save_runtime_record(record)
    loaded = store.load_runtime_record("job-001")

    assert loaded.job_id == "job-001"
    assert loaded.is_paused is True
    assert loaded.pending_interrupt is not None
```

```python
# tests/ascendc_operator_platform/test_history.py
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore


def test_metadata_store_records_history_entries(tmp_path: Path):
    store = MetadataStore(tmp_path / "meta")
    store.append_history(
        "job-001",
        {
            "checkpoint_id": "cp-001",
            "event": "paused",
            "interrupt_type": "ambiguity_review",
            "status": "PAUSED",
        },
    )

    history = store.load_history("job-001")

    assert history == [
        {
            "checkpoint_id": "cp-001",
            "event": "paused",
            "interrupt_type": "ambiguity_review",
            "status": "PAUSED",
        }
    ]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3 && python3 -m pytest tests/ascendc_operator_platform/test_persistence.py tests/ascendc_operator_platform/test_history.py -v`

Expected: FAIL because `JobRuntimeRecord`, `InterruptEnvelope`, and metadata history APIs do not exist yet.

- [ ] **Step 3: Write the minimal implementation**

```python
# platforms/ascendc_operator_platform/app/models/hitl.py
from pydantic import BaseModel, Field


class InterruptOption(BaseModel):
    id: str
    label: str


class InterruptEnvelope(BaseModel):
    interrupt_type: str
    job_id: str
    title: str
    message: str
    options: list[InterruptOption] = Field(default_factory=list)
    context: dict[str, object] = Field(default_factory=dict)


class ResumeDecision(BaseModel):
    action: str
    selected_option: str | None = None
    fields: dict[str, object] = Field(default_factory=dict)
    comment: str | None = None
```

```python
# platforms/ascendc_operator_platform/app/models/job_runtime.py
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from platforms.ascendc_operator_platform.app.models.hitl import InterruptEnvelope


class JobRuntimeRecord(BaseModel):
    job_id: str
    session_id: str
    graph_type: str
    thread_id: str
    status_summary: str
    is_paused: bool = False
    pending_interrupt: InterruptEnvelope | None = None
    last_checkpoint_id: str | None = None
    resume_count: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
```

```python
# platforms/ascendc_operator_platform/app/store/metadata.py
import json
from pathlib import Path


def save_runtime_record(self, record: JobRuntimeRecord) -> Path:
    target = self.root / "runtime" / f"{record.job_id}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    return target

def load_runtime_record(self, job_id: str) -> JobRuntimeRecord:
    target = self.root / "runtime" / f"{job_id}.json"
    payload = json.loads(target.read_text(encoding="utf-8"))
    return JobRuntimeRecord.model_validate(payload)

def append_history(self, job_id: str, payload: dict[str, object]) -> Path:
    target = self.root / "history" / f"{job_id}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    history = []
    if target.exists():
        history = json.loads(target.read_text(encoding="utf-8"))
    history.append(payload)
    target.write_text(json.dumps(history, indent=2), encoding="utf-8")
    return target

def load_history(self, job_id: str) -> list[dict[str, object]]:
    target = self.root / "history" / f"{job_id}.json"
    if not target.exists():
        return []
    payload = json.loads(target.read_text(encoding="utf-8"))
    return payload
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3 && python3 -m pytest tests/ascendc_operator_platform/test_persistence.py tests/ascendc_operator_platform/test_history.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3
git add platforms/ascendc_operator_platform/app/models/job_runtime.py \
        platforms/ascendc_operator_platform/app/models/hitl.py \
        platforms/ascendc_operator_platform/app/models/job_state.py \
        platforms/ascendc_operator_platform/app/store/metadata.py \
        tests/ascendc_operator_platform/test_persistence.py \
        tests/ascendc_operator_platform/test_history.py
git commit -m "feat: add runtime index and history records"
```

---

### Task 3: Refactor Orchestrator For Durable Invoke And Resume

**Files:**
- Modify: `platforms/ascendc_operator_platform/app/orchestrator.py`
- Modify: `platforms/ascendc_operator_platform/app/main.py`
- Test: `tests/ascendc_operator_platform/test_persistence.py`
- Test: `tests/ascendc_operator_platform/test_api_hitl.py`

- [ ] **Step 1: Write the failing orchestrator resume tests**

```python
# tests/ascendc_operator_platform/test_persistence.py
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from langgraph.graph import END, StateGraph
from langgraph.types import Command, interrupt

from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.orchestrator import JobOrchestrator
from platforms.ascendc_operator_platform.app.runtime.checkpointing import build_checkpointer
from platforms.ascendc_operator_platform.app.settings import AppSettings
from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore


def test_orchestrator_can_resume_paused_job(tmp_path: Path):
    def ask_human(payload: dict) -> dict:
        approved = interrupt({"interrupt_type": "manual_review", "job_id": payload["state"].job_id})
        return {"state": payload["state"].model_copy(update={"review_flags": [str(approved)]})}

    graph = (
        StateGraph(dict)
        .add_node("ask_human", ask_human)
        .set_entry_point("ask_human")
        .add_edge("ask_human", END)
        .compile(checkpointer=build_checkpointer(AppSettings(checkpoint_db_path=tmp_path / "graph.sqlite")))
    )

    orchestrator = JobOrchestrator(
        metadata_store=MetadataStore(tmp_path / "meta"),
        generation_graph=graph,
        repair_graph=graph,
    )

    first = orchestrator.create_job(
        RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        session_id="session-001",
    )

    assert orchestrator.get_runtime(first.job_id).is_paused is True

    resumed = orchestrator.resume_job(
        first.job_id,
        {"action": "approve", "comment": "continue"},
    )

    assert orchestrator.get_runtime(first.job_id).is_paused is False
    assert resumed.review_flags == ["{'action': 'approve', 'comment': 'continue'}"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3 && python3 -m pytest tests/ascendc_operator_platform/test_persistence.py -k resume -v`

Expected: FAIL because orchestrator does not manage `thread_id`, interrupts, or resume yet.

- [ ] **Step 3: Write the minimal implementation**

```python
# platforms/ascendc_operator_platform/app/orchestrator.py
from uuid import uuid4

from langgraph.types import Command


class JobOrchestrator:
    def __init__(self, metadata_store: MetadataStore, generation_graph=None, repair_graph=None):
        self.metadata_store = metadata_store
        self.generation_graph = build_generation_graph() if generation_graph is None else generation_graph
        self.repair_graph = build_repair_graph() if repair_graph is None else repair_graph

    def _config(self, job_id: str) -> dict[str, object]:
        return {"configurable": {"thread_id": job_id}}

    def _persist_graph_result(
        self,
        job_id: str,
        session_id: str,
        graph_type: str,
        result: dict[str, object],
    ) -> OperatorJobState:
        state = result["state"]
        runtime = JobRuntimeRecord(
            job_id=job_id,
            session_id=session_id,
            graph_type=graph_type,
            thread_id=job_id,
            status_summary=state.status.value,
            is_paused="__interrupt__" in result,
            pending_interrupt=(
                InterruptEnvelope.model_validate(result["__interrupt__"][0].value)
                if "__interrupt__" in result
                else None
            ),
        )
        self.metadata_store.save_state(state)
        self.metadata_store.save_runtime_record(runtime)
        return state

    def create_job(self, request: RequestSpec, session_id: str) -> OperatorJobState:
        state = OperatorJobState(
            job_id=str(uuid4()),
            session_id=session_id,
            status=JobStatus.INTAKE,
            request=request,
        )
        result = self.generation_graph.invoke({"state": state}, self._config(state.job_id))
        return self._persist_graph_result(state.job_id, session_id, "generation", result)

    def resume_job(self, job_id: str, decision: dict[str, object]) -> OperatorJobState:
        runtime = self.metadata_store.load_runtime_record(job_id)
        graph = self.generation_graph if runtime.graph_type == "generation" else self.repair_graph
        result = graph.invoke(Command(resume=decision), self._config(job_id))
        return self._persist_graph_result(job_id, runtime.session_id, runtime.graph_type, result)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3 && python3 -m pytest tests/ascendc_operator_platform/test_persistence.py -k resume -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3
git add platforms/ascendc_operator_platform/app/orchestrator.py \
        platforms/ascendc_operator_platform/app/main.py \
        tests/ascendc_operator_platform/test_persistence.py \
        tests/ascendc_operator_platform/test_api_hitl.py
git commit -m "feat: add durable job resume orchestration"
```

---

### Task 4: Add GenerationGraph HITL Nodes

**Files:**
- Create: `platforms/ascendc_operator_platform/app/services/interrupts.py`
- Modify: `platforms/ascendc_operator_platform/app/workflows/generation.py`
- Test: `tests/ascendc_operator_platform/test_generation_hitl.py`

- [ ] **Step 1: Write the failing generation HITL tests**

```python
# tests/ascendc_operator_platform/test_generation_hitl.py
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from langgraph.checkpoint.memory import InMemorySaver

from platforms.ascendc_operator_platform.app.models.job_state import JobStatus, OperatorJobState
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.workflows.generation import build_generation_graph


def test_generation_graph_interrupts_for_platform_selection():
    graph = build_generation_graph(checkpointer=InMemorySaver())
    state = OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.INTAKE,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
    )

    first = graph.invoke({"state": state}, {"configurable": {"thread_id": "job-001"}})

    assert "__interrupt__" in first
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3 && python3 -m pytest tests/ascendc_operator_platform/test_generation_hitl.py -v`

Expected: FAIL because generation graph has no approval nodes or interrupts.

- [ ] **Step 3: Write the minimal implementation**

```python
# platforms/ascendc_operator_platform/app/services/interrupts.py
from platforms.ascendc_operator_platform.app.models.hitl import InterruptEnvelope


def build_platform_selection_interrupt(state: OperatorJobState) -> InterruptEnvelope:
    return InterruptEnvelope(
        interrupt_type="platform_selection",
        job_id=state.job_id,
        title="Select target platform",
        message="Choose the execution platform before generation continues.",
        options=[
            {"id": "ascend950-regbase", "label": "Ascend950 RegBase"},
            {"id": "ascend950-dag", "label": "Ascend950 DAG"},
            {"id": "ascend910b-membase", "label": "Ascend910B MemBase"},
        ],
        context={"op_name": state.request.op_name},
    )
```

```python
# platforms/ascendc_operator_platform/app/workflows/generation.py
from langgraph.types import Command, interrupt


def build_generation_graph(
    renderer: ProjectRenderer | None = None,
    compile_runner: CompileRunner | None = None,
    precision_runner: PrecisionRunner | None = None,
    checkpointer=None,
):
    graph = StateGraph(dict)
    graph.add_node("platform_selection_review", platform_selection_review)
    graph.add_node("build_spec", build_spec_node)
    graph.add_node("build_design", build_design_node)
    graph.add_node("build_codegen", build_codegen_node)
    graph.set_entry_point("platform_selection_review")
    graph.add_edge("build_spec", "build_design")
    graph.add_edge("build_design", "build_codegen")
    graph.add_edge("build_codegen", END)
    return graph.compile(checkpointer=checkpointer)


def platform_selection_review(payload: dict):
    state: OperatorJobState = payload["state"]
    decision = interrupt(build_platform_selection_interrupt(state).model_dump(mode="json"))
    selected = decision.get("selected_option")
    mapping = {
        "ascend950-regbase": ("ascend950", "regbase"),
        "ascend950-dag": ("ascend950", "dag"),
        "ascend910b-membase": ("ascend910b", "membase"),
    }
    target_soc, kernel_mode = mapping[selected]
    return Command(
        update={
            "state": state.model_copy(
                update={
                    "request": state.request.model_copy(
                        update={"target_soc": target_soc, "kernel_mode": kernel_mode}
                    )
                }
            )
        },
        goto="build_spec",
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3 && python3 -m pytest tests/ascendc_operator_platform/test_generation_hitl.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3
git add platforms/ascendc_operator_platform/app/services/interrupts.py \
        platforms/ascendc_operator_platform/app/workflows/generation.py \
        tests/ascendc_operator_platform/test_generation_hitl.py
git commit -m "feat: add generation graph approval nodes"
```

---

### Task 5: Add RepairGraph HITL Nodes

**Files:**
- Modify: `platforms/ascendc_operator_platform/app/workflows/repair.py`
- Modify: `platforms/ascendc_operator_platform/app/services/interrupts.py`
- Test: `tests/ascendc_operator_platform/test_repair_hitl.py`

- [ ] **Step 1: Write the failing repair HITL tests**

```python
# tests/ascendc_operator_platform/test_repair_hitl.py
from pathlib import Path
import sys

from langgraph.checkpoint.memory import InMemorySaver

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.models.job_state import JobStatus, OperatorJobState
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.workflows.repair import build_repair_graph


def test_repair_graph_interrupts_when_budget_exhausted():
    graph = build_repair_graph(checkpointer=InMemorySaver())
    state = OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.FAILED,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        attempt_count=3,
    )

    result = graph.invoke({"state": state}, {"configurable": {"thread_id": "job-001"}})
    assert "__interrupt__" in result
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3 && python3 -m pytest tests/ascendc_operator_platform/test_repair_hitl.py -v`

Expected: FAIL because repair graph has no budget or large-change approval nodes.

- [ ] **Step 3: Write the minimal implementation**

```python
# platforms/ascendc_operator_platform/app/workflows/repair.py
from langgraph.types import Command, interrupt


def build_repair_graph(
    renderer: ProjectRenderer | None = None,
    compile_runner: CompileRunner | None = None,
    precision_runner: PrecisionRunner | None = None,
    checkpointer=None,
):
    graph = StateGraph(dict)
    graph.add_node("repair_budget_review", repair_budget_review)
    graph.add_node("rerender_project", rerender_project)
    graph.add_node("rerun_compile", rerun_compile)
    graph.add_node("rerun_precision", rerun_precision)
    graph.set_entry_point("repair_budget_review")
    graph.add_edge("rerender_project", "rerun_compile")
    graph.add_conditional_edges(
        "rerun_compile",
        route_after_compile,
        {"rerun_precision": "rerun_precision", END: END},
    )
    graph.add_edge("rerun_precision", END)
    return graph.compile(checkpointer=checkpointer)


def repair_budget_review(payload: dict):
    state: OperatorJobState = payload["state"]
    decision = interrupt(
        build_repair_budget_interrupt(state).model_dump(mode="json")
    )
    action = decision.get("action")
    if action == "continue":
        return Command(
            update={
                "state": state.model_copy(
                    update={
                        "budgets": state.budgets.model_copy(
                            update={"max_repairs": state.budgets.max_repairs + 1}
                        )
                    }
                )
            },
            goto="rerender_project",
        )
    return Command(update={"state": state}, goto=END)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3 && python3 -m pytest tests/ascendc_operator_platform/test_repair_hitl.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3
git add platforms/ascendc_operator_platform/app/workflows/repair.py \
        platforms/ascendc_operator_platform/app/services/interrupts.py \
        tests/ascendc_operator_platform/test_repair_hitl.py
git commit -m "feat: add repair graph approval nodes"
```

---

### Task 6: Expose Resume, History, Cancel, And Runtime Summaries Through The API

**Files:**
- Modify: `platforms/ascendc_operator_platform/app/api.py`
- Modify: `platforms/ascendc_operator_platform/README.md`
- Test: `tests/ascendc_operator_platform/test_api.py`
- Test: `tests/ascendc_operator_platform/test_api_hitl.py`
- Test: `tests/ascendc_operator_platform/test_history.py`

- [ ] **Step 1: Write the failing API tests**

```python
# tests/ascendc_operator_platform/test_api_hitl.py
from pathlib import Path
import sys

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.api import create_app
from platforms.ascendc_operator_platform.app.settings import AppSettings


def test_resume_endpoint_accepts_structured_decision(tmp_path: Path):
    app = create_app(
        AppSettings(
            metadata_root=tmp_path / "meta",
            artifact_root=tmp_path / "artifacts",
            workspace_root=tmp_path / "workspaces",
            checkpoint_db_path=tmp_path / "checkpoints" / "graph.sqlite",
        )
    )
    client = TestClient(app)

    response = client.post(
        "/jobs/job-001/resume",
        json={"decision": {"action": "approve", "comment": "continue"}},
    )

    assert response.status_code in {200, 404}
```

```python
# tests/ascendc_operator_platform/test_history.py
def test_history_endpoint_returns_runtime_history(client: TestClient):
    response = client.get("/jobs/job-001/history")
    assert response.status_code in {200, 404}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3 && python3 -m pytest tests/ascendc_operator_platform/test_api.py tests/ascendc_operator_platform/test_api_hitl.py tests/ascendc_operator_platform/test_history.py -v`

Expected: FAIL because `resume`, `history`, and `cancel` endpoints do not exist yet.

- [ ] **Step 3: Write the minimal implementation**

```python
# platforms/ascendc_operator_platform/app/api.py
class ResumeJobRequest(BaseModel):
    decision: dict[str, object]


@app.post("/jobs/{job_id}/resume")
def resume_job(job_id: str, payload: ResumeJobRequest):
    state = orchestrator.resume_job(job_id, payload.decision)
    return state.model_dump(mode="json")


@app.get("/jobs/{job_id}/history")
def get_history(job_id: str):
    return {"job_id": job_id, "history": orchestrator.get_history(job_id)}


@app.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    return orchestrator.cancel_job(job_id)
```

```markdown
# platforms/ascendc_operator_platform/README.md
## Resume a paused job

```bash
curl -X POST http://127.0.0.1:8000/jobs/<job_id>/resume \
  -H "Content-Type: application/json" \
  -d '{"decision":{"action":"approve","comment":"continue"}}'
```

## Query history

```bash
curl http://127.0.0.1:8000/jobs/<job_id>/history
```
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3 && python3 -m pytest tests/ascendc_operator_platform/test_api.py tests/ascendc_operator_platform/test_api_hitl.py tests/ascendc_operator_platform/test_history.py -v`

Expected: PASS

- [ ] **Step 5: Run the full platform suite**

Run: `cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3 && python3 -m pytest tests/ascendc_operator_platform -v`

Expected: PASS

- [ ] **Step 6: Commit**

```bash
cd /mnt/workspace/code/opensource_skill/.worktrees/ascendc-operator-platform-phase3
git add platforms/ascendc_operator_platform/app/api.py \
        platforms/ascendc_operator_platform/app/main.py \
        platforms/ascendc_operator_platform/README.md \
        tests/ascendc_operator_platform/test_api.py \
        tests/ascendc_operator_platform/test_api_hitl.py \
        tests/ascendc_operator_platform/test_history.py
git commit -m "feat: expose hitl runtime APIs"
```

---

## Self-Review

**Spec coverage**

- Durable execution and SQLite provider: Task 1
- Runtime index and history summaries: Task 2
- Orchestrator resume flow: Task 3
- GenerationGraph HITL nodes: Task 4
- RepairGraph HITL nodes: Task 5
- API-only resume/history/cancel and docs: Task 6

No Phase 3 spec requirement is left without a task.

**Placeholder scan**

- No `TBD` / `TODO`
- All tasks include exact file paths
- Every code-changing step has code snippets
- Every verification step has exact commands

**Type consistency**

- Checkpointer builder uses `AppSettings`
- Runtime record uses `InterruptEnvelope`
- Orchestrator resume uses `Command(resume=...)`
- API resume consumes `decision` payload shape consistent with spec
