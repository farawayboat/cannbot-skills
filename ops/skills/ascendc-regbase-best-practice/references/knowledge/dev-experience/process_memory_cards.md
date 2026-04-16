---
title: Process Memory Cards
purpose: Recover the right regbase context after long sessions, compression, or handoff without drifting to the wrong branch assumptions.
read_when:
  - The session is long, compressed, or handed off to another agent.
  - You can still see the code but no longer trust the reasoning behind the current branch choices.
not_for:
  - First-pass algorithm design
  - API-family selection
keywords:
  - context reload
  - handoff
  - memory loss
  - branch drift
next_reads:
  - ../regbase_development_guide.md
  - regbase_programming_notes.md
  - regbase_build_notes.md
depth: foundation
topic_type: dev-experience
---

# Process Memory Cards

This note distills the highest-value process reminders from the shared `docs/knowledge/notes/process/` material into a regbase-friendly form. It is meant for long sessions, context compression, or any point where the branch feels stable but the reasoning behind it is getting fuzzy.

## Card 1: Reload The Routed Context After Memory Loss

After a long session or compression event:

- reload the current team workflow before acting
- reload `/ascendc-regbase-best-practice` before explaining regbase-specific behavior
- re-confirm target platform and branch in the design packet or user request
- do not continue critical implementation steps from memory alone

This prevents “quiet branch drift”, where the code stays in regbase but the reasoning silently falls back to the default template path.

## Card 2: Separate Structural Progress From Mathematical Progress

Treat these as different milestones:

1. project skeleton exists
2. host tiling contract is wired
3. kernel entry and branch packet compile
4. compute chain is correct
5. validation artifacts are credible

Do not count a later milestone as complete just because an earlier one succeeded. A build that proves the skeleton compiles says nothing about the math path.

## Card 3: Compile Success Is Not Artifact Success

Compilation logs can claim success while the actual artifact set is incomplete. Re-check:

- kernel objects or generated binaries really exist
- the expected output directory contains fresh files
- the targeted operator was actually included in the build scope
- the selected SoC is supported by the operator’s config

The practical lesson is simple: trust produced files and installable artifacts more than a green-looking console line.

## Card 4: Re-read API Semantics Before Explaining Or Fixing

If the issue is about API meaning, synchronization, or data movement:

- re-open the relevant regbase API reference
- verify the semantic assumption against the local knowledge cards
- only then explain, redesign, or patch

The expensive mistakes in Ascend C often come from “pattern memory” rather than from syntax. Regbase and membase can make similar-looking code imply different execution models.

## Card 5: Keep Phase Boundaries Sharp

When recovering a partially completed task, first ask which phase is actually broken:

- branch routing
- design packet
- host tiling contract
- kernel compute path
- precision validation
- build/package/install path

Fix the first broken phase instead of editing every layer at once. This keeps repairs narrow and stops a structural issue from turning into a fake math issue.

## Related Documents

- [[requirements_analysis_patterns]]
- [[regbase_programming_notes]]
- [[regbase_build_notes]]
- [[../patterns/kernel_design_patterns]]
- [[../pitfalls/symptom_to_cause]]
