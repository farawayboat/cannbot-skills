# Ascendc-Regbase-Dev Knowledge Expansion Design

## Goal

Expand `ops/skills/ascendc-regbase-dev/` from a small regbase note pack into a deeper standalone knowledge library that is suitable for agentic RAG.

The expanded library should:

- keep `ascendc-regbase-dev` self-contained instead of relying on external links
- preserve and improve internal markdown and Obsidian-style wikilink navigation
- cover regbase-specific knowledge plus high-quality general Ascend C material that is genuinely useful for regbase development
- expose stable entry points for agents through one global index and one index per first-level directory

## Scope

This round expands only the knowledge assets under `ops/skills/ascendc-regbase-dev/`.

It does not redesign:

- `ops/teams/ops-direct-invoke/`
- `ops/skills/ascendc-regbase-dev/SKILL.md` trigger contract beyond directory/index references
- the current regbase workflow routing shape

It may, however, update `SKILL.md` and current regbase documents so that they point to the new directory layout and indexes.

## Design Principles

1. `ascendc-regbase-dev` remains a standalone skill-owned library.
2. New content is copied or rewritten into this skill instead of linked out to other skills or old team directories.
3. Prefer high-quality source material from current `master`, but do not mechanically copy low-signal or overly team-specific text.
4. Preserve or restore document-to-document wikilink relationships wherever practical.
5. Organize for retrieval, not just reading. Indexes should help both humans and agentic RAG.

## Target Layout

The expanded skill should use this structure:

```text
ops/skills/ascendc-regbase-dev/
├── SKILL.md
├── references/
│   ├── index.md
│   ├── knowledge/
│   │   ├── index.md
│   │   ├── api/
│   │   │   ├── index.md
│   │   │   ├── regbase_api_reference.md
│   │   │   ├── regbase_api_sync.md
│   │   │   ├── regbase_api_whitelist.md
│   │   │   ├── datacopy_best_practices.md
│   │   │   ├── pipeline_and_buffer.md
│   │   │   ├── arithmetic_and_reduce.md
│   │   │   └── precision_and_runtime.md
│   │   ├── patterns/
│   │   │   ├── index.md
│   │   │   ├── regbase_operator_patterns.md
│   │   │   ├── tiling_patterns.md
│   │   │   ├── reduction_patterns.md
│   │   │   ├── broadcast_patterns.md
│   │   │   └── kernel_design_patterns.md
│   │   ├── pitfalls/
│   │   │   ├── index.md
│   │   │   ├── common_traps.md
│   │   │   ├── symptom_to_cause.md
│   │   │   ├── api_misuse.md
│   │   │   ├── precision_failures.md
│   │   │   └── regbase_vs_membase_confusions.md
│   │   └── dev-experience/
│   │       ├── index.md
│   │       ├── dev_workflow_playbook.md
│   │       ├── design_to_impl_playbook.md
│   │       ├── precision_debug_playbook.md
│   │       ├── fusion_task_playbook.md
│   │       └── review_and_fix_playbook.md
│   ├── reference-ops/
│   │   ├── index.md
│   │   ├── catalog.md
│   │   ├── fusion-selection.md
│   │   └── case-notes/
│   │       └── README.md
│   └── review/
│       ├── index.md
│       ├── review-checklist.md
│       └── fusion-review-checklist.md
└── templates/
    ├── index.md
    └── regbase-fusion-design-template.md
```

## Directory Roles

### `references/index.md`

Global entry point for agentic RAG.

It should index the library by:

- task stage: design, walkthrough, implementation, review, repair, debugging
- knowledge type: API, patterns, pitfalls, dev experience
- platform context: regbase-first, membase compatibility context
- common questions: API uncertainty, precision problems, sync issues, fusion reference mismatch, regbase-vs-membase confusion

### `references/knowledge/api/`

Holds authoritative API-facing material for regbase work and closely related general Ascend C API practices.

This directory should mix:

- existing regbase-specific cards
- curated and rewritten material extracted from current shared API best-practice docs

### `references/knowledge/patterns/`

Holds implementation patterns and architecture patterns, not raw API lookup notes.

This includes:

- regbase operator patterns
- tiling patterns
- reduction and broadcast patterns
- kernel design patterns that remain valid for regbase direct-invoke work

### `references/knowledge/pitfalls/`

Holds high-frequency mistakes, symptom-driven debugging entry points, and confusion patterns that repeatedly block development.

This directory is meant to be operationally useful for both design review and repair loops.

### `references/knowledge/dev-experience/`

Holds workflow-level engineering experience and practical playbooks, not API specs.

This is where development methodology, design-to-implementation guidance, review/fix loops, and fusion-task operating guidance should live.

### `references/reference-ops/`

Continues to hold reference-operator material, but now with an explicit local index so agents can enter that subtree directly.

### `references/review/`

Continues to hold review checklists, but with its own local index for retrieval and navigation.

### `templates/`

Continues to hold authoring templates, but with a local index and consistent wikilink entry points.

## Content Strategy

### API Content

Keep these current regbase cards, but move them under `knowledge/api/`:

- `regbase_api_reference.md`
- `regbase_api_sync.md`
- `regbase_api_whitelist.md`

Add curated API support documents derived from high-quality shared sources:

- `datacopy_best_practices.md`
- `pipeline_and_buffer.md`
- `arithmetic_and_reduce.md`
- `precision_and_runtime.md`

These should not be raw copies when the original material is too broad; extract and reorganize the high-signal parts most relevant to regbase direct-invoke work.

### Patterns Content

Keep and move:

- `regbase_operator_patterns.md`

Add curated pattern documents extracted from:

- reduction design notes
- elewise tiling notes
- broadcast and index-tracking notes
- kernel workflow references that describe reusable implementation patterns

### Pitfalls Content

This is an intentional expansion area.

It should be built mainly from:

- common traps
- symptom-to-cause debugging heuristics
- API misuse cases
- precision failure patterns
- regbase-vs-membase confusion patterns

The emphasis is on actionable failure modes rather than abstract explanation.

### Dev-Experience Content

This directory should absorb high-quality workflow and engineering-practice material:

- development playbooks
- design-to-implementation handoff experience
- precision debugging operational flow
- fusion-task operating rules
- review-and-fix habits

This material may be partially rewritten to remove tool- or team-specific drift while keeping the core engineering signal.

## Source Material Selection

Priority order for migration:

### Priority 1: API best practices

Source from current shared API references:

- `skills/ascendc-api-best-practices/references/api-datacopy.md`
- `skills/ascendc-api-best-practices/references/api-buffer.md`
- `skills/ascendc-api-best-practices/references/api-pipeline.md`
- `skills/ascendc-api-best-practices/references/api-arithmetic.md`
- `skills/ascendc-api-best-practices/references/api-reduce.md`
- `skills/ascendc-api-best-practices/references/api-reduce-pattern.md`
- `skills/ascendc-api-best-practices/references/api-precision.md`
- `skills/ascendc-api-best-practices/references/api-host-runtime.md`
- `skills/ascendc-api-best-practices/references/api-restrictions.md`
- `skills/ascendc-api-best-practices/references/api-repeat-limits.md`

### Priority 2: design and pattern sources

Source from current tiling and kernel workflow references:

- `skills/ascendc-tiling-design/references/reduction/*.md`
- `skills/ascendc-tiling-design/references/elewise/*.md`
- `skills/ascendc-tiling-design/references/broadcast/*.md`
- `skills/ascendc-tiling-design/references/index-tracking/*.md`
- `skills/ascendc-kernel-develop-workflow/references/coding-standards.md`
- `skills/ascendc-kernel-develop-workflow/references/api-semantic-verification.md`
- `skills/ascendc-kernel-develop-workflow/references/phase1-design.md`
- `skills/ascendc-kernel-develop-workflow/references/phase2-implementation.md`
- `skills/ascendc-kernel-develop-workflow/references/phase3-testing.md`

### Priority 3: pitfalls and debugging sources

Source from debug-focused references:

- `skills/ascendc-precision-debug/references/common-traps.md`
- `skills/ascendc-precision-debug/references/best-practices.md`
- `skills/ascendc-precision-debug/references/binary-search-debug.md`
- `skills/ascendc-precision-debug/references/diagnosis-workflow.md`
- `skills/ascendc-precision-debug/references/data-comparison.md`
- `skills/ascendc-precision-debug/references/case-studies.md`
- `skills/ascendc-precision-verify/references/precision_methodology.md`
- `skills/ascendc-precision-verify/references/debug_patterns.md`

### Priority 4: engineering practice sources

Source from broader practice guides:

- `docs/CANNBot算子生成工程实践.md`
- `skills/ascendc-task-focus/references/best-practices.md`
- `skills/ascendc-task-focus/references/workflow.md`

## Migration Rules

1. Do not rely on external links to the old source locations in the final skill library.
2. Prefer copying and rewriting into the new library.
3. Preserve existing regbase-specific signal even when reorganizing file locations.
4. If a source document is broad but high quality, split it into focused destination documents rather than carrying the entire file unchanged.
5. If a source document is already compact, high quality, and useful as a standalone piece, copying with localized editing is acceptable.

## Link Strategy

This library should preserve and expand local document graph connectivity.

Use:

- local relative markdown links
- Obsidian-style wikilinks where they improve internal navigation

When files are renamed or moved:

- update all incoming and outgoing links
- keep names stable enough for agent retrieval
- prefer descriptive filenames over opaque source-derived names

## Index Strategy for Agentic RAG

The index system should support two access patterns:

1. Top-down entry through `references/index.md`
2. Direct entry into a first-level subtree through its local `index.md`

Each index should provide:

- one-sentence role of the subtree
- document list with short retrieval-oriented descriptions
- “when to read this” style grouping
- related-document wikilinks

The global index should additionally include:

- retrieval hints by problem type
- retrieval hints by workflow phase
- retrieval hints for membase compatibility checks without pretending this skill owns detailed membase truth

## Compatibility Boundary

`ascend950 / regbase` remains the main target of this skill.

`ascend910b / membase` remains a compatibility context, but:

- this skill should not pretend to be the primary detailed membase source of truth
- compatibility notes may still exist where they help avoid regbase-vs-membase mistakes
- those notes should point to shared skill-owned resources rather than team-owned workflow docs

## Testing Impact

This change likely requires expanding current skill content validation and link validation expectations only through existing generic tests.

At minimum, implementation should keep green:

- `bash tests/unit/skills/test-structure.sh`
- `bash tests/unit/skills/test-content.sh`
- `bash tests/unit/teams/test-ops-direct-invoke-regbase.sh`

And should leave no broken links under the expanded skill tree.

## Non-Goals

- building a separate regbase team again
- changing the current regbase workflow routing model
- duplicating every Ascend C document in the repository
- turning the regbase skill into a complete membase knowledge base

## Recommendation

Implement as a deep curated library:

- create the full expanded directory structure
- migrate and rewrite high-quality master content into skill-owned documents
- add one global index and one index per first-level subtree
- preserve and improve internal wikilink relationships

This provides the strongest standalone knowledge base for agentic RAG while staying consistent with the current inline regbase branch architecture.
