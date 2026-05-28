# Agent Team Patterns

When porting multiple operators simultaneously or when a single operator benefits from parallel review, use Agent Teams for coordination.

## When to Use Agent Teams

- Porting 2+ operators simultaneously (each in its own worktree)
- Complex operators where Phase 3-4 review and Phase 5-6 implementation benefit from parallel work

## Single-Operator Team (Review-Focused)

For one operator with parallel review, use the standard Agent tool with `run_in_background=true`:

```
# The lead agent handles Phases 0-3 (writing definition doc)
# Then spawns review agents for Phase 3 review:
Agent(name="math-reviewer", subagent_type="general-purpose",
      run_in_background=true, prompt="...")
Agent(name="semantics-reviewer", subagent_type="general-purpose",
      run_in_background=true, prompt="...")
```

Review agents write to distinct files and do NOT need worktree isolation.

## Multi-Operator Team (Parallel Porting)

For porting multiple operators simultaneously, spawn isolated agents — each in its own worktree:

```
# Create tasks for coordination
TaskCreate(subject="Port {OP1}", description="Full implementation of {OP1}")
TaskCreate(subject="Port {OP2}", description="Full implementation of {OP2}")

# Spawn isolated agents
Agent(name="{OP1}-porter", subagent_type="general-purpose",
      isolation="worktree",
      prompt="Use the cuda-to-ascendc-direct-invoke skill to build {SOURCE_1}. Follow all phases.")

Agent(name="{OP2}-porter", subagent_type="general-purpose",
      isolation="worktree",
      prompt="Use the cuda-to-ascendc-direct-invoke skill to build {SOURCE_2}. Follow all phases.")
```

## Worktree Isolation Rules

When multiple agents work in parallel, shared files create conflicts:

| File | Conflict Risk | Mitigation |
|------|---------------|------------|
| `CMakeLists.txt` | High — both agents add targets | Use worktree isolation; merge at end |
| `run.sh` | High — both agents add test binaries | Use worktree isolation; merge at end |
| `src/{OP}.cpp` | None — distinct files per operator | Safe for parallel work |
| `include/{OP}.h` | None — distinct files per operator | Safe for parallel work |
| `tests/{OP}_test.cpp` | None — distinct files per operator | Safe for parallel work |

Always use `isolation="worktree"` when agents need to modify shared files like `CMakeLists.txt` or `run.sh`.

## Merge Strategy

After all operators are ported in separate worktrees:

1. Designate one agent (or the lead) as the merge coordinator.
2. Merge worktree branches sequentially into the main branch.
3. Resolve `CMakeLists.txt` conflicts by combining target lists from each branch.
4. Resolve `run.sh` conflicts by combining test binary entries.
5. Run a full build and test after the final merge to verify integration.

## Communication Patterns

Team members coordinate through the shared task list:

1. **Lead agent** creates tasks and assigns them
2. **Worker agents** claim tasks via `TaskUpdate(owner="my-name")`
3. **Review agents** write findings to `plans/review_*.md` and mark review tasks complete
4. **Lead agent** monitors `TaskList` and incorporates review findings

Use `SendMessage` for direct coordination:
- `SendMessage(to="math-reviewer", message="Please also check the edge case for x=0")`
- `SendMessage(to="*", message="CMakeLists.txt has been updated, pull before building")`

Shutdown is only needed for persistent team agents, not for background review agents that complete naturally.
