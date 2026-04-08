# Fragment-Based Kernel Development Design

## Summary

Modify the kernel implementation flow (Step 3) to support **fragment-level parallel development and verification**. For complex operators (VF/compute functions >= 2), the kernel is decomposed into independent fragments, each developed and verified in isolation via direct invoke mode, then assembled into the final kernel.

This applies to **all platforms and modes**: ascend950 regbase, ascend950 DAG, ascend910b membase, and both full operator (`invoke_mode: "full"`) and direct invoke (`invoke_mode: "direct"`).

## Problem

Current kernel generation produces the entire kernel logic in one shot (Phase 2). For complex operators with multiple VFs or compute stages, when the generated code has issues:
- Hard to isolate which VF/function is incorrect
- Precision errors may compound across stages, obscuring root cause
- Debug cycle is long: modify whole kernel -> recompile whole operator -> retest everything

## Design

### 1. Modified Step 3 Flow

Current flow:
```
Step 3.1  Implementer Phase 1: host-side code (tiling, _def.cpp, etc.)
Step 3.2  Implementer Phase 2: kernel logic (entire _regbase.h / .h)
```

New flow (complex operators):
```
Step 3.1    Implementer Phase 1 (unchanged): host-side code
Step 3.2    Implementer Phase 2-Skeleton: kernel skeleton + stub functions
              ↓ MasterAgent decision: VF/compute functions >= 2 → fragment mode
Step 3.3    Parallel Fragment Agents: each fragment as independent direct invoke project
Step 3.4    Implementer Assembly: integrate verified fragments into skeleton
Step 3.5    Continue original flow (validator → tester)
```

Simple operators (single VF/compute function) continue to use the original Phase 2 flow with zero changes.

### 2. Kernel Decomposition Plan (in design.md)

MasterAgent adds a **Kernel Decomposition** section to design.md during the design phase:

```markdown
## Kernel Decomposition

### Trigger
- VF/compute function count: N (>= 2, fragment mode enabled)

### Fragment Table

| # | fragment_name | type        | input tensors       | output tensors      | core APIs   | math definition |
|---|--------------|-------------|--------------------|--------------------|-------------|-----------------|
| 1 | copy_in      | data_move   | x[tile_len]        | x_local[tile_len]  | DataCopy    | memcpy          |
| 2 | vf_cast      | compute     | x_local(half)      | y_local(float)     | Cast        | float(x)        |
| 3 | vf_mul       | compute     | y_local, scale     | z_local            | Mul         | y * scale       |
| 4 | copy_out     | data_move   | z_local            | z[tile_len]        | DataCopy    | memcpy          |

### Dependencies
None. All fragments can be developed and verified in parallel.
(Note: data flow implies ordering, but each fragment's direct invoke verification uses
independently constructed inputs, not outputs from other fragments.)
```

Key fields:
- **type**: `data_move` vs `compute` — determines verification method (bit-exact vs precision tolerance)
- **input/output tensors**: defines the verification boundary — gen_data.py generates data per this spec, verify_result.py generates golden per math definition
- **core APIs**: guides implementer on which APIs to use
- **math definition**: golden script implements this formula

### 3. Fragment Direct Invoke Project Structure

Each fragment lives in `output/{op_name}/fragments/{fragment_name}/`:

```
output/{op_name}/fragments/
├── vf_cast/
│   ├── vf_cast.asc           # Minimal kernel: only this fragment's logic
│   ├── CMakeLists.txt         # Reuses direct invoke template
│   ├── build.sh
│   └── scripts/
│       ├── gen_data.py        # Generates input per fragment table
│       └── verify_result.py   # Golden comparison per math definition
├── vf_mul/
│   └── ...
├── copy_in/
│   └── ...
└── copy_out/
    └── ...
```

#### Fragment .asc Structure

Each fragment .asc is a self-contained direct invoke kernel:

```cpp
#include "kernel_operator.h"

// Minimal TilingData: only fields needed for this fragment
struct {FragmentName}TilingData {
    uint32_t tileLen;
};

// Kernel class: Process() contains only this fragment's computation
class {FragmentName}Kernel {
    __aicore__ inline void Init(...) { /* buffer alloc for this fragment only */ }
    __aicore__ inline void Process() {
        CopyIn();   // bring data into UB
        Compute();  // this fragment's core logic
        CopyOut();  // write results out
    }
};

// Sections 4-6: kernel entry + KernelCall + main() (template-generated)
```

**Critical design decision**: Every compute fragment self-contains its own CopyIn/CopyOut within the .asc. Even if CopyIn is a separate fragment in the final kernel, verifying vf_cast requires data in UB, so the fragment .asc includes its own data movement. The CopyIn/CopyOut fragments themselves are verified separately for bit-exact correctness.

#### Fragment Verification

Each fragment sub-agent runs the full verify loop:
1. `python scripts/gen_data.py` — generate inputs per fragment table
2. `bash build.sh` — compile
3. `bash build.sh --run` — execute
4. `python scripts/verify_result.py` — compare against golden

Verification criteria by type:
- `data_move`: bit-exact match (input == output)
- `compute`: precision tolerance (cosine similarity, max absolute error, relative error per dtype)

Failure handling: sub-agent self-fixes (max 2 rounds), then returns failure report to MasterAgent.

### 4. Platform Coverage

| Platform | kernel_mode | Fragment .asc Template | Notes |
|----------|------------|----------------------|-------|
| ascend950 regbase | `regbase` | 950_regbase fragment template | VF-level split |
| ascend950 DAG | `dag` | 950_dag fragment template | Rarely triggered (DAG ops are usually simple) |
| ascend910b | `membase` | 910b_membase fragment template | Compute function-level split |

All three template variants derive from existing direct invoke templates, narrowed to fragment scope.

### 5. Assembly Phase

After all fragments pass verification, MasterAgent dispatches implementer with `phase: "assembly"`.

**Implementer Assembly inputs**:
- `output/{op_name}/fragments/*/` — each verified fragment's .asc
- Skeleton code from Step 3.2 (in ops-* repo or output .asc)

**Assembly work** (governed by Assembly Contract — see guidelines):
1. Read each fragment .asc, extract the stub method body (method signatures are fixed by skeleton)
2. Fill method bodies into corresponding `// FRAGMENT_STUB: {name}` positions in the skeleton
3. Adapt variable names: replace fragment `frag_` prefix variables with skeleton member variable names
4. Verify TilingData completeness (skeleton already contains all fields — check only, do NOT modify)
5. Compile the complete operator to verify integration

**Assembly Contract** (defined in decomposition guidelines):
- Method signatures fixed by skeleton — fragment implementations must match
- Fragment code uses `frag_` prefix for local variables — assembly does text substitution
- TilingData fields defined in design.md, generated in skeleton — assembly does not add/modify fields
- Assembly only replaces FRAGMENT_STUB method bodies, does not touch Init/Process/member declarations

**By invoke_mode**:

| invoke_mode | Skeleton Location | Fill Target | Compile Command |
|------------|-------------------|-------------|-----------------|
| `full` (complete operator) | ops-* repo `_regbase.h` / `.h` | Corresponding function positions | `bash build.sh --pkg --soc=X` |
| `direct` (kernel direct invoke) | `output/{op_name}/{op_name}.asc` | Same .asc file | `bash build.sh` |

**Failure handling**:
- Compile failure → implementer self-fixes (max 2 rounds) → escalate to compile-debugger
- Assembly only does "transport + adapt" — does NOT alter fragment core logic. Compile failures are likely interface adaptation issues (TilingData field names, buffer variable names), not algorithm errors. This is the core value of fragment verification.

### 6. Implementer Agent Changes

The implementer agent gains two new task modes via the `phase` parameter:

| phase | Description | Input | Output |
|-------|-------------|-------|--------|
| `"skeleton"` | Generate kernel skeleton with stub functions | spec.json, design.md (with decomposition plan) | Skeleton code with clearly marked stub positions |
| `"fragment"` | Develop a single fragment in direct invoke mode | Fragment table row, knowledge injection, template | Verified fragment .asc + gen_data.py + verify_result.py |
| `"assembly"` | Integrate verified fragments into skeleton | Fragment .asc files, skeleton code | Complete kernel, compile-verified |

Existing phases (`"phase1"`, `"phase2"`) remain unchanged for simple operators.

### 7. Files to Modify

**New files**:
- `teams/ascendc-fusion-ops-team/references/guidelines/kernel_decomposition.md` — guidelines for writing the Kernel Decomposition section in design.md
- `teams/ascendc-fusion-ops-team/references/templates/direct_invoke/fragment/` — fragment-level templates per kernel_mode (950_regbase, 950_dag, 910b_membase)

**Modified files**:
- `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md` — Step 3 adds fragment mode branch (3.2 skeleton → 3.3 parallel fragments → 3.4 assembly)
- `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md` — add fragment mode support for direct invoke
- `agents/ascendc-fusion-ops/ascendc-fusion-ops-implementer.md` — add `skeleton`, `fragment`, `assembly` task modes
- `teams/ascendc-fusion-ops-team/CLAUDE.md` — update Step 3 flow description, add fragment dispatch protocol

**Unchanged**:
- Validator / Tester / Compile-debugger / Precision-debugger — they work after assembly, inputs unchanged
- spec.json format — decomposition info lives in design.md
- build.sh / CMakeLists templates — fragment projects reuse existing direct invoke build infrastructure
