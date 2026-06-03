# Review Prompt Templates

Use the `Agent` tool for all reviews. Launch review pairs in a single message with `run_in_background=true` for parallel execution.

**Important:** Replace `{OP}` with the operator name and `{SOURCE_PATH}` with the path to the operator source file before passing these prompts to the Agent tool. Agents have no access to the parent session's variables. If no source file exists (formula or text input), omit the source file reference from the prompt.

Prompt shape: `Read X and Y, verify A/B/C, write findings to Z.`

## Structured Verdict Format

All review agents must use this format for each check:

```
### Check N: [title]
**Verdict:** PASS | FAIL | CONCERN
**Rationale:** one-line explanation

[details if FAIL or CONCERN]
```

At the top of the findings file, write: `**Overall: PASS** | **Overall: NEEDS_REVISION**` (NEEDS_REVISION if any check is FAIL).

## Phase 3: Definition Doc

Launch both agents in one message:

### Agent A: Math Review

```
Agent(
  subagent_type="general-purpose",
  run_in_background=true,
  name="math-review",
  description="Review math correctness",
  prompt="""
    You are in the `asc-kernel/` project. The operator being built is `{OP}`.
    Read `asc-kernel/docs/{OP}/{OP}_definition.md` and the operator source at `{SOURCE_PATH}` (if it exists).
    Verify:
    1. The mathematical formula correctly represents the intended computation (cross-check against source if available).
    2. The formula derivation is mathematically sound.
    3. The CPU reference pseudocode computes the same result as the formula.
    4. Any iterative accumulation pattern is flagged with precision analysis.
    For each check, state PASS, FAIL, or CONCERN with rationale.
    Write findings to `asc-kernel/docs/{OP}/plans/review_math.md`.
  """
)
```

### Agent B: Semantics Review

```
Agent(
  subagent_type="general-purpose",
  run_in_background=true,
  name="semantics-review",
  description="Review semantics and edge cases",
  prompt="""
    You are in the `asc-kernel/` project. The operator being built is `{OP}`.
    Read `asc-kernel/docs/{OP}/{OP}_definition.md` and the operator source at `{SOURCE_PATH}` (if it exists).
    Verify:
    1. Input/output semantics are clearly specified and match the source (if source code was provided).
    2. Edge cases are identified (NaN, Inf, zero, negative, boundary values).
    3. Data type strategy is well-justified (if source code exists, check for consistency with its type handling).
    For each check, state PASS, FAIL, or CONCERN with rationale.
    Write findings to `asc-kernel/docs/{OP}/plans/review_semantics.md`.
  """
)
```

## Phase 4: Design Doc

Launch both agents in one message:

### Agent A: UB Budget Review

```
Agent(
  subagent_type="general-purpose",
  run_in_background=true,
  name="ub-review",
  description="Review UB budget and tiling",
  prompt="""
    You are in the `asc-kernel/` project. The operator being built is `{OP}`.
    Read `asc-kernel/docs/{OP}/{OP}_design.md`.
    The AscendC Cast support matrix: float->int8 is NOT supported; use float->half (CAST_NONE) then half->int8 (CAST_ROUND).
    Verify:
    1. All live buffers are counted in `liveBytesPerElem`.
    2. The tiling formula is correct and accounts for all buffers.
    3. The fp16 path accounts for cast work buffers.
    4. Any UB-to-UB copy path documents byte count, `32B` alignment, tail strategy, and bitwise-copy requirements.
    5. For every block-size constant, verify `count * sizeof(T) >= 32` for both fp16 and fp32.
    For each check, state PASS, FAIL, or CONCERN with rationale.
    Write findings to `asc-kernel/docs/{OP}/plans/review_ub.md`.
  """
)
```

### Agent B: Instruction Sequence Review

```
Agent(
  subagent_type="general-purpose",
  run_in_background=true,
  name="instr-review",
  description="Review instruction sequence",
  prompt="""
    You are in the `asc-kernel/` project. The operator being built is `{OP}`.
    Read `asc-kernel/docs/{OP}/{OP}_design.md` and `asc-kernel/docs/{OP}/{OP}_definition.md`.
    The AscendC Cast support matrix: float->int8 is NOT supported; use float->half (CAST_NONE) then half->int8 (CAST_ROUND).
    Verify:
    1. The instruction sequence computes the correct formula from the definition doc.
    2. `PipeBarrier<PIPE_V>()` is present wherever dependency ordering requires it.
    3. No buffer is read before it is written.
    4. Buffer reuse does not create RAW/WAR/WAW hazards.
    5. Cast chain is valid per AscendC Cast support matrix.
    6. All edge cases from the definition doc are handled or explicitly deferred with rationale.
    For each check, state PASS, FAIL, or CONCERN with rationale.
    Write findings to `asc-kernel/docs/{OP}/plans/review_instructions.md`.
  """
)
```

### Agent C: Reg API Review

Use this additional review for Ascend950 / `dav-3510` designs and implementations.

```
Agent(
  subagent_type="general-purpose",
  run_in_background=true,
  name="reg-api-review",
  description="Review Ascend950 Reg API compliance",
  prompt="""
    You are in the `asc-kernel/` project. The operator being built is `{OP}`.
    Read `asc-kernel/docs/{OP}/{OP}_design.md`, `references/reg-api-guide.md`, and `references/reg-api-patterns.yaml`.
    If implementation exists, also read `asc-kernel/src/{OP}.cpp`.
    Verify:
    1. The design uses `AscendC::Reg` for vector compute, cast, and reductions.
    2. No `AscendC::MicroAPI`, Membase, raw `asc_*` calls other than `asc_vf_call`, or classic AscendC compute/cast/reduce calls are planned or implemented.
    3. Reg wrappers follow the `__simd_vf__` + `__aicore__` + `asc_vf_call` shape.
    4. Tail masks are element-count based and applied to stores.
    5. Reductions use 32B scalar slots and avoid `LocalTensor::GetValue()` scalar pullback for Reg-produced values.
    6. Cast paths specify `CastTrait`, `LoadDist`, and `StoreDist`, including B16 unpack/pack where needed.
    7. Dependent Reg wrapper calls are separated by `PipeBarrier<PIPE_V>()`.
    8. If a VF fusion limit `N` has been specified for this operator (in `STATE.md`, the design doc, or the user request), each `__simd_vf__` function fuses ≤ `N` VF compute instructions; longer chains are split across multiple wrappers chained via separate `asc_vf_call` invocations. If no limit is specified, report this check as N/A.
    For each check, state PASS, FAIL, or CONCERN with rationale.
    Write findings to `asc-kernel/docs/{OP}/plans/review_reg_api.md`.
  """
)
```

## Post-Review Workflow

After both review agents complete:

1. Verify that each `review_*.md` file exists and contains at least one PASS/FAIL/CONCERN verdict.
2. Read their findings files.
3. Address any FAIL issues — update the definition/design doc.
4. If issues are substantive, re-run the relevant review agent.
5. Commit only after all review findings are resolved or acknowledged.

## Error Handling

- **Agent timeout or no output:** Re-run the agent once. If it fails again, perform the review manually.
- **Empty findings file:** The agent likely encountered an error reading the input files. Verify file paths and re-run.
- **Contradictory findings:** Read both findings and the source docs, make a judgment call. Document the resolution in the review file.
- **Hallucinated issues:** Cross-check each FAIL finding against the actual source before acting on it. If the finding references code or constraints that don't exist, discard it.
