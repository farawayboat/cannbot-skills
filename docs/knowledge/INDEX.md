# Knowledge Base

Obsidian vault for Ascend C operator development knowledge.

## Structure

- **[[MOC]]** — Map of Content (start here)
- **notes/** — Atomic notes, one knowledge point per file (edit here)
  - `api/` — API declarations with SDK verification
  - `pitfalls/` — Known issues with real cases
  - `hardware/` — Hardware specs with source citations
- **compiled/** — Auto-generated merged files (AI reads here, do not edit)
- **draft/** — Unverified reference material

## How It Works

1. Edit/add notes in `notes/` with `verified: true` frontmatter
2. On `git commit`, a pre-commit hook auto-runs `compile_knowledge.py`
3. `compiled/` is regenerated from all verified notes
4. AI agents read `compiled/` files

## Tools

- `scripts/fusion_ops/compile_knowledge.py` — Compile notes → merged files
- `scripts/fusion_ops/verify_whitelist.py` — Validate API whitelist against SDK
- `scripts/fusion_ops/classify_knowledge.py` — Classify and triage files
- `scripts/fusion_ops/install_hooks.sh` — Install git pre-commit hook

## Verification Standards

See [[VERIFICATION]] for what qualifies as "verified" knowledge.
