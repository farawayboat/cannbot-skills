# Experiment Framework Enhancement Design

Date: 2026-04-09
Status: Draft

## Summary

Enhance the existing experiment framework (`scripts/fusion_ops/experiment/`) to support: automated operator qualification, 910b real-device testing, experiment version management with A/B comparison, resumable execution, and git worktree-based sandbox isolation.

## Goals

1. **Operator qualification**: Pre-scan operators from `operator_catalog.json`, verify original code can compile and produce performance baselines, output `qualified_operators.json`
2. **910b real-device testing**: PyTorch (torch_npu) based performance benchmarking on ascend910b hardware, alongside existing cannsim for ascend950
3. **Version management + A/B comparison**: Persist every experiment run with system version snapshots, enable cross-run comparison to measure system improvements
4. **Resumable execution**: Interrupt and resume experiments from the last checkpoint
5. **Sandbox isolation**: Git worktree-based clean-room environment for operator generation, preventing AI from referencing existing operator code
6. **Fixed benchmark sets**: Curated operator manifests per platform, populated after qualifier results

## Non-Goals

- HTML dashboard or web UI (Markdown + JSON is sufficient)
- CI/CD integration or scheduled triggers (manual + resume is the workflow)
- Container-level isolation (git worktree is sufficient)

## Architecture

### Module Layout

```
scripts/fusion_ops/experiment/
���── __main__.py              # CLI (extend: qualify, compare, history, resume, isolate)
├── manifest.py              # Experiment/OpEntry (extend: platform field)
├── manifest_builder.py      # [NEW] Auto-generate manifest from operator_catalog.json
├── qualifier.py             # [NEW] Baseline pre-scan → qualified_operators.json
├── generator.py             # AI code generation (unchanged)
├── evaluator.py             # Orchestration (refactor: delegate to backend)
├── backends/                # [NEW] Eval backend abstraction
│   ├── __init__.py
│   ├── base.py              # EvalBackend abstract base
│   ├── cannsim_backend.py   # ascend950 cannsim simulation
│   └── pytorch_backend.py   # ascend910b PyTorch real-device
├── scorer.py                # Scoring (unchanged)
├── precision.py             # Precision math (unchanged)
├── report.py                # Reports (extend: comparison view)
├── history.py               # [NEW] Experiment version storage + diff
├── resume.py                # [NEW] Checkpoint-based resume logic
├── sandbox.py               # [NEW] Git worktree sandbox isolation
├── analyzer.py              # Deep analysis (unchanged)
├── optimizer.py             # Optimization (unchanged)
├── cannsim.py               # Cannsim wrapper (becomes internal to cannsim_backend)
├── code_review.py           # Code review (unchanged)
├── opencode_runner.py       # CLI runner (unchanged)
└── benchmarks/              # [NEW] Curated benchmark manifests
    ├── ascend950_regbase.json
    ├── ascend950_dag.json
    ��── ascend910b_membase.json
    └── smoke_test.json
```

New modules: 7 (manifest_builder, qualifier, backends/*, history, resume, sandbox)
Modified modules: 3 (__main__, manifest, evaluator)
Unchanged modules: 8

### New CLI Commands

```bash
# Operator qualification
python -m scripts.experiment qualify \
    --platform ascend950 \
    --pattern elementwise,reduction \
    --complexity 0-2 \
    --repo ops-math,ops-nn \
    --out qualified.json

# Experiment version history
python -m scripts.experiment history [--experiment-id ID]

# Cross-run comparison
python -m scripts.experiment compare <run_id_1> <run_id_2>

# Resume interrupted experiment
python -m scripts.experiment resume <run_id> [--skip-failed]

# Sandbox management (standalone)
python -m scripts.experiment isolate create --repos ops-math,ops-nn --out /tmp/sandbox
python -m scripts.experiment isolate collect --sandbox /tmp/sandbox --op leaky_relu --target /workspace/ops-nn/activation/
python -m scripts.experiment isolate cleanup --sandbox /tmp/sandbox
```

Existing commands (`run`, `eval`, `report`, `status`, `analyze`, `optimize`, `auto`) remain unchanged.

---

## Module Designs

### 1. manifest_builder.py — Auto-generate Manifest from Catalog

**Input**: `operator_catalog.json` (694 operators) + filter criteria
**Output**: `experiment.json`

Filter dimensions:
- `--platform`: ascend950 / ascend910b
- `--pattern`: elementwise / reduction / normalization / advanced
- `--complexity`: range (e.g., 0-2)
- `--repo`: ops-math / ops-nn / ops-cv / ops-transformer

Auto-inferred fields:
- `kernel_mode`: ascend950 → `"regbase"` (default), ascend910b → `"membase"`
- `test_matrix`: per-pattern defaults (see table below)

**Default test_matrix by pattern**:

| Pattern | Shapes | Dtypes |
|---------|--------|--------|
| elementwise | `[1,256] [4,1024] [16,4096] [64,8192]` | `fp16, fp32` |
| reduction | `[4,1024] [16,4096] [1,8,256,256]` | `fp16, fp32` |
| normalization | `[4,1024] [16,4096] [2,16,1024]` | `fp16, fp32` |
| advanced | `[4,1024] [16,4096]` | `fp32` |

Users can override with `--shapes` and `--dtypes`.

### 2. qualifier.py — Baseline Pre-scan

**Input**: manifest (from manifest_builder or hand-written)
**Output**: `qualified_operators.json`

Per-operator checks:
1. **Code existence**: `{workspace_root}/{repo}/{category}/{op_name}/` has implementation files
2. **Compile check**: `bash build.sh --pkg --soc={soc} --ops={op_name}` succeeds
3. **Performance check**:
   - ascend950: cannsim produces cycle count on a baseline shape
   - ascend910b: PyTorch script produces timing on a baseline shape

Output format:
```json
{
  "qualified_at": "2026-04-09T...",
  "platform": "ascend950",
  "total_scanned": 120,
  "qualified": 85,
  "operators": {
    "leaky_relu": {
      "status": "qualified",
      "compile": true,
      "perf_baseline": {"cycles": 1234, "shape": [4, 1024], "dtype": "fp16"}
    },
    "cholesky": {
      "status": "disqualified",
      "compile": true,
      "perf_baseline": null,
      "reason": "cannsim timeout"
    }
  }
}
```

The `qualify` command supports two modes:
- **Filter mode** (with `--platform`, `--pattern`, etc.): auto-generates manifest from catalog, then scans
- **Manifest mode** (with positional manifest file): scans operators from an existing manifest

```bash
# Filter mode: generate manifest + scan in one step
python -m scripts.experiment qualify --platform ascend910b --pattern elementwise --out qualified.json

# Manifest mode: scan operators from existing manifest
python -m scripts.experiment qualify manifest.json --out qualified.json
```

The `run` command accepts an optional `--qualified qualified.json` flag to skip disqualified operators automatically.

### 3. backends/ — Eval Backend Abstraction

#### base.py

```python
from dataclasses import dataclass

@dataclass
class BuildResult:
    success: bool
    output: str

@dataclass
class PerfResult:
    status: str           # "OK" / "FAILED" / "TIMEOUT"
    elapsed_ms: float | None
    cycles: int | None    # cannsim only
    output_tensor: Any    # for precision comparison

@dataclass
class PrecisionResult:
    cos_sim: float | None
    max_abs_err: float | None
    rmse: float | None
    verdict: str          # "PASS" / "FAIL" / "MARGINAL"

class EvalBackend:
    def build(self, op, experiment) -> BuildResult:
        raise NotImplementedError

    def run_perf(self, op, experiment, shape, dtype, vendor) -> PerfResult:
        raise NotImplementedError

    def run_precision(self, op, experiment, shape, dtype, vendor) -> PrecisionResult:
        raise NotImplementedError

    @staticmethod
    def create(platform: str) -> "EvalBackend":
        if "950" in platform:
            from .cannsim_backend import CannsimBackend
            return CannsimBackend()
        else:
            from .pytorch_backend import PytorchBackend
            return PytorchBackend()
```

#### cannsim_backend.py

Extracts existing logic from `evaluator.py`:
- `build()`: calls `bash build.sh --pkg` + install + sync vendor files
- `run_perf()`: wraps `cannsim.run_cannsim()`, returns cycle count
- `run_precision()`: wraps `cannsim.run_cannsim()`, extracts output tensor, computes metrics via `precision.compare_three_way()`

#### pytorch_backend.py

- `build()`: same `bash build.sh --pkg` but with 910b SoC
- `run_perf()`: generates and executes PyTorch benchmark script:
  ```python
  import torch
  import torch_npu

  x = torch.randn(shape, dtype=dtype, device='npu')
  # warmup
  for _ in range(10):
      torch.ops.aclnn.{op_name}(x)
  torch.npu.synchronize()

  # benchmark
  start = torch.npu.Event(enable_timing=True)
  end = torch.npu.Event(enable_timing=True)
  start.record()
  for _ in range(100):
      torch.ops.aclnn.{op_name}(x)
  end.record()
  torch.npu.synchronize()
  elapsed_ms = start.elapsed_time(end) / 100
  ```
- `run_precision()`: single forward pass, compare output tensor with CPU golden reference

PyTorch script template stored in `references/templates/bench_template.py`, dynamically populated from `spec.json` input/output signature.

#### evaluator.py Refactor

Before (direct cannsim calls):
```python
orig = run_cannsim(op.op_name, op.repo, original_vendor, ...)
gen = run_cannsim(op.op_name, op.repo, ai_vendor, ...)
```

After (backend delegation):
```python
backend = EvalBackend.create(experiment.target_soc)
build_ok = backend.build(op, experiment)
orig_perf = backend.run_perf(op, experiment, shape, dtype, vendor="original")
gen_perf = backend.run_perf(op, experiment, shape, dtype, vendor="ai_generated")
```

Evaluator becomes a pure orchestration layer: gates -> build -> perf x test_matrix -> score.

### 4. history.py — Experiment Version Storage + Comparison

#### Storage Structure

```
output/experiments/
├── index.json                              # Global index of all runs
├── regbase9_v1_20260409_143022/            # {experiment_id}_{timestamp}
│   ��── manifest.json                       # Manifest snapshot used
│   ├── system_snapshot.json                # System version info
│   ├── gen_results.json                    # Generation results
│   ├── experiment_summary.json             # Score summary
│   ├── experiment_summary.md               # Markdown report
│   ├── analysis.json                       # Deep analysis
│   ├── progress.json                       # Resume checkpoint
│   └── operators/                          # Per-operator results
│       ├── leaky_relu.json
│       └── elu.json
└── regbase9_v2_20260410_091500/
    └── ...
```

#### system_snapshot.json

Captured automatically at experiment start:

```json
{
  "snapshot_at": "2026-04-09T14:30:22",
  "git_commit": "4b4f4ee",
  "git_branch": "master",
  "git_dirty": false,
  "cann_version": "8.1.0",
  "model": "claude-opus-4-6",
  "backend": "claude",
  "key_files_hash": {
    "CLAUDE.md": "a3f2...",
    "agents/ascendc-fusion-ops/ascendc-fusion-ops-implementer.md": "b7c1...",
    "docs/knowledge/compiled/pitfalls_950_regbase.md": "d4e9..."
  }
}
```

`key_files_hash` hashes agent prompts, knowledge files, and other key assets so that two runs can be quickly diffed to see what changed.

#### index.json

```json
{
  "runs": [
    {
      "run_id": "regbase9_v1_20260409_143022",
      "experiment_id": "regbase9",
      "timestamp": "2026-04-09T14:30:22",
      "platform": "ascend950",
      "operator_count": 9,
      "avg_score": 62.5,
      "git_commit": "4b4f4ee",
      "tags": ["baseline"]
    }
  ]
}
```

#### compare Command Output (Markdown)

```markdown
# Experiment Comparison: run_v1 vs run_v2

## Score Overview
| Metric | run_v1 (4b4f4ee) | run_v2 (a1b2c3d) | Delta |
|--------|-------------------|-------------------|-------|
| Avg Score | 62.5 | 71.2 | +8.7 |
| M3_compile | 7/9 | 8/9 | +1 |
| M4_precision | 5/9 | 6/9 | +1 |

## Changed System Files
- CLAUDE.md: changed
- pitfalls_950_regbase.md: changed

## Per-Operator Delta
| Operator | v1 | v2 | Delta | Regression? |
|----------|----|----|-------|-------------|
| leaky_relu | 75 | 85 | +10 | |
| cholesky | 40 | 35 | -5 | YES |
```

Regression items (score decreased) are highlighted automatically.

### 5. resume.py — Checkpoint-based Resume

#### progress.json

Maintained in each run directory, updated in real-time:

```json
{
  "run_id": "regbase9_v1_20260409_143022",
  "status": "running",
  "started_at": "2026-04-09T14:30:22",
  "phase": "evaluate",
  "completed_ops": ["leaky_relu", "elu", "celu_v2"],
  "failed_ops": {"segsum": "build_failed"},
  "pending_ops": ["add_n", "cholesky", "rms_norm", "add_rms_norm_cast", "softmax_v2"],
  "current_op": "add_n",
  "generation_done": true
}
```

#### Resume Logic

```bash
python -m scripts.experiment resume <run_id> [--skip-failed]
```

1. Read `progress.json`, check `status == "running"` or `"interrupted"`
2. If `phase == "generate"`: resume generation from `pending_ops`
3. If `phase == "evaluate"`: resume evaluation from `current_op`, skip completed
4. After generation/evaluation completes, proceed to report phase normally

#### Evaluator Integration

Wrap `evaluate_operator()` with progress updates:

```python
progress.update(current_op=op.op_name)
progress.save()
try:
    result = evaluate_operator(op, experiment)
    progress.mark_completed(op.op_name)
except Exception as e:
    progress.mark_failed(op.op_name, str(e))
finally:
    progress.save()
```

#### Interruption Handling

- **Process killed**: `current_op` remains in progress.json; resume re-runs it
- **Single operator timeout**: marked as failed, continues to next operator
- **All completed**: `status` set to `"completed"`, resume reports nothing to do

### 6. sandbox.py — Git Worktree Sandbox Isolation

#### Interfaces

```python
class Sandbox:
    def __init__(self, run_id: str, repos: list[str]):
        self.sandbox_root = Path(f"/tmp/experiment_{run_id}")
        self.repos = repos

    def create(self) -> Path:
        """Create isolated worktree for each repo, strip operator code."""

    def collect(self, op_name: str, repo: str, category: str) -> Path:
        """Copy generated operator from sandbox back to main repo."""

    def cleanup(self):
        """Remove all worktrees and temp directory."""
```

#### create() Flow

For each repo in `self.repos`:
1. `git -C {workspace}/{repo} worktree add {sandbox_root}/{repo} HEAD --detach`
2. Strip all operator implementation code:
   ```python
   for category_dir in sandbox_repo.iterdir():
       if not category_dir.is_dir():
           continue
       for op_dir in category_dir.iterdir():
           if not op_dir.is_dir():
               continue
           # Remove implementation files, keep directory structure
           for f in op_dir.rglob("*.cpp"):
               f.unlink()
           for f in op_dir.rglob("*.h"):
               f.unlink()
           for f in op_dir.rglob("*.py"):
               f.unlink()
   ```
3. Clean `output/` directory in sandbox

Build infrastructure (build.sh, CMakeLists.txt, cmake/) remains intact.

#### collect() Flow

1. Locate generated operator files in `{sandbox_root}/{repo}/{category}/{op_name}/`
2. Copy to main repo `{workspace}/{repo}/{category}/{op_name}/`
3. Also copy output artifacts from `{sandbox_root}/output/{op_name}/` to main `output/{op_name}/`

#### cleanup() Flow

1. For each repo: `git -C {workspace}/{repo} worktree remove {sandbox_root}/{repo} --force`
2. `shutil.rmtree(sandbox_root)` as fallback

#### Standalone CLI Usage

```bash
# Create sandbox
python -m scripts.experiment isolate create --repos ops-math,ops-nn --out /tmp/my_sandbox

# Collect results
python -m scripts.experiment isolate collect --sandbox /tmp/my_sandbox --op leaky_relu --target /workspace/ops-nn/activation/

# Cleanup
python -m scripts.experiment isolate cleanup --sandbox /tmp/my_sandbox
```

#### Integration with Experiment Framework

**Sequential generation** (default): one sandbox per run, reused across operators. Between operators, only clean `output/{op_name}/` — no need to recreate the worktree since stripped code stays stripped.

```python
sandbox = Sandbox(run_id=experiment.experiment_id, repos=unique_repos)
sandbox.create()
try:
    for op in ops:
        sandbox.clean_output(op.op_name)
        result = run_opencode_session(op_name, config, repo, category, cwd=sandbox.repo_path(op.repo))
        sandbox.collect(op_name, op.repo, op.category)
finally:
    sandbox.cleanup()
```

**Parallel generation**: each worker gets its own sandbox (suffix with worker index). Creating N worktrees has overhead (~seconds each), but is acceptable for experiment runs measured in minutes per operator.

```python
def _generate_one_isolated(op, exp, worker_id):
    sandbox = Sandbox(run_id=f"{exp.experiment_id}_w{worker_id}", repos=[op.repo])
    sandbox.create()
    try:
        result = run_opencode_session(...)
        sandbox.collect(op.op_name, op.repo, op.category)
    finally:
        sandbox.cleanup()
    return result
```

### 7. Fixed Benchmark Sets (benchmarks/)

```
scripts/fusion_ops/experiment/benchmarks/
├── ascend950_regbase.json       # 950 regbase (existing 9 operators)
├── ascend950_dag.json           # 950 DAG (to be populated)
├── ascend910b_membase.json      # 910b membase (to be populated after qualifier)
└── smoke_test.json              # Quick smoke: 1 operator per platform
```

**ascend950_regbase.json**: retains current 9 operators (leaky_relu, elu, celu_v2, segsum, add_n, cholesky, rms_norm, add_rms_norm_cast, softmax_v2).

**ascend910b_membase.json**: target 10-15 operators, selected after running qualifier on 910b. Should cover elementwise, reduction, normalization, and advanced patterns with complexity 0-3.

**smoke_test.json**: 1 simple elementwise per platform for quick validation.

910b operator list will be finalized after qualifier is implemented and run.

---

## Implementation Priority

1. **Phase 1**: manifest_builder + qualifier + backends abstraction
2. **Phase 2**: history + compare + resume
3. **Phase 3**: sandbox isolation
4. **Phase 4**: benchmark set curation (after qualifier run on 910b)

Each phase is independently useful and shippable.
