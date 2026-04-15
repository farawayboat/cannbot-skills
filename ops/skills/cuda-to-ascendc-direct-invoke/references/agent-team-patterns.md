# Agent Team Patterns

When porting multiple operators simultaneously or when a single operator benefits from parallel review, use subagents or parallel worker sessions for coordination.

## When to Use Parallel Review Or Worker Teams

- Porting 2+ operators simultaneously (each in its own worktree)
- Complex operators where Phase 3-4 review and Phase 5-6 implementation benefit from parallel work

## Single-Operator Team (Review-Focused)

For one operator with parallel review, use your assistant's standard subagent or background-worker mechanism:

```
# The lead session handles Phases 0-3 (writing definition doc)
# Then spawns review subagents for Phase 3 review:
spawn "math-reviewer" to review math correctness
spawn "semantics-reviewer" to review semantics and edge cases
```

Review subagents write to distinct files and do NOT need worktree isolation.

## Multi-Operator Team (Parallel Porting)

For porting multiple operators simultaneously, spawn isolated workers — each in its own worktree or isolated workspace:

```
# Create task records for coordination
create a task: "Port {OP1}"
create a task: "Port {OP2}"

# Spawn isolated workers
spawn "{OP1}-porter" in a separate worktree/workspace
spawn "{OP2}-porter" in a separate worktree/workspace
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

Always use separate worktrees or equivalent isolated workspaces when parallel workers need to modify shared files like `CMakeLists.txt` or `run.sh`.

## Merge Strategy

After all operators are ported in separate worktrees:

1. Designate one worker (or the lead session) as the merge coordinator.
2. Merge worktree branches sequentially into the main branch.
3. Resolve `CMakeLists.txt` conflicts by combining target lists from each branch.
4. Resolve `run.sh` conflicts by combining test binary entries.
5. Run a full build and test after the final merge to verify integration.

## Communication Patterns

Team members coordinate through a shared task list:

1. **Lead session** creates tasks and assigns them
2. **Worker sessions** claim tasks in the shared tracker
3. **Review subagents** write findings to `plans/review_*.md` and mark review tasks complete
4. **Lead session** monitors task status and incorporates review findings

Use your platform's normal messaging or task-comment mechanism for direct coordination:
- Ask `math-reviewer` to also check the edge case for `x=0`
- Notify all workers when `CMakeLists.txt` has been updated so they can rebase or pull changes

Shutdown is only needed for persistent worker sessions, not for short-lived review subagents that complete naturally.
