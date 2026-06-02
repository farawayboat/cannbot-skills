---
name: dsl-baseline-generation
disable-model-invocation: true
description: Generate initial AscendDSL code (class structure, compute, tiling) from functional PyTorch for pure Vector operators. Use after ascend-call-generation creates the project scaffold.
---

## What I do

Generate initial AscendDSL code with proper class structure, compute methods, and tiling logic for NPU architecture.

## Sub-Agent Strategy

This skill reads **large reference files** that are only needed during generation and should not pollute the main orchestrator's context window.

**When called from cake/cake-evo**: The orchestrator SHOULD delegate this skill to a `general-purpose` sub-agent. The sub-agent prompt must include:
- `op_name` and path to `{op_name}_functional.py`
- Operator category (from `op_desc.json`)
- Tiling pre-classification results (category, TOP3 pitfalls, conservative starting point)
- The full text of this SKILL.md (so the sub-agent knows the workflow)
- Instruction to save the output to `output/{op_name}/{op_name}_dsl.py`

**Example orchestrator delegation**:
```
Agent({
  description: "Generate DSL baseline for {op_name}",
  prompt: "Generate AscendDSL code for operator {op_name}. [include: functional.py content, category, tiling classification, SKILL.md instructions]. Save to output/{op_name}/{op_name}_dsl.py. Report: file path and verification checklist results.",
})
```

The sub-agent reads all reference files, generates the DSL, verifies the checklist, and returns only the result summary according to the workflow below.

**When called directly** (not from cake): Execute the workflow below in the current context.

## Workflow

1. Read input functional PyTorch code `{op_name}_functional.py`
2. Select appropriate example:
   - read example input file in dir: `references/input_example/`
   - read example output file in dir: `references/output_example/`
3. read ascend dsl knowledge @references/ascendDSL.py
4. generate Ascend DSL code
5. Save to `output/{op_name}/{op_name}_dsl.py`
6. Continue to the next step in agent workflow

### input explain
- **[module_fn]**: a pure PyTorch functional implementation  
- **[Model Definition]**: a `Model(nn.Module)` calling [module_fn]  
- **[Configurations]**: hyper-parameters and input helper functions  

### generate requirment
Your task is to generate an **Ascend DSL** that replicates the computation in [module_fn], optimized for the input shape specified in Configurations.
You only can launch a kernel once.
Follow the implementation patterns demonstrated in the example, **always use `tl.num_vec_cores()` for dynamic core count** (never hard-code `n_cores = 16` or any constant), and adopt a similar core partitioning and tiling strategy where applicable.
Use **pivot distribution** to handle workloads not evenly divisible by core count:
```
n_cores   = tl.num_vec_cores()
n_used    = min(n_cores, total_work)
base      = total_work // n_used
pivot     = total_work % n_used       # first 'pivot' cores get base+1 units
# in kernel:  my_count = base + (1 if pid < pivot else 0)
#             my_start = pid * base + min(pid, pivot)
```
Note that the Ascend DSL host side must use the same argument list as module_fn.
Therefore, the inputs passed from the host to module_fn must already match the exact shapes expected by module_fn, including any shapes that result from transposed dimensions or similar transformations.
Natural-language comments are mandatory and are part of the DSL.

**⚠️ CRITICAL: NO SIMPLIFICATION OR PLACEHOLDERS ALLOWED**

You MUST implement the COMPLETE algorithm from module_fn. This is NOT a baseline or prototype - it is the FULL implementation.

**FORBIDDEN**:
- ❌ Placeholder values (e.g., `gate_val = 0.5`, `result = 0.0`)
- ❌ Simplified logic (e.g., skipping RMSNorm, using fixed constants)
- ❌ Comments like "simplified", "placeholder", "TODO", "will be refined later"
- ❌ Partial implementations (e.g., only processing first tile, skipping loops)
- ❌ Approximations that don't match the reference (e.g., `x * 0.5` instead of full sigmoid)

**REQUIRED**:
- ✅ Implement EVERY operation from module_fn exactly as specified
- ✅ Use ALL input tensors (verify each input is loaded and used)
- ✅ Implement ALL loops (tile loops, reduction loops, etc.)
- ✅ Use proper AscendC APIs (reduce_sum, vexp, vsqrt, etc.) - do NOT use Python math functions
- ✅ Accumulate across ALL tiles for reductions (not just last tile)
- ✅ Apply ALL activations and transformations correctly
- ✅ Handle ALL edge cases (boundary conditions, special values)

**Verification Checklist** (must pass before considering DSL complete):
- [ ] Does the DSL match module_fn's computation exactly?
- [ ] Are all input tensors loaded and used?
- [ ] Are all loops from module_fn present?
- [ ] Are reductions accumulated correctly across tiles?
- [ ] Are activations applied with proper DSL APIs?
- [ ] Will different inputs produce different outputs?
- [ ] Is there any placeholder or simplified logic? (must be NO)

If the algorithm is complex (e.g., multi-step fusion, convolution, attention), break it down into clear steps with comments, but implement EVERY step completely.
