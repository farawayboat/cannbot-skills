# Precision Debug Playbook

Use this playbook when compile and basic execution are no longer the main problem and the remaining issue is numerical mismatch, unstable output, or an unclear precision failure.

## Debugging Goal

Find the first meaningful divergence, classify the failure, and repair it with the smallest change that preserves the regbase path.

## Entry Conditions

This playbook is the right entry when at least one of these is true:

- output is close but outside tolerance
- only certain dtypes, value ranges, or shapes fail
- the operator runs but intermediate math appears unstable
- review points to cast timing, reduction accuracy, or sync-related corruption

If the result is completely wrong or the kernel does not run, solve the functional problem before using this precision flow.

## Phase 1: Confirm It Is Really A Precision Issue

1. Separate functional failure from numeric drift.
2. Compare output shape, dtype, and rough magnitude to the expected result.
3. Record whether the failure is:
   - global and systematic
   - sparse and localized
   - only on boundaries or special values
   - only on low-precision paths

## Phase 2: Minimize The Reproduction

Move from broad failure to small evidence:

1. start with one minimal failing input
2. add boundary values and special values
3. compare aligned and non-aligned shapes if needed
4. isolate a single dtype path before widening the matrix

Do not widen test coverage while the root cause is still unknown.

## Phase 3: Read The Likely Failure Sources

Use these references in order:

1. [Pitfalls Index](../pitfalls/index.md)
2. [Precision Guide](../pitfalls/precision_guide.md)
3. [Regbase API Sync](../api/regbase_api_sync.md) when corruption may come from ordering or barriers
4. [Regbase Operator Patterns](../patterns/regbase_operator_patterns.md) when the failure is tied to reduction or post-process structure

## Phase 4: Run The Fast Checks

Before instrumenting heavily, try the fastest high-signal checks:

- inspect error distribution and worst samples
- verify dtype transitions and cast timing
- check for overflow, underflow, divide-by-zero, and subtractive cancellation
- inspect reduction accumulation strategy
- confirm the path is not accidentally following membase assumptions

Keep a count of fast attempts. If repeated quick checks do not isolate the issue, switch to binary debugging instead of improvising new guesses.

## Phase 5: Switch To Binary Debugging When Needed

Use this fallback loop when quick checks stop producing signal:

1. break the math into ordered stages
2. print or compare one stage at a time
3. find the first stage where CPU and NPU meaningfully diverge
4. inspect only that stage's API, dtype, and dataflow decisions

This is slower than quick checks, but it is the most reliable way to stop blind trial-and-error.

## Phase 6: Classify The Root Cause

Map the first divergence into one of these buckets:

- API limit or misuse
- unstable formula or ordering
- insufficient intermediate precision
- reduction accumulation error
- synchronization or stale-data issue
- branch confusion between regbase and membase habits

Once the bucket is clear, choose one minimal fix and validate it before making any broader cleanup.

## Phase 7: Validate The Fix

The fix is not complete until all of these are true:

- the original failing case passes
- the minimal reproduction still passes after cleanup
- nearby edge cases do not regress
- performance impact is understood if the fix changes precision or synchronization

If the fix introduces branch-semantic or review concerns, continue with [[review_and_fix_playbook]].

## Anti-Patterns

- rewriting the whole kernel after a failed tolerance check
- treating every mismatch as a precision problem before checking functionality
- trying many untracked tweaks instead of narrowing the first divergence
- keeping a weak fusion or branch assumption alive while debugging

## Related Documents

- [[index]]
- [[dev_workflow_playbook]]
- [[review_and_fix_playbook]]
- [[../pitfalls/index]]
- [[../pitfalls/precision_guide]]
- [[../api/regbase_api_sync]]
- [[../patterns/regbase_operator_patterns]]
