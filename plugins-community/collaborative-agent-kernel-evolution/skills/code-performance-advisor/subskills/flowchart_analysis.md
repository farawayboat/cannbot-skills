---
name: flowchart_analysis (Pipeline Flowchart Diagnostics)
description: Deep bottleneck analysis for low-confidence cases (max_score < 0.3) using msprof simulator flow chart. Generates timeline PNG, parses trace.json, and maps pipeline patterns to code-level fixes.
---

## What I do

I diagnose performance bottlenecks that **cannot be matched by expert rules** (max_score < 0.3) by generating and interpreting an instruction-level pipeline flowchart from the msprof op simulator. Unlike `deep_research` (which works from CSV metrics alone), I consume the actual cycle-accurate trace to identify patterns such as SCALAR dominance, MTE wait starvation, or FLOWCTRL overhead — and map them directly to source code.

**Prerequisite**: `msprof_profiling_flowchart_helper` skill must be available. If the simulator cannot run (missing binary or environment), fall back to `deep_research`.

---

## Trigger Conditions

Invoked by the ROUTE stage when `max_score < 0.3` AND:
- A compiled kernel binary exists under `workspace/inputs/{op}/` (or `output/{op}/`)
- The msprof simulator is reachable (`msprof op --application=sim`)

If either condition is missing, degrade gracefully to `deep_research`.

---

## 5-Step Workflow

```
Step 1: Generate flowchart
   Run msprof_profiling_flowchart_helper → trace.json + PNG

Step 2: Visual inspection
   Claude reads PNG → quick pattern classification

Step 3: Quantitative trace analysis
   analyze_trace.py → flow ratios, hot instructions, bubble detection

Step 4: Pattern matching
   Map trace findings to pipeline_patterns.md (7 patterns)

Step 5: Code-level suggestions
   Trace pattern → source file + line → diff proposal
```

---

## Step 1: Generate Flowchart

Invoke `msprof_profiling_flowchart_helper` via the full automation script. Paths are derived from workspace state.

```bash
# Locate compiled binary (prefer workspace copy, fall back to output/)
PROJ_DIR="output/{op}/{OpCustom}"   # e.g. output/mhc_pre/MhcPreCustom

# Full auto-run: config generation + simulator + trace analysis + PNG
python3 ${CLAUDE_PLUGIN_ROOT}/skills/msprof_profiling_flowchart_helper/scripts/run_msprof_simulator.py \
  --project-dir $PROJ_DIR \
  --blockdim {blockdim} \
  --op-name {op} \
  --tiling-values '{...}' \
  --inputs '[...]' \
  --outputs '[...]'

# Outputs land in:
#   output/{op}/msprof_report/figs/timeline_*.png
#   output/{op}/msprof_report/reports/analysis_*.md
#   output/{op}/msprof_report/raw/OPPROF_*/
```

**Required tiling/input values**: Read from `workspace/inputs/{op}/op_description/` or from the operator's tiling struct. If values are unknown, ask the user before proceeding.

**Known pitfalls** (from `msprof_profiling_flowchart_helper/SKILL.md`):
1. `blockdim` — no underscore (not `block_dim`)
2. dtype field name is `type` (not `dtype`)
3. `kernel_name` must end with `_0`
4. Remove `workspace size=0` param_desc entries entirely
5. `LD_LIBRARY_PATH` must include `simulator/Ascend910B2/lib`
6. All paths must be absolute

---

## Step 2: Visual Inspection

Read the generated PNG using the Read tool. Perform quick visual classification:

| Observation | Pattern | Urgency |
|-------------|---------|---------|
| Red (SCALAR) dominates >80% of timeline | SCALAR-Bound | Critical |
| Blue (MTE2) forms long continuous blocks, green (VECTOR) waits | MTE2-Starvation | High |
| Green (VECTOR) dense, red/blue minimal | VECTOR-Bound (compute-intensive) | Medium |
| Brown (FLOWCTRL) spikes appear frequently | FLOWCTRL-Overhead | Medium |
| Grey (CACHEMISS) visible blocks | ICache-Miss | Low-Medium |
| VECTOR and MTE2 interleaved evenly | Double-Buffer effective | Good (check other paths) |
| Cyan (CUBE) dense | CUBE-Bound | Medium (check MTE1) |

**Output after visual inspection**:
```
Visual Pattern: {pattern_name}
Confidence: {High/Medium/Low}
Primary color: {color} ({pipe})
Evidence: {brief description of what was seen in the PNG}
```

---

## Step 3: Quantitative Trace Analysis

Run `analyze_trace.py` to extract numerical evidence:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/msprof_profiling_flowchart_helper/scripts/analyze_trace.py \
  --sim-dir output/{op}/msprof_report/raw \
  --op-name {op} \
  --report output/{op}/msprof_report/reports/flowchart_analysis.md \
  --png output/{op}/msprof_report/figs/timeline.png
```

Parse the Markdown report for these key metrics:

| Metric | Field | Threshold |
|--------|-------|-----------|
| SCALAR ratio | `pipe_ratio[SCALAR]` | > 0.80 → critical |
| MTE2 ratio | `pipe_ratio[MTE2]` | > 0.50 → high |
| VECTOR ratio | `pipe_ratio[VECTOR]` | target > 0.50 for element-wise ops |
| FLOWCTRL ratio | `pipe_ratio[FLOWCTRL]` | > 0.10 → investigate |
| CACHEMISS ratio | `pipe_ratio[CACHEMISS]` | > 0.05 → investigate |
| Wall time | `wall_us` (per core avg) | compare vs on-board profiling |
| Core stdev / mean | load balance | > 5% → imbalance |
| Top hot instruction | `top_instr[0]` | maps to root cause |

**Compute flow ratios** (normalize by total pipe activity, not wall time):
```python
total_pipe = sum(pipe_us[p] for p in pipe_us if p != "ALL")
ratio[p] = pipe_us[p] / total_pipe
```

---

## Step 4: Pattern Matching

Cross-reference with `msprof_profiling_flowchart_helper/subskills/pipeline_patterns.md`.

### Pattern Decision Tree

```
SCALAR > 0.80?
  YES → Pattern 1: SCALAR-Bound
    Hot instr = FEXP_S / FDIV_S / FMUL_S?
      YES → root cause: scalar_expf / scalar_sigmoidf in hot loop
      NO  → root cause: GetValue/SetValue loop, scalar index arithmetic
  NO → MTE2 > 0.50?
    YES → Pattern 2: MTE2-Starvation (Load bandwidth)
    NO  → VECTOR > 0.60?
      YES → Pattern 6 or 7: Compute-bound or Mixed
      NO  → FLOWCTRL > 0.10?
        YES → Pattern 4: Branch/Control overhead
        NO  → CACHEMISS > 0.05?
          YES → Pattern 5: ICache Miss
          NO  → CUBE dense?
            YES → Pattern 6: CUBE-Bound
            NO  → Pattern 7: Mixed (partial vectorization)
```

### Pattern → Root Cause → Fix Summary

| Pattern | Root Cause Indicator | Fix Direction |
|---------|---------------------|---------------|
| SCALAR-Bound | `scalar_expf`/`sigmoid` in hot loop; many `ST_XD/LD_XD` | Replace with `AscendC::Exp()`/`Sigmoid()` vector API |
| SCALAR-Bound | `GetValue` + scalar arithmetic N times | Vectorize loop: `Muls`/`Adds` on whole tensor |
| MTE2-Starvation | `DMA_MOVE` at top of hot-instr list | Double-buffer (PING/PONG pattern) |
| MTE2-Starvation | Same GM range loaded multiple times | Fuse operators, cache in UB |
| FLOWCTRL-Overhead | `B_COND` or `cq_build_*` dense | `#pragma unroll`, move boundary checks out of hot loop |
| CACHEMISS | Code body too large | Reduce inlining, simplify control flow |
| CUBE-Bound | CUBE > 60%, MTE1 gaps visible | Tune L0 tile sizes (L0A/L0B/L0C) |
| Mixed | SCALAR 30-60%, VECTOR 30-60% | Identify which scalar section; focus on top hot instruction |

---

## Step 5: Code-Level Suggestions

Produce a concrete diff for the identified root cause. Follow the same evidence and code-generation requirements as `suggest.md`.

### Output Format

```
Flowchart Analysis: {op_name}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Pipeline Pattern:   {pattern_name}
Confidence:         {High/Medium/Low}

Trace Evidence:
  - SCALAR ratio:   {value}% (threshold: 80%)
  - MTE2 ratio:     {value}%
  - VECTOR ratio:   {value}%
  - Wall time:      {value} us/core (avg over {N} cores)
  - Top instruction: {instr} ({pipe}, {count}x, {us}us total)

Root Cause:
  {1–2 sentences linking hot instruction to source code pattern}
  Location: {file}:{line_range}

Code Fix:
  Principle: {one-sentence description of the change}
  Equivalence: {EXACT / WITHIN_TOLERANCE / APPROXIMATE — see algorithm_redesign.md}

  Before ({file}:{line}):
  ```cpp
  {current_code_block}
  ```

  After:
  ```cpp
  {proposed_code_block}
  ```

  Diff:
  ```diff
  {git-style diff}
  ```

Expected Impact:
  - SCALAR ratio: {before}% → {after}% (estimate)
  - VECTOR ratio: {before}% → {after}% (estimate)
  - Task duration: {before}us → {after}us (estimate)
  - Reasoning: {link to pipeline_patterns.md or historical data}

Validation:
  1. Recompile and re-run evaluate.py
  2. Re-run msprof simulator to verify SCALAR ratio drops
  3. Confirm accuracy: three-way comparison must PASS
```

---

## Integration with msprof_profiling_flowchart_helper

This subskill **delegates** trace generation and raw analysis to `msprof_profiling_flowchart_helper`. Do not re-implement those scripts. The division of responsibility is:

| Responsibility | Owner |
|---------------|-------|
| Running msprof simulator | `msprof_profiling_flowchart_helper/scripts/run_msprof_simulator.py` |
| Parsing trace.json → metrics | `msprof_profiling_flowchart_helper/scripts/analyze_trace.py` |
| Rendering PNG timeline | `msprof_profiling_flowchart_helper/scripts/render_trace.py` |
| Pattern classification (7 patterns) | `msprof_profiling_flowchart_helper/subskills/pipeline_patterns.md` |
| **Mapping patterns → code diffs** | **This subskill (flowchart_analysis)** |
| **Integrating into advisor workflow** | **This subskill (flowchart_analysis)** |

---

## Degradation Rules

| Situation | Action |
|-----------|--------|
| Simulator binary missing | Fall back to `deep_research` with note: "flowchart unavailable, using CSV-only analysis" |
| `run_msprof_simulator.py` fails | Attempt `--analyze-only` if OPPROF directory already exists; else fall back |
| PNG unreadable | Proceed with text-only trace analysis from `analyze_trace.py` Markdown report |
| Tiling values unknown | Ask user; do not guess (wrong values produce misleading traces) |
| trace.json empty / zero events | Indicate "simulator produced no events — verify LD_LIBRARY_PATH and blockdim"; do not proceed |

---

## Constraints

- **Tiling values must match actual runtime**: Use the tiling struct from the compiled binary's host code, not estimates.
- **One pattern per cycle**: Report the dominant pattern; if secondary patterns are present, note them but do not propose fixes for them in the same cycle.
- **Code provenance required**: Every code block in the diff must cite the source file and line number.
- **AscendC API validation**: Before proposing any vector API, verify it exists in `references/standards/ascendc_api_validation_reference.md`. Mark unknown APIs as `[VERIFICATION NEEDED]`.
- **UB capacity check**: When adding new UB buffers, verify total UB stays within 256 KB × 80% (per `suggest.md` UB Capacity Check section).
- **Accuracy gate**: Do not suggest APPROXIMATE transformations without prior equivalence analysis (see `algorithm_redesign.md`).

---

## References

| Resource | Purpose |
|----------|---------|
| `msprof_profiling_flowchart_helper/SKILL.md` | Full simulator setup guide and pitfalls |
| `msprof_profiling_flowchart_helper/subskills/pipeline_patterns.md` | 7-pattern library with hot-instruction → root-cause mapping |
| `msprof_profiling_flowchart_helper/notes/trace_analysis_guide.md` | trace.json field semantics and analysis method |
| `msprof_profiling_flowchart_helper/notes/msprof_config_format.md` | JSON config schema and common mistakes |
| `subskills/algorithm_redesign.md` | If SCALAR bound and rules are exhausted, escalate here |
| `subskills/suggest.md` | Code generation and UB capacity check standards |
| `references/standards/ascendc_api_validation_reference.md` | Validated AscendC API list |
