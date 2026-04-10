# Agent-assisted operator generation workflow

[中文版 / Chinese version](../doc_cn/agent_operator_generation_workflow.md)

This document describes an end-to-end workflow for using an AI coding agent to turn a numerical intent (for example a PyTorch reference script) into an `easyasc` kernel, validate it, and run it through `OpExec` in non-simulator mode when CANN is available.

The running example is **fused float matmul + bias** on A5: `z = x @ y.t() + b`, implemented as `kernels/a5/matmul_float_mmad_add_bias.py`.

---

## 1. Environment variables the user should provide

Set these **before** starting Python when you plan to use `OpExec(..., simulator=False)` (codegen + `b.sh` / `r.sh`).

| Variable | Purpose |
|----------|---------|
| `ASCEND_HOME_PATH` | Root of the installed CANN toolkit (must contain `bin/setenv.bash` or the symlinked `set_env.sh`). Example: `/home/ubuntu/Ascend/cann-9.0.0`. If unset, `OpExec` may raise `cann_path is None and ASCEND_HOME_PATH is not set`. You can alternatively pass `cann_path=...` into `OpExec(...)`. |
| `PYTHONPATH` | Must include the **repository root** so `import easyasc.a5` (or `easyasc.a2`) resolves. Example: `export PYTHONPATH=/path/to/easyasc`. |
| `EASYASC_PYTHON_BIN` | Optional but important when `opbuild` invokes `python3` and that interpreter lacks NumPy: set to the **bin directory** of a conda env that has NumPy (see top-level `README.md`). |

Operational notes:

- Prefer **`conda activate torch210npu`** when that environment exists (repository convention).
- Run codegen from the **repository root** when possible so generated `b.sh` / `r.sh` and path assumptions stay consistent with `EASYASC_ROOT` behavior described in `README.md`.
- Working directory matters: non-simulator mode writes and runs `b.sh` / `r.sh` relative to the current working directory.

---

## 2. Operator information the user should provide

Give the agent enough detail to fix the **contract** before implementation. Minimum set:

| Item | What to specify |
|------|------------------|
| **Target device** | A5 (`easyasc.a5`, typical SoC `950`) vs A2 (`easyasc.a2`, `b3`). Buffer limits and cube/vec bridging rules differ. |
| **Golden formula** | Exact math in PyTorch (or NumPy), including cast order if relevant. Example: `z_ref = x @ y.t() + b`. |
| **Tensor roles and shapes** | Logical layout per argument, e.g. `x:[M,K]`, `y:[N,K]`, `b:[M,N]`, `z:[M,N]`. State clearly whether the matmul is `x @ y.t()` or a transposed variant. |
| **Dtypes** | Per-input and output dtypes (e.g. float32 matmul accumulation, half output, etc.). |
| **Pipeline topology** | e.g. cube-only, cube → vec, vec → cube. Fusion decisions drive `CvMutex` / `VcMutex`, UB staging, and sync. |
| **Tiling / size constraints** | Any alignment rules your kernel assumes (e.g. this sample’s vec micro uses `M * N // 64` loop count, so **`M * N` must be divisible by 64** unless the kernel is extended for tails). |
| **Validation mode** | Simulator (`simulator=True`) vs artifact build/run (`simulator=False`). If you require non-sim only, state CANN path and that logs should be inspected on failure. |

If several scalar parameters **repeat** the same integer at runtime (e.g. `M` and `K` both 32), the agent must add explicit **`shape_bindings`** at `OpExec` call time; see `doc/api/op_exec.md` and `doc/10_troubleshooting.md`.

---

## 3. How to write a prompt the agent can follow

Structure the prompt so it maps directly to repository rules in `AGENTS.md` and `agent/ROUTER.md`.

**Recommended sections in the user message:**

1. **Goal** — One sentence: what operator and fusion (e.g. “A5 cube matmul + vec bias add, same formula as my reference script”).
2. **Reference** — Paste or point to a small script (e.g. `test_mmad_add.py`) with tensor shapes, dtypes, and `z_ref = ...`.
3. **Hard requirements** — e.g. “New kernel in a **new file** under `kernels/a5/`”, “validate with **`simulator=False`**”, “CANN at `/home/ubuntu/Ascend/cann-9.0.0`”.
4. **Non-goals** — e.g. “Do not use simulation for final validation” vs “Simulator OK for debugging only” (avoid contradictions with CI or local policy).
5. **Stop condition** — e.g. “If CANN or NPU is missing, stop and tell me what to set” or “If build fails, stop after collecting `b.sh.log`”.

**Phrasing that helps:**

- Cite the **exact** PyTorch expression and layouts (`[M,K]`, `[N,K]`, …).
- Say **which API surface** to use: `from easyasc.a5 import *` vs `easyasc.a2`.
- Ask the agent to follow **router-first reading**: `agent/ROUTER.md` → `agent/playbooks/kernel-authoring.md` → focused constraints → `agent/references/examples/kernel-catalog.md` → then source.

---

## 4. What the agent should do (artifacts and paths)

### 4.1 Planning and reading order

1. Read `agent/ROUTER.md`, then `agent/playbooks/kernel-authoring.md`.
2. Pick examples from `agent/references/examples/kernel-catalog.md` (for this case: `kernels/a5/matmul_float_mmad.py` for cube baseline, `kernels/a5/basic_cube_vec_mix.py` or `kernels/a5/matmul_half_splitn_bias10p2_vf.py` for cube → vec patterns).
3. Implement a **new kernel file** rather than pasting unrelated bodies; justify sync, buffers, and datamove from the formula.

### 4.2 Source layout (authored by the agent)

Example from the matmul + bias fusion:

| Path | Role |
|------|------|
| `kernels/a5/matmul_float_mmad_add_bias.py` | Kernel definition: `@kernel` body, optional `@vf` micro, `SHAPE_BINDINGS`, `__main__` with PyTorch reference + `OpExec(...)`. |

Key implementation points in that file (for learning, not copy-paste blindly):

- **Cube**: `matmul(l0c, l1x, l1y, m=M, n=N, k=K, is_init=True)` with float `L1`/`L0C` tensors.
- **Handoff**: `CvMutex` with `src_end_pipe=Pipe.FIX`, `dst_end_pipe=Pipe.V`.
- **L0C → UB**: `l0c_to_ub(mat_ub, l0c, dual_mode=DualMode.SINGLE)` — required here because the default `UB <<= L0C` path can use **`DualMode.SPLITM`**, which scales logical `M` in a way that **does not match** a full `[M,N]` `L0C` tile (simulator error pattern: `l0c_to_ub M=... cannot exceed M_src=...`).
- **Vec**: load bias to `UB`, then `@vf` elementwise add in 64-wide steps; store to `z`.

### 4.3 Generated layout (`OpExec(..., simulator=False)`)

After a successful `generate` step, typical outputs include (exact names follow the kernel name):

| Location | Content |
|----------|---------|
| `{out_dir}/` or `{out_dir}_aclnn_test/` | Custom-op style tree: `op_host/`, generated test harness inputs/outputs under `*_aclnn_test/`. |
| `{out_dir}/op_kernel/` | Lowered C++ sources, e.g. `matmul_float_mmad_add_bias_kernel.cpp`, `matmul_float_mmad_add_bias_kernel_cube.h`, `matmul_float_mmad_add_bias_kernel_vec.h`. |
| Repository **current working directory** | `b.sh`, `r.sh` (build and run), often with `b.sh.log` / `r.sh.log` when the framework logs them. |

The `out_dir` is whatever you pass to `OpExec`, e.g. `kernels/a5/tmp_matmul_mmad_add_bias` in the sample `__main__`.

### 4.4 Catalog maintenance (when the change is stable)

If the new kernel is a durable example, update `agent/references/examples/kernel-catalog.md` so future agents can route to it (repository policy in `AGENTS.md`).

---

## 5. Expected outcomes

### 5.1 Simulator path (`simulator=True`)

- Console shows cube/vec cache summaries and “Starting simulation run”.
- Python reaches `torch.testing.assert_close(z_kernel, z_ref, ...)` with chosen tolerances.
- Optional: print `max_abs_diff=...`.

### 5.2 Non-simulator path (`simulator=False`)

- Code generation completes without raising from `KernelBase.generate`.
- `b.sh` completes: custom op / host code compiles and packages.
- `r.sh` completes: aclnn smoke binary runs, output tensors read back into PyTorch.
- Final assertion: `assert_close` between device-loaded `z_kernel` and `z_ref` (same idea as simulator mode).

If the machine has **no NPU** or **incomplete CANN**, build or run may fail even when the DSL is correct; treat that as an environment issue first.

---

## 6. Debugging when something fails

### 6.1 Python-side errors before build

| Symptom | Where to look |
|---------|----------------|
| `shape_bindings[...] out of range` | Scalar count is `(M, N, K)` → indices `0,1,2` only. Fix binding indices; see `doc/api/op_exec.md`. |
| `Ambiguous scalar match for tensor #...` | Add `shape_bindings` mapping tensor index → list of scalar indices per dimension. |
| `cann_path is None and ASCEND_HOME_PATH is not set` | Export `ASCEND_HOME_PATH` or pass `cann_path=` to `OpExec`. |

### 6.2 Build / run script failures

1. Open **`b.sh.log`** and **`r.sh.log`** in the cwd (or paths printed by the tool).
2. Confirm **`ASCEND_HOME_PATH`** points at a tree that actually contains `bin/setenv.bash`.
3. Confirm **`PYTHONPATH`** includes the repo root.
4. If `opbuild` fails on **NumPy** for `python3`, set **`EASYASC_PYTHON_BIN`** to a conda `bin` that has NumPy.

Useful partial modes (see `doc/api/op_exec.md`):

- `gen_only=True` — emit artifacts without running the full run script.
- `skip_compile=True` — skip `b.sh` when iterating on non-build aspects (use carefully).

### 6.3 Correctness / simulator errors (DSL and lowering)

| Symptom | Typical cause |
|---------|----------------|
| `l0c_to_ub M=... cannot exceed M_src=...` | `L0C → UB` logical `M` larger than `L0C` rows — often **default `SPLITM`** vs full-tile intent. Prefer explicit **`l0c_to_ub(..., dual_mode=DualMode.SINGLE)`** when staging a full `[M,N]` result from `L0C` to one `UB` tensor (as in the sample kernel). |
| `auto_sync` / cross-pipe warnings | Re-read `agent/references/constraints/autosync.md` and mutex pairing (`CvMutex` / `VcMutex`). |
| Wrong numerical results | Check matmul layout (`x @ y.t()` vs transpose-at-call-site), accumulation dtype, and vec stage loop count vs tensor size (e.g. **64-wide micro loops**). |

### 6.4 When to stop and ask a human

Per `agent/playbooks/kernel-authoring.md`: stop when the formula, layout, or hardware justification is ambiguous, or when warnings persist after reading the real lowering/simulator path — rather than guessing.

---

## Quick reference command (non-simulator)

```bash
conda activate torch210npu   # if available
export ASCEND_HOME_PATH=/home/ubuntu/Ascend/cann-9.0.0
export PYTHONPATH=/path/to/easyasc
cd /path/to/easyasc
python kernels/a5/matmul_float_mmad_add_bias.py
```

Adjust `ASCEND_HOME_PATH` and paths to match your machine.
