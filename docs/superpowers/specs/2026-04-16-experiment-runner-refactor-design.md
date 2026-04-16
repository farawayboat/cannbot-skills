# Experiment Framework Core / Benchmark Refactor

## Problem

The current `scripts/fusion_ops/experiment/` package is still organized as a
single-benchmark codebase.

The main issues are:

1. `agent_runner.py` mixes two different responsibilities:
   - generic agent-session execution
   - `op_create`-specific prompt, continuation, milestone, and success logic
2. `__main__.py` directly imports and orchestrates `generator`, `evaluator`,
   `report`, `analyzer`, `optimizer`, and other modules as if there is only one
   benchmark in the framework.
3. The current manifest schema is benchmark-specific. Root-level code must
   understand `operators`, `test_matrix`, `scoring`, and other `op_create`
   fields just to load a manifest.
4. The current runtime path is hard-coded around Claude/OpenCode assumptions.
   Adding Codex by extending `if backend == ...` branches would further entangle
   framework code and benchmark logic.
5. Some modules that should remain framework infrastructure
   (`history`, `resume`, `sandbox`, `session_analyzer`) were incorrectly treated
   as if they should move into the benchmark package.

In practice, this means adding a new benchmark such as `op_modify` or
`fusion_opt` would require copying most of the framework instead of plugging a
new package into a stable core.

## Goal

Refactor the experiment framework into:

1. a reusable **framework core**
2. a benchmark package for the current operator-generation workflow
3. a runtime abstraction that supports `claude`, `opencode`, and `codex`
4. a manifest and CLI structure that route by benchmark explicitly

## Non-Goals

This refactor does not attempt to:

- implement a second benchmark in the same change
- preserve the old manifest schema as the main path
- keep the old "single benchmark" import layout as a compatibility layer
- provide Claude-equivalent deep session-trace analysis for every runtime on day 1

## Target Architecture

```text
scripts/fusion_ops/experiment/
  __init__.py
  __main__.py                 # root CLI: envelope parsing, registry, dispatch
  registry.py                 # benchmark registration and lookup
  manifest_envelope.py        # parse schema_version / benchmark / runtime
  runner.py                   # generic session execution via runtime adapters
  session_analyzer.py         # generic Claude JSONL analysis utilities
  history.py                  # framework-level run history
  resume.py                   # framework-level progress state model
  sandbox.py                  # framework-level worktree isolation
  benchmarks/
    __init__.py
    op_create/
      __init__.py
      cli.py
      manifest.py
      types.py
      orchestrator.py
      generator.py
      evaluator.py
      analyzer.py
      report.py
      scorer.py
      optimizer.py
      code_review.py
      qualifier.py
      manifest_builder.py
      precision.py
      cannsim.py
      eval_backends/
        __init__.py
        base.py
        cannsim_backend.py
        pytorch_backend.py
      manifests/
        smoke_test.json
        ascend910b_membase.json
        ascend950_regbase.json
```

## Layer Boundaries

### Framework Core

The framework core owns infrastructure that should be reusable across any
benchmark:

- benchmark registration and routing
- manifest envelope parsing
- generic agent runtime invocation
- generic session-log discovery and parsing
- run history and comparison
- resume progress state
- sandbox / worktree isolation

These modules stay at `scripts/fusion_ops/experiment/`:

- `__main__.py`
- `registry.py`
- `manifest_envelope.py`
- `runner.py`
- `session_analyzer.py`
- `history.py`
- `resume.py`
- `sandbox.py`

### Benchmark Package: `op_create`

`benchmarks/op_create/` owns the business logic for the current
"generate a new operator" workflow:

- benchmark-specific manifest payload parsing
- prompt construction
- continuation strategy
- milestone detection
- generation orchestration
- evaluation and scoring
- failure analysis
- report generation
- optimization and code review
- qualification and catalog-to-manifest conversion

This package must not own framework infrastructure such as root CLI routing,
generic runtime invocation, or run-history storage.

## Runtime Abstraction

### Motivation

The current code uses `backend` for two unrelated concepts:

1. agent runtime provider (`claude`, `opencode`, future `codex`)
2. evaluation backend (`cannsim`, `pytorch`)

This refactor splits those concepts:

- `runtime.provider` means the agent runtime used to execute prompt-driven work
- `eval_backends/` means the benchmark evaluation backend

### Public API

`runner.py` becomes the framework-level session entry point.

```python
@dataclass
class SessionRequest:
    prompt: str
    cwd: Path
    model: str | None = None
    timeout: int = 5400
    log_dir: Path | None = None
    log_prefix: str = "session"
    sandbox_mode: str | None = None
    max_turns: int | None = None
    allowed_tools: str | None = None
    capture_trace: bool = True


@dataclass
class SessionResult:
    success: bool
    output: str
    log_file: str
    duration: float
    timed_out: bool
    runtime: str
    session_id: str | None = None
    trace_ref: str | None = None
    metadata: dict[str, object] | None = None


def run_session(
    request: SessionRequest,
    *,
    runtime_provider: str,
) -> SessionResult:
    """Dispatch the request to the selected runtime adapter."""
```

### Runtime Adapters

`runner.py` internally dispatches to runtime adapters:

- `ClaudeRuntime`
- `OpenCodeRuntime`
- `CodexRuntime`

Each adapter is responsible for:

- command construction
- subprocess execution
- timeout / idle handling where applicable
- log writing
- optional trace/session identifier capture

`op_create` does not construct runtime-specific commands directly.

### Codex Support

Codex is a first-class runtime in this design.

Use `codex exec` for non-interactive execution. The adapter should support:

- `--cd`
- `--model`
- `--sandbox`
- `--json` when trace-like structured output is needed
- `--output-last-message` for stable final-response capture

The design does **not** require Codex to produce the same trace artifacts as
Claude in phase 1. Instead:

- `SessionResult.session_id` is optional
- `SessionResult.trace_ref` is optional
- `op_create.analyzer` becomes runtime-aware
  - Claude: use existing JSONL deep analysis when trace is available
  - Codex: use stdout/log level analysis in phase 1

## Manifest Design

### Envelope Schema

The root CLI must be able to route a manifest without understanding benchmark
payload fields. To support that, manifests gain a framework-level envelope:

```json
{
  "schema_version": 2,
  "benchmark": "op_create",
  "meta": {
    "experiment_id": "ascend950_regbase_smoke",
    "description": "regbase operator creation benchmark"
  },
  "runtime": {
    "provider": "codex",
    "model": "gpt-5.4",
    "sandbox_mode": "danger-full-access",
    "max_turns": 200,
    "allowed_tools": "*"
  },
  "spec": {
    "cann": "/usr/local/Ascend/ascend-toolkit/latest",
    "target_soc": "ascend950",
    "skip_compile": false,
    "operators": [],
    "test_matrix": {},
    "scoring": {},
    "thresholds": {}
  }
}
```

### Ownership

- `manifest_envelope.py` parses:
  - `schema_version`
  - `benchmark`
  - `meta`
  - `runtime`
- `benchmarks/op_create/manifest.py` parses:
  - `spec`
  - `operators`
  - `test_matrix`
  - `scoring`
  - `thresholds`

The old top-level `backend` field is removed. Runtime selection moves under
`runtime.provider`.

## CLI Routing

### Root CLI Responsibilities

`experiment/__main__.py` becomes a framework entry point, not a benchmark
implementation. It is responsible for:

- loading the manifest envelope
- resolving the benchmark plugin from the registry
- routing commands to the benchmark CLI
- hosting truly global commands

### Root-Level Commands

Keep these commands at the framework root:

- `benchmarks`
- `validate-manifest`
- `history`
- `compare`
- `isolate`

These commands either operate on framework concepts or do not require benchmark
business logic.

### Benchmark-Owned Commands

`op_create.cli` owns:

- `run`
- `eval`
- `report`
- `status`
- `analyze`
- `optimize`
- `auto`
- `qualify`
- `resume`

`resume` is routed from root through the registry because resuming an execution
requires benchmark-specific continuation logic after progress is loaded.

### Registry Contract

`registry.py` should expose a thin plugin contract:

```python
@dataclass
class BenchmarkPlugin:
    name: str
    register_commands: Callable[[argparse._SubParsersAction], None]
    load_spec: Callable[[Path], object]
    dispatch: Callable[[argparse.Namespace], int]
```

The root CLI should know only how to:

- read the manifest envelope
- find the benchmark plugin
- transfer control to that plugin

It must not import `evaluator`, `analyzer`, `report`, or other benchmark
implementation modules directly.

## `op_create` Internal Design

### Module Roles

`benchmarks/op_create/` should be organized as follows:

- `manifest.py`
  - parse the `spec` payload into typed benchmark objects
- `types.py`
  - define `GenerationResult`, `GenerationStep`, `MilestoneState`, and related
    benchmark-local data structures
- `cli.py`
  - register benchmark commands and orchestrate module calls
- `orchestrator.py`
  - prompt construction
  - stale artifact cleanup
  - milestone checks
  - continuation loop
  - final generation assessment
- `generator.py`
  - snapshot original code
  - hide / restore original
  - sandbox collection
  - `gen_results` serialization
- `evaluator.py`
  - gates, build, perf, precision, score
- `analyzer.py`
  - post-mortem analysis, cross-operator analysis, runtime-aware session use
- `report.py`
  - per-operator and experiment summary rendering
- `optimizer.py`
  - optimization loop over benchmark analysis output
- `code_review.py`
  - LLM review for generated operator code
- `qualifier.py`
  - prequalification workflow for operator selection
- `manifest_builder.py`
  - catalog to `op_create` manifest generation
- `precision.py`
  - precision helper logic
- `cannsim.py`
  - benchmark-specific simulator integration helpers
- `eval_backends/`
  - benchmark evaluation backends only

### Required Refactor Inside `op_create`

The benchmark must stop reusing `scripts.fusion_ops.generate.pipeline` result
types as its public contract. Introduce `types.py` so that `op_create`
internals own their own data model instead of borrowing from the old pipeline
module.

### Generation Flow

The `run` flow should become:

```text
root __main__.py
  -> manifest_envelope.load(...)
  -> registry.resolve("op_create")
  -> op_create.cli.cmd_run(...)
  -> op_create.manifest.load_spec(...)
  -> op_create.generator.generate_ai_version(...)
  -> op_create.orchestrator.run_operator_session(...)
  -> experiment.runner.run_session(...)
  -> op_create.evaluator.evaluate_operator(...)
  -> op_create.report.write_operator_report(...)
  -> op_create.analyzer.analyze_experiment(...)
```

### Continuation Logic

Continuation remains benchmark-specific and stays in `orchestrator.py`.

That module owns:

- initial prompt construction
- continuation prompt construction
- milestone checks
- success assessment
- cleanup of stale artifacts before the first round

The cleanup step is mandatory. Without it, milestone detection can read stale
files from previous runs and incorrectly skip continuation or report success.

## Provider-Aware Analysis

`session_analyzer.py` stays framework-level, but deep trace analysis must be
treated as runtime-dependent.

Phase 1 behavior:

- Claude:
  - continue using JSONL-based trace discovery and parsing
- OpenCode:
  - keep existing log-based behavior where possible
- Codex:
  - analyze stdout and persisted logs only in phase 1

The analyzer must not assume every runtime yields a Claude-style `session_id`.

## Migration Strategy

### Phase 1: Build Framework Core

Create and wire:

- `manifest_envelope.py`
- `registry.py`
- `runner.py` with runtime adapters
- root CLI support for benchmark routing

Keep these in the core layer:

- `session_analyzer.py`
- `history.py`
- `resume.py`
- `sandbox.py`

Completion criteria:

- root can read `schema_version`, `benchmark`, and `runtime`
- root can route to a benchmark package
- `runner.py` can execute Claude, OpenCode, and Codex sessions

### Phase 2: Move `op_create` Into a Benchmark Package

Create `benchmarks/op_create/` and migrate the current operator-generation
business modules.

Also:

- rename `backends/` to `eval_backends/`
- add `types.py`
- remove direct root-level imports of benchmark internals

Completion criteria:

- `op_create` owns all operator-generation semantics
- `op_create` no longer depends on root CLI orchestration
- runtime invocation only happens through `experiment.runner`

### Phase 3: Rewrite Root CLI Dispatch

Refactor `__main__.py` so it:

- registers root-level commands
- loads manifest envelopes
- routes benchmark commands through the registry

Completion criteria:

- root no longer imports `generator`, `evaluator`, `analyzer`, `report`, or
  other benchmark modules directly
- benchmark-specific commands are handled by `op_create.cli`

### Phase 4: Switch to the New Manifest Schema

Move example manifests into:

- `benchmarks/op_create/manifests/`

Require the new envelope structure:

- `schema_version`
- `benchmark`
- `meta`
- `runtime`
- `spec`

Completion criteria:

- all maintained manifests use schema version 2
- runtime selection is expressed through `runtime.provider`
- old top-level `backend` is removed

### Phase 5: Update Tests and Remove Old Paths

Add or update tests for:

- manifest envelope parsing
- benchmark registry lookup
- `runner.py` runtime command construction
- Codex runtime invocation path
- root CLI to benchmark CLI routing
- `op_create` manifest parsing
- resume routing from `run_dir`

After tests pass, remove:

- old `agent_runner.py`
- old direct-import assumptions in root CLI
- obsolete manifest shape handling

## Verification Expectations

Before deleting old paths, verification should include:

1. unit tests for root routing and manifest parsing
2. unit tests for runtime adapter command construction
3. benchmark command tests for `run`, `analyze`, and `resume`
4. at least one manifest fixture using `runtime.provider = "codex"`

## Open Implementation Constraint

The framework should support Codex as a runtime in phase 1, but must not claim
full Claude-equivalent session introspection for Codex until a stable persisted
trace format is verified in practice.
