# STATE.md Template

<!-- This template must stay synchronized with the phases in SKILL.md. -->

Use this as the starting template for `asc-kernel/docs/{OP}/STATE.md`.

```markdown
# {OP} Ascend C Implementation

Source: {SOURCE_DESCRIPTION}
Source type: {SOURCE_TYPE}
Created: {DATE}

## Phase 2: Build & Test Infrastructure
- [ ] Create `include/{OP}.h` with API declarations (stub)
- [ ] Create `src/{OP}.cpp` with namespace skeleton (stub `Run<T>()` returning `Status::Ok()`)
- [ ] Update `CMakeLists.txt` with library + test targets
- [ ] Create `tests/{OP}_test.cpp` with minimal GTest placeholder
- [ ] Verify `bash build.sh && bash run.sh` passes
- [ ] Commit

## Phase 3: Operator Definition Document
- [ ] Analyze operator source and extract mathematical semantics
- [ ] If source code provided: check for iterative accumulation patterns — evaluate precision risk
- [ ] If formula/description: confirm formula with user and fill in missing I/O details
- [ ] Write `docs/{OP}/{OP}_definition.md`
- [ ] Subagent review: math correctness (verdict: PASS/FAIL/CONCERN)
- [ ] Subagent review: semantics & edge cases (verdict: PASS/FAIL/CONCERN)
- [ ] Polish and commit

## Phase 4: Operator Design Document
- [ ] Write `docs/{OP}/{OP}_design.md`
- [ ] Document any UB-to-UB copy path: byte count, `32B` block alignment, bitwise-copy requirement, minimum buffer size, tail handling
- [ ] For every block-size or transfer-count constant, verify `count * sizeof(T) >= 32` for all supported dtypes (fp16, fp32)
- [ ] If output dtype differs from compute dtype, design Cast chain per implementation-patterns.md § Cast Type Support Matrix
- [ ] Subagent review: UB budget & tiling math (verdict: PASS/FAIL/CONCERN)
- [ ] Subagent review: instruction sequence & dependency ordering (verdict: PASS/FAIL/CONCERN)
- [ ] Polish and commit

## Phase 5: CPU Reference & Test Suite
- [ ] Write CPU reference function
- [ ] Write `tests/{OP}_cases.h` (minimum: one case per dtype, small/large/non-aligned shapes, edge-case values)
- [ ] Check test naming for collisions with C/C++ standard library symbols
- [ ] Write host helper tests
- [ ] Write parameterized NPU tests
- [ ] Verify tests compile; stub should cause NPU test failures
- [ ] Commit

## Phase 6: Kernel Implementation
- [ ] Implement `CalcTiling<T>()`
- [ ] Implement `{OP}_process_tile<T>()`
- [ ] Verify every `TBuf::Get<T>()` call is guarded by the same `if constexpr` condition as its corresponding `pipe.InitBuffer()`
- [ ] Verify all helpers used in device code are valid in device compilation context
- [ ] **Pre-build gate:** grep kernel `.cpp` for `ceil_div`, `align_down`, `align_up`, and any other host-only utility calls inside `__aicore__` functions — replace with inline arithmetic before compiling
- [ ] Implement `{OP}_kernel<T>()`
- [ ] Implement `RunOnDevice<T>()`
- [ ] Wire up public `Run<T>()` + explicit instantiations (`std::uint16_t` and `float`)
- [ ] Build passes
- [ ] All tests pass locally
- [ ] Commit

## Phase 7: Remote Validation
- [ ] When adding {OP} to `run.sh`, place its test binary before any operators with known intermittent failures
- [ ] Verify kernel source contains full implementation (not Phase 2 stub)
- [ ] Commit triggers remote validation
- [ ] Remote build passes
- [ ] Remote tests pass
- [ ] If needed, force a clean remote rebuild when output appears stale
- [ ] Iterate if needed

## Phase 8: Final Documentation
- [ ] Update `docs/index.md`
- [ ] Update `AGENTS.md` if the repository uses it
- [ ] Verify all STATE.md checkboxes are checked
- [ ] Final commit
```
