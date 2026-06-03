---
name: ops-direct-invoke-flash
description: Use when building a new Ascend C or Ascend950 Reg API kernel from a TBE operator, CPU function, math formula, code snippet, or text description. Covers the full path from specification to validated NPU kernel.
argument-hint: <source-file-or-description>
disable-model-invocation: true
effort: high
allowed-tools: Read, Edit, Write, Bash, Glob, Grep, Agent, TaskCreate, TaskUpdate, TaskList, TaskGet, SendMessage
hooks:
  PreToolUse:
    - matcher: "Bash"
      hooks:
        - type: command
          command: "${CLAUDE_SKILL_DIR}/hooks/pre-build-check.sh"
          if: "Bash(*build*)"
          timeout: 10
          statusMessage: "Checking for host-only helpers in kernel code..."
  PostToolUse:
    - matcher: "Write|Edit"
      hooks:
        - type: command
          command: "${CLAUDE_SKILL_DIR}/hooks/post-edit-reminder.sh"
          if: "Edit(*/src/*.cpp)|Write(*/src/*.cpp)|Edit(*.asc)|Write(*.asc)"
          timeout: 5
          statusMessage: "Verifying kernel code conventions..."
---

# Ascend C Kernel From-Scratch Workflow

You are building a high-performance Ascend C kernel for Huawei NPU from a provided operator description. For Ascend950 / `dav-3510`, generate native `AscendC::Reg` compute code by default.

**Operator source:** `$ARGUMENTS`

If `$ARGUMENTS` is empty, stop and ask the user to provide an operator source — this can be a file path (TBE Python, C++, PyTorch, Numpy), a mathematical formula, a specification document, or a text description.

### Glossary

- **TBE** — Tensor Boost Engine, Huawei's Python-based operator development framework
- **UB** — Unified Buffer, the on-chip SRAM in Ascend NPUs (not "undefined behavior")

## When To Use This Skill

Use this skill when:

- You have a TBE Python operator, CPU function, math formula, code snippet, or text description and need a production Ascend C kernel
- You need an Ascend950 / `dav-3510` operator written with `AscendC::Reg`
- You are adding a new operator to `asc-kernel/` from scratch
- You need end-to-end operator work: specification, implementation, and NPU validation

Do not use for:
- Quick fixes to existing kernel code
- Isolated test edits or pure code explanation
- Modifying an already-implemented operator

## Workflow Summary

1. Analyze the operator source, extract semantics, and choose one completed operator in `asc-kernel/` as a structural reference.
2. Create `asc-kernel/docs/{OP}/STATE.md`, then finish the definition and design docs before writing kernel code.
3. Review docs with subagents, polish them, then implement in small increments.
4. Run local build/tests, then remote validation on real NPU hardware.
5. Record non-trivial issues in `asc-kernel/docs/{OP}/plans/troubleshooting.md` and feed prevention back into the workflow.

## Main Path

### Phase 0: Setup

1. Classify the input and read/parse `$ARGUMENTS` accordingly:
   - **File path** (exists on disk): Read the file. Classify as TBE Python (contains `register_op_compute` / `te.lang`), PyTorch/Numpy snippet (`torch.*` / `numpy.*`), CPU reference (other `.py`/`.cpp`/`.c`/`.cu`), or specification document (`.md`/`.txt`/`.rst`).
   - **Inline text** (not a file path): Treat as a math formula (contains LaTeX or math notation) or a text description.
2. Extract or derive the operator name `{OP}`:
   - If `$ARGUMENTS` is a file, derive from the filename.
   - If `$ARGUMENTS` is a formula or description, ask the user for a short operator name or derive one from the semantics.
3. Verify that `asc-kernel/src/{OP}.cpp` does not already exist.
4. Create `asc-kernel/docs/{OP}/plans/`.
5. Read one completed operator in `asc-kernel/` for structure, plus `asc-kernel/docs/development_guide.md`. If no completed operator exists, rely on [references/implementation-patterns.md](references/implementation-patterns.md) alone.
6. If the target is Ascend950 / `dav-3510`, read [references/reg-api-guide.md](references/reg-api-guide.md) and [references/reg-api-patterns.yaml](references/reg-api-patterns.yaml). Launch a read-only API lookup subagent to inspect local exemplars and confirm the allowed/forbidden Reg API list before design.

**Exit gate:** `{OP}` name determined, `asc-kernel/docs/{OP}/plans/` exists, reference operator identified.

### Phase 1: State Tracking

Create `asc-kernel/docs/{OP}/STATE.md` from [state-template.md](state-template.md). This is the persistent git-tracked progress record. STATE.md is the source of truth for persistent progress.

Create in-session tasks using `TaskCreate` for each phase (Phase 2 through Phase 8). Use `TaskUpdate(status="in_progress")` when starting each phase and `TaskUpdate(status="completed")` when done. Update STATE.md checkboxes at commit points.

**Resuming a previous session:** If `asc-kernel/docs/{OP}/STATE.md` already exists, read it to determine which phases are complete. Re-create `TaskCreate` entries only for incomplete phases.

Commit rule:
- Commit once per phase at the explicit `Commit` checkpoint.
- Exception: commit the initial `STATE.md` bootstrap immediately.

**Exit gate:** STATE.md exists and is committed, in-session tasks created.

### Phase 2: Stub Build

Goal: get a compiling stub so TDD can begin.

1. Create `include/{OP}.h`.
2. Create `src/{OP}.cpp` with stub `Run<T>()`.
3. Update `CMakeLists.txt`.
4. Create `tests/{OP}_test.cpp` with a placeholder test.
5. Run `cd asc-kernel && bash build.sh && bash run.sh`.
6. Commit.

Implementation details and code patterns: see [references/implementation-patterns.md](references/implementation-patterns.md).

**Exit gate:** `build.sh && run.sh` exits 0, placeholder test listed in output, committed.

### Phase 3: Definition Doc

Write `asc-kernel/docs/{OP}/{OP}_definition.md`:

- mathematical formula
- input/output semantics
- data type strategy
- edge cases
- CPU reference pseudocode

Before writing the CPU reference pseudocode, check the source (if code was provided) for iterative accumulation patterns — see [references/common-failure-modes.md](references/common-failure-modes.md) § Iterative Accumulation. If the input was a formula or description, verify the derivation is sound and fill in any missing I/O details with the user.

Launch `math-review` and `semantics-review` agents in parallel using `run_in_background=true`. Both read the definition doc and operator source (if a source file exists). See [references/review-prompts.md](references/review-prompts.md) for exact prompts, verification checklists, and structured verdict format.

Wait for both agents to complete, then incorporate findings before committing. If any check is FAIL, address the issue and re-run the relevant review. If reviews contradict each other, read both findings and the source, make a judgment call, and document the resolution.

Commit.

**Exit gate:** Definition doc exists, both review findings incorporated (no unresolved FAILs), committed.

### Phase 4: Design Doc

Write `asc-kernel/docs/{OP}/{OP}_design.md`:

- computation strategy
- UB buffer inventory with `liveBytesPerElem`
- tiling parameters
- vector instruction sequence
- Cast chain (if output dtype differs from compute dtype)
- For Ascend950 / `dav-3510`: Reg wrapper inventory, mask/tail strategy, `CastTrait` details, reduction scalar slot layout, and forbidden API avoidance

Launch `ub-review` and `instr-review` agents in parallel using `run_in_background=true`. See [references/review-prompts.md](references/review-prompts.md) for exact prompts and verification checklists.

Wait for both agents to complete, then incorporate findings.

For Ascend950 / `dav-3510`, also launch `reg-api-review` from [references/review-prompts.md](references/review-prompts.md). Do not commit the design while it has unresolved Reg API FAIL findings.

Before finalizing the design doc, verify against the pitfalls in [references/common-failure-modes.md](references/common-failure-modes.md) — especially UB copy paths, 32B DMA minimums, and Cast support matrix.

For Ascend950 / `dav-3510`, also verify against [references/reg-api-guide.md](references/reg-api-guide.md): no `AscendC::MicroAPI`, no Membase, no raw `asc_*` APIs except `asc_vf_call`, and no classic AscendC compute/cast/reduce in the planned vector path.

Commit.

**Exit gate:** Design doc exists, both review findings incorporated, committed.

### Phase 5: CPU Reference And Test Suite

Build the CPU reference and the full NPU test suite:

- CPU reference in `tests/{OP}_test.cpp`
- `tests/{OP}_cases.h` case matrix (minimum: one case per supported dtype, one small shape, one non-tile-aligned shape, one large shape, one edge-case value per definition doc edge case)
- host helper tests
- parameterized NPU tests

Check test naming: if `{OP}` collides with standard library math symbols (e.g., `erf`, `sinh`, `exp`), avoid top-level `namespace {OP}` — see [references/common-failure-modes.md](references/common-failure-modes.md) § Test Naming Collisions.

Build and run:
- host helper tests should pass
- stubbed NPU tests should fail

Commit.

**Exit gate:** Tests compile, host tests pass, NPU tests fail against stub, committed.

### Phase 6: Kernel Implementation

Implement incrementally in `src/{OP}.cpp`:

1. `CalcTiling<T>()`
2. `{OP}_process_tile<T>()`
3. `{OP}_kernel<T>()`
4. `RunOnDevice<T>()`
5. public `Run<T>()`

For Ascend950 / `dav-3510`, implement vector compute, cast, and reductions with the Reg shape from [references/reg-api-guide.md](references/reg-api-guide.md):

- `__simd_vf__` functions operate on `__ubuf__` pointers and `AscendC::Reg::RegTensor` values.
- `__aicore__` wrappers convert `LocalTensor.GetPhyAddr()` to `__ubuf__` pointers and call `asc_vf_call`.
- Use `AscendC::Reg::UpdateMask` or `CreateMask` for full/tail masks.
- Keep DMA, queueing, UB allocation, and synchronization in normal AscendC integration code.
- Do not use `AscendC::MicroAPI`, Membase, raw `asc_*` APIs other than `asc_vf_call`, or classic `AscendC::Mul/Cast/ReduceSum/Sigmoid/Sqrt/Duplicate/Adds/Muls` style compute calls in the Reg path.

After each meaningful step: build, run tests, compare against the definition and design docs. If tests fail, fix before continuing.

Before finalizing, verify against [references/common-failure-modes.md](references/common-failure-modes.md) — especially Device Helper Calls, TBuf Lifecycle, and Cast Support Matrix. See [references/implementation-patterns.md](references/implementation-patterns.md) for code patterns.

For Ascend950 / `dav-3510`, re-run the read-only API lookup subagent or review prompt after implementation to scan the actual kernel source against [references/reg-api-patterns.yaml](references/reg-api-patterns.yaml). Resolve every forbidden API finding before build.

When using multiple agents in Phase 6, always use `isolation="worktree"`.

Commit.

**Exit gate:** All local tests pass, committed.

### Phase 7: Remote Validation

Use the repo's remote validation flow triggered by commit:

1. commit locally
2. inspect remote build/test logs
3. iterate until remote validation passes

When adding `{OP}` to `run.sh`, place its test binary early — before operators with known intermittent failures.

Before committing, verify the kernel source contains the full implementation (not the Phase 2 stub). For stale-output troubleshooting, see [references/common-failure-modes.md](references/common-failure-modes.md) § Remote Build Freshness.

**Exit gate:** Remote build passes, remote tests pass.

### Phase 8: Final Docs

1. Update `docs/index.md` with the new operator.
2. Update `CLAUDE.md`.
3. Verify all STATE.md checkboxes are checked.
4. Mark all remaining tasks as completed.
5. Make the final docs commit.
6. Report to user: `{OP}` Ascend C implementation complete.

**Exit gate:** All docs updated, STATE.md fully checked, committed.

## Phase Regression

If implementing Phase N reveals a flaw in a Phase M artifact (M < N), update the Phase M artifact, re-run its review if the change is substantive, and commit the fix separately before continuing Phase N.

## Agent Usage

Use the `Agent` tool for review and parallelizable analysis. Patterns:

**Parallel review agents** — launch in a single message with `run_in_background=true`:
- Name each agent descriptively (e.g., `math-review`, `ub-review`)
- Keep prompts concrete: `Read X and Y, verify A/B/C, write findings to Z.`
- Require structured verdicts (PASS/FAIL/CONCERN) — see [references/review-prompts.md](references/review-prompts.md)
- Wait for completion notifications; verify findings files exist and contain verdicts before proceeding

**Isolated exploration** — use `subagent_type="Explore"` for read-only research:
- Finding reference operator patterns across `asc-kernel/src/`
- Searching AscendC documentation for API details

**Worktree isolation** — use `isolation="worktree"` when agents edit shared files:
- Prevents parallel agents from overwriting each other's kernel code
- Essential when multiple operators are being ported simultaneously
- Review agents writing to distinct files do NOT need worktree isolation

**Multi-operator batch porting** — spawn worktree-isolated agents per operator:
- See [references/agent-team-patterns.md](references/agent-team-patterns.md)

Reusable prompt templates: [references/review-prompts.md](references/review-prompts.md)

## Troubleshooting Log

When you hit a non-trivial issue, append an entry to:

`asc-kernel/docs/{OP}/plans/troubleshooting.md`

Template and recurring failure modes:
- [references/common-failure-modes.md](references/common-failure-modes.md)

If a `Prevention` item suggests a better workflow rule, update this skill or its supporting files as part of the docs change when practical.

## Supporting Files

- [state-template.md](state-template.md): full `STATE.md` template
- [references/implementation-patterns.md](references/implementation-patterns.md): code structure, build, tiling, kernel, and API patterns
- [references/reg-api-guide.md](references/reg-api-guide.md): Ascend950 `AscendC::Reg` policy, code shape, templates, and review checklist
- [references/reg-api-patterns.yaml](references/reg-api-patterns.yaml): allowed and forbidden Reg API scan patterns
- [references/review-prompts.md](references/review-prompts.md): subagent review prompt templates
- [references/common-failure-modes.md](references/common-failure-modes.md): troubleshooting template and recurring pitfalls
- [references/agent-team-patterns.md](references/agent-team-patterns.md): Agent Team coordination for multi-operator porting
- [hooks/pre-build-check.sh](hooks/pre-build-check.sh): automated pre-build validation (host-only helper detection)
- [hooks/post-edit-reminder.sh](hooks/post-edit-reminder.sh): post-edit kernel convention checks
