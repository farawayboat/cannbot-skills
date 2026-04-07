# Atomic Notes Knowledge Base Design Spec

**Date:** 2026-04-07
**Scope:** Restructure verified/ into atomic notes (notes/) + auto-compiled output (compiled/), with git hook automation
**Depends on:** 2026-04-07-knowledge-base-overhaul (completed)
**Out of scope:** Agent prompt changes, workflow changes, draft/ restructuring

---

## 1. Background

The previous overhaul created `verified/` with 5 large files (2363 lines total). While good for AI consumption, the files are hard to browse, maintain, and interlink. This redesign splits them into atomic notes (one knowledge point per file) with wikilinks, and adds a compile step to regenerate AI-consumable files automatically.

## 2. Directory Structure

```
docs/knowledge/
├── notes/                              ← Atomic notes (Obsidian editing target)
│   ├── api/
│   │   ├── 950-regbase/                ← 228 API notes
│   │   ├── 910b-membase/              ← 179 API notes
│   │   └── common/                     ← Cross-platform APIs (if any)
│   ├── pitfalls/
│   │   ├── 950-regbase/
│   │   ├── 910b-membase/
│   │   └── common/                     ← Platform-independent pitfalls
│   ├── hardware/
│   │   ├── 950/
│   │   ├── 910b/
│   │   └── common/                     ← General hardware concepts
│   └── MOC.md                          ← Map of Content index
│
├── compiled/                           ← Auto-generated (AI reads here)
│   ├── api_whitelist_950_regbase.md
│   ├── api_whitelist_910b_membase.md
│   ├── pitfalls_950_regbase.md
│   ├── pitfalls_910b_membase.md
│   ├── pitfalls_common.md
│   ├── hardware_950.md
│   ├── hardware_910b.md
│   └── hardware_common.md
│
├── draft/                              ← Unchanged from previous overhaul
├── VERIFICATION.md                     ← Moved from verified/ to root
└── INDEX.md                            ← Updated to point to notes/MOC.md
```

### Changes from previous structure

| Before | After |
|--------|-------|
| `verified/api_whitelist_950_regbase.md` | Split into `notes/api/950-regbase/*.md`, compiled to `compiled/api_whitelist_950_regbase.md` |
| `verified/api_whitelist_910b_membase.md` | Split into `notes/api/910b-membase/*.md`, compiled to `compiled/api_whitelist_910b_membase.md` |
| `verified/pitfalls.md` | Split into `notes/pitfalls/{950-regbase,910b-membase,common}/*.md`, compiled to `compiled/pitfalls_*.md` |
| `verified/hardware_spec.md` | Split into `notes/hardware/{950,910b,common}/*.md`, compiled to `compiled/hardware_*.md` |
| `verified/VERIFICATION.md` | Moved to `docs/knowledge/VERIFICATION.md` |
| `verified/` directory | Deleted |

## 3. Atomic Note Format

### 3.1 API Note

File: `notes/api/{platform}/{ApiName}.md`

```markdown
---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/path/to/file.h:123"
verified_date: 2026-04-07
tags: [api, verified]
---

# ApiName

Brief description.

- **声明**: `void ApiName(LocalTensor<T>& dst, ...)`
- **支持 dtype**: float16, float32

## 相关

- [[RelatedApi]] — why related
- [[P001-some-pitfall]] — relevant pitfall
```

### 3.2 Pitfall Note

File: `notes/pitfalls/{platform}/{PNNN-slug}.md`

```markdown
---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
---

# PNNN: One-line description

**症状**: What goes wrong
**原因**: Root cause
**修复**: How to fix

**case**: Concrete evidence (error message, operator name, commit)

## 相关

- [[ApiName]] — related API
- [[hardware-note]] — related hardware constraint
```

### 3.3 Hardware Note

File: `notes/hardware/{platform}/{slug}.md`

```markdown
---
type: hardware
platform: "950"
verified: true
source: "SDK platform.cpp"
tags: [hardware, verified]
---

# Title

- **Spec**: value
- **Details**: value

## 相关

- [[related-pitfall]]
- [[related-api]]
```

### 3.4 Frontmatter Fields

| Field | Required | Values | Used by compile.py |
|-------|----------|--------|--------------------|
| type | yes | api, pitfall, hardware | Determines output file grouping |
| platform | yes | 950-regbase, 910b-membase, common, 950, 910b | Determines output file suffix |
| verified | yes | true/false | Only `true` goes into compiled/ |
| sdk_source | api only | Header file path:line | Included in compiled output |
| source | hardware only | Source citation | Included in compiled output |
| verified_date | optional | YYYY-MM-DD | Informational |
| tags | optional | array | For Obsidian filtering |

## 4. Compile Script

### 4.1 compile_knowledge.py

```
Path: scripts/fusion_ops/compile_knowledge.py

Input: docs/knowledge/notes/**/*.md
Output: docs/knowledge/compiled/*.md

Algorithm:
1. Walk notes/ recursively, find all .md files (skip MOC.md)
2. Parse YAML frontmatter from each file
3. Filter: only verified: true
4. Group by (type, platform):
   - (api, 950-regbase) → compiled/api_whitelist_950_regbase.md
   - (api, 910b-membase) → compiled/api_whitelist_910b_membase.md
   - (pitfall, 950-regbase) → compiled/pitfalls_950_regbase.md
   - (pitfall, 910b-membase) → compiled/pitfalls_910b_membase.md
   - (pitfall, common) → compiled/pitfalls_common.md
   - (hardware, 950) → compiled/hardware_950.md
   - (hardware, 910b) → compiled/hardware_910b.md
   - (hardware, common) → compiled/hardware_common.md
5. For each group, concatenate note contents:
   - Strip frontmatter (--- block)
   - Strip "## 相关" section and everything after it (wikilinks not useful for AI)
   - Add "---" separator between notes
6. Prepend header to each compiled file:
   <!-- Auto-generated by compile_knowledge.py from notes/. Do not edit manually. -->
   <!-- Generated: {timestamp} | Notes: {count} -->
7. Print summary to stdout

CLI:
  python scripts/fusion_ops/compile_knowledge.py
  python scripts/fusion_ops/compile_knowledge.py --notes-dir docs/knowledge/notes --output-dir docs/knowledge/compiled
  python scripts/fusion_ops/compile_knowledge.py --dry-run  # show what would be generated
```

### 4.2 Platform mapping

| frontmatter platform | compiled file suffix |
|----------------------|---------------------|
| 950-regbase | 950_regbase |
| 910b-membase | 910b_membase |
| common | common |
| 950 | 950 |
| 910b | 910b |

### 4.3 Output file naming

Pattern: `compiled/{type}_{platform_suffix}.md`

Exception: `type: api` → `compiled/api_whitelist_{platform_suffix}.md` (keep existing naming convention)

## 5. Automation

### 5.1 Git pre-commit hook

```bash
# Installed via: scripts/fusion_ops/install_hooks.sh

# Only run if notes/ changed
if git diff --cached --name-only | grep -q "docs/knowledge/notes/"; then
    echo "Knowledge notes changed, recompiling..."
    python scripts/fusion_ops/compile_knowledge.py
    git add docs/knowledge/compiled/
fi
```

### 5.2 Hook installer

```
Path: scripts/fusion_ops/install_hooks.sh

What it does:
1. Check if .git/hooks/pre-commit exists
2. If exists, append knowledge compile block (with guard comment to avoid duplicates)
3. If not, create new pre-commit with the block
4. chmod +x
```

### 5.3 Claude Code hook (optional)

In `.claude/settings.json`, add a hook that triggers compile after any edit to `docs/knowledge/notes/**`:

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Edit|Write",
        "command": "bash -c 'if echo \"$TOOL_INPUT\" | grep -q \"docs/knowledge/notes\"; then python scripts/fusion_ops/compile_knowledge.py 2>/dev/null; fi'"
      }
    ]
  }
}
```

## 6. Migration from verified/ to notes/

### 6.1 Split script

A one-time migration script splits the current verified/ files into atomic notes:

```
Path: scripts/fusion_ops/split_to_atomic.py (one-time use, can delete after)

Input: docs/knowledge/verified/*.md
Output: docs/knowledge/notes/**/*.md

For api_whitelist files:
  - Parse each ### heading as one API
  - Create notes/api/{platform}/{ApiName}.md with frontmatter

For pitfalls.md:
  - Parse each ## PNNN heading as one pitfall
  - Determine platform from **平台** field
  - Create notes/pitfalls/{platform}/{PNNN-slug}.md

For hardware_spec.md:
  - Parse each bullet point or subsection as one hardware note
  - Determine platform from ## heading
  - Create notes/hardware/{platform}/{slug}.md
```

### 6.2 Wikilink generation

The split script also generates `## 相关` sections with wikilinks:
- Pitfall mentions an API name → add `[[ApiName]]` link
- Hardware note and pitfall share a keyword (e.g., "UB", "alignment") → add cross-link
- API notes link to pitfalls that mention them (reverse lookup from pitfall content)

This won't be perfect — it's a best-effort first pass. User refines links manually in Obsidian.

### 6.3 MOC.md generation

Generate a Map of Content from the file tree:

```markdown
# Knowledge Base — Map of Content

## API
- [[950-regbase API Index]]
- [[910b-membase API Index]]

## Pitfalls
- [[950-regbase Pitfalls Index]]
- [[910b-membase Pitfalls Index]]
- [[Common Pitfalls Index]]

## Hardware
- [[950 Hardware Index]]
- [[910b Hardware Index]]
```

Each "Index" is a note listing all notes in that subdirectory.

### 6.4 Migration steps

1. Run split_to_atomic.py → creates notes/
2. Run compile_knowledge.py → creates compiled/ (should match verified/ content)
3. Verify compiled/ matches verified/ (diff)
4. Delete verified/
5. Install git hook
6. Update INDEX.md
7. Commit

## 7. Deliverables

| Deliverable | Description |
|-------------|-------------|
| `docs/knowledge/notes/` | ~500 atomic note files with frontmatter and wikilinks |
| `docs/knowledge/compiled/` | 8 auto-generated AI-consumable files |
| `docs/knowledge/notes/MOC.md` | Map of Content index page |
| `scripts/fusion_ops/compile_knowledge.py` | Notes → compiled compiler |
| `scripts/fusion_ops/split_to_atomic.py` | One-time verified → notes migration |
| `scripts/fusion_ops/install_hooks.sh` | Git pre-commit hook installer |
| Updated `INDEX.md` | Points to new structure |
| Updated `VERIFICATION.md` | Moved to root, updated paths |
