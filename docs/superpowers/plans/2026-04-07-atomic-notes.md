# Atomic Notes Knowledge Base Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restructure the verified/ knowledge base into atomic notes (one file per knowledge point) with wikilinks, plus a compile script that auto-generates AI-consumable merged files, triggered by a git pre-commit hook.

**Architecture:** A one-time split script breaks 5 verified/ files into ~500 atomic notes in notes/. A compile script reads notes with `verified: true` frontmatter, groups by type+platform, and merges into compiled/ files. A git pre-commit hook auto-runs the compile on every commit that touches notes/.

**Tech Stack:** Python 3.8+ (PyYAML for frontmatter parsing), Bash (git hooks), Markdown

**Spec:** `docs/superpowers/specs/2026-04-07-atomic-notes-design.md`

---

## File Structure

### New Files

| File | Responsibility |
|------|---------------|
| `scripts/fusion_ops/compile_knowledge.py` | Merge notes/ into compiled/ files |
| `scripts/fusion_ops/split_to_atomic.py` | One-time migration: verified/ → notes/ |
| `scripts/fusion_ops/install_hooks.sh` | Install git pre-commit hook |
| `docs/knowledge/notes/MOC.md` | Map of Content index |
| `docs/knowledge/notes/api/950-regbase/*.md` | 228 API atomic notes |
| `docs/knowledge/notes/api/910b-membase/*.md` | 179 API atomic notes |
| `docs/knowledge/notes/pitfalls/common/*.md` | 20 common pitfall notes |
| `docs/knowledge/notes/pitfalls/950-regbase/*.md` | 6 regbase-specific pitfall notes |
| `docs/knowledge/notes/pitfalls/910b-membase/*.md` | 9 membase-specific pitfall notes |
| `docs/knowledge/notes/hardware/950/*.md` | ~25 ascend950 hardware notes |
| `docs/knowledge/notes/hardware/910b/*.md` | ~25 ascend910b hardware notes |
| `docs/knowledge/notes/hardware/common/*.md` | ~5 common hardware notes |
| `docs/knowledge/compiled/*.md` | 8 auto-generated merged files |

### Deleted Files

| File | Reason |
|------|--------|
| `docs/knowledge/verified/*.md` | Replaced by notes/ + compiled/ |

### Modified Files

| File | Change |
|------|--------|
| `docs/knowledge/INDEX.md` | Update to point to notes/MOC.md |
| `docs/knowledge/VERIFICATION.md` | Move from verified/ to root (already at root) |

---

## Task Dependency Graph

```
Task 1 (compile_knowledge.py) ──► Task 3 (split_to_atomic.py, uses compile to verify)
Task 2 (install_hooks.sh)     ──► Task 5 (install hook)
Task 3 ──► Task 4 (run split + compile + verify) ──► Task 5 (delete verified/, install hook, update INDEX)
Task 5 ──► Task 6 (final verification)
```

---

### Task 1: Write compile_knowledge.py

**Files:**
- Create: `scripts/fusion_ops/compile_knowledge.py`

- [ ] **Step 1: Write the script**

```python
#!/usr/bin/env python3
"""Compile atomic notes into merged AI-consumable files.

Reads docs/knowledge/notes/**/*.md, filters by verified: true frontmatter,
groups by (type, platform), and writes merged files to docs/knowledge/compiled/.

Usage:
    python scripts/fusion_ops/compile_knowledge.py
    python scripts/fusion_ops/compile_knowledge.py --notes-dir docs/knowledge/notes --output-dir docs/knowledge/compiled
    python scripts/fusion_ops/compile_knowledge.py --dry-run
"""

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path


def parse_frontmatter(content: str) -> tuple[dict, str]:
    """Parse YAML frontmatter from markdown content.

    Returns (frontmatter_dict, body_without_frontmatter).
    Uses simple regex parsing to avoid PyYAML dependency.
    """
    if not content.startswith("---"):
        return {}, content

    end = content.find("\n---\n", 3)
    if end == -1:
        return {}, content

    fm_text = content[3:end].strip()
    body = content[end + 5:]

    fm = {}
    for line in fm_text.split("\n"):
        line = line.strip()
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if value.lower() == "true":
            value = True
        elif value.lower() == "false":
            value = False
        fm[key] = value

    return fm, body


def strip_related_section(body: str) -> str:
    """Remove ## 相关 section and everything after it."""
    pattern = r"\n## 相关\b.*"
    return re.split(pattern, body, maxsplit=1)[0].rstrip()


def get_output_filename(note_type: str, platform: str) -> str:
    """Map (type, platform) to output filename."""
    suffix = platform.replace("-", "_")
    if note_type == "api":
        return f"api_whitelist_{suffix}.md"
    elif note_type == "pitfall":
        return f"pitfalls_{suffix}.md"
    elif note_type == "hardware":
        return f"hardware_{suffix}.md"
    else:
        return f"{note_type}_{suffix}.md"


def compile_notes(notes_dir: Path, output_dir: Path, dry_run: bool = False) -> dict:
    """Compile all verified notes into merged files."""
    groups: dict[str, list[tuple[Path, str]]] = {}
    skipped = 0
    total = 0

    for md_file in sorted(notes_dir.rglob("*.md")):
        if md_file.name == "MOC.md":
            continue
        # Skip index files
        if md_file.name.startswith("_"):
            continue

        total += 1
        content = md_file.read_text(errors="ignore")
        fm, body = parse_frontmatter(content)

        if not fm.get("verified"):
            skipped += 1
            continue

        note_type = fm.get("type", "unknown")
        platform = fm.get("platform", "unknown")
        outfile = get_output_filename(note_type, platform)

        clean_body = strip_related_section(body).strip()
        if clean_body:
            groups.setdefault(outfile, []).append((md_file, clean_body))

    # Write output files
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    written = {}
    for outfile, entries in sorted(groups.items()):
        out_path = output_dir / outfile
        header = (
            f"<!-- Auto-generated by compile_knowledge.py from notes/. Do not edit manually. -->\n"
            f"<!-- Generated: {timestamp} | Notes: {len(entries)} -->\n\n"
        )
        body_parts = []
        for _, body in entries:
            body_parts.append(body)

        full_content = header + "\n\n---\n\n".join(body_parts) + "\n"

        if dry_run:
            print(f"  [dry-run] {outfile}: {len(entries)} notes")
        else:
            out_path.write_text(full_content)

        written[outfile] = len(entries)

    # Clean up compiled files that no longer have source notes
    if not dry_run:
        for existing in output_dir.glob("*.md"):
            if existing.name not in groups:
                existing.unlink()
                print(f"  [removed] {existing.name} (no source notes)")

    return {
        "total_notes": total,
        "verified": total - skipped,
        "skipped": skipped,
        "files": written,
    }


def main():
    parser = argparse.ArgumentParser(description="Compile atomic notes into merged files")
    parser.add_argument("--notes-dir", default="docs/knowledge/notes",
                        help="Path to notes directory")
    parser.add_argument("--output-dir", default="docs/knowledge/compiled",
                        help="Path to compiled output directory")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show what would be generated without writing")
    args = parser.parse_args()

    notes_dir = Path(args.notes_dir)
    output_dir = Path(args.output_dir)

    if not notes_dir.exists():
        print(f"ERROR: {notes_dir} not found", file=sys.stderr)
        sys.exit(1)

    print(f"Compiling notes from {notes_dir} -> {output_dir}")
    stats = compile_notes(notes_dir, output_dir, args.dry_run)

    print(f"\nDone: {stats['verified']} verified / {stats['total_notes']} total notes")
    for fname, count in sorted(stats["files"].items()):
        print(f"  {fname}: {count} notes")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Verify syntax**

```bash
cd /mnt/workspace/code/opensource_skill
python -c "import ast; ast.parse(open('scripts/fusion_ops/compile_knowledge.py').read())"
```

Expected: no output (no syntax errors).

- [ ] **Step 3: Commit**

```bash
git add scripts/fusion_ops/compile_knowledge.py
git commit -m "feat: add compile_knowledge.py for atomic notes → compiled merging"
```

---

### Task 2: Write install_hooks.sh

**Files:**
- Create: `scripts/fusion_ops/install_hooks.sh`

- [ ] **Step 1: Write the script**

```bash
#!/bin/bash
# Install git pre-commit hook for auto-compiling knowledge notes.
#
# Usage: bash scripts/fusion_ops/install_hooks.sh

set -e

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HOOK_FILE="$REPO_ROOT/.git/hooks/pre-commit"
MARKER="# --- knowledge-compile-hook ---"

# Check we're in a git repo
if [ ! -d "$REPO_ROOT/.git" ]; then
    echo "ERROR: Not a git repository: $REPO_ROOT"
    exit 1
fi

# Check if already installed
if [ -f "$HOOK_FILE" ] && grep -q "$MARKER" "$HOOK_FILE"; then
    echo "Hook already installed in $HOOK_FILE"
    exit 0
fi

# Create hooks dir if needed
mkdir -p "$REPO_ROOT/.git/hooks"

# Append to existing or create new
if [ -f "$HOOK_FILE" ]; then
    echo "" >> "$HOOK_FILE"
else
    echo "#!/bin/bash" > "$HOOK_FILE"
fi

cat >> "$HOOK_FILE" << 'HOOKEOF'

# --- knowledge-compile-hook ---
# Auto-compile knowledge notes when notes/ changes
if git diff --cached --name-only | grep -q "docs/knowledge/notes/"; then
    echo "Knowledge notes changed, recompiling..."
    python scripts/fusion_ops/compile_knowledge.py 2>&1 | tail -5
    git add docs/knowledge/compiled/
fi
# --- end knowledge-compile-hook ---
HOOKEOF

chmod +x "$HOOK_FILE"
echo "Installed knowledge compile hook to $HOOK_FILE"
```

- [ ] **Step 2: Make executable and verify syntax**

```bash
cd /mnt/workspace/code/opensource_skill
chmod +x scripts/fusion_ops/install_hooks.sh
bash -n scripts/fusion_ops/install_hooks.sh
```

Expected: no output (no syntax errors).

- [ ] **Step 3: Commit**

```bash
git add scripts/fusion_ops/install_hooks.sh
git commit -m "feat: add install_hooks.sh for knowledge auto-compile"
```

---

### Task 3: Write split_to_atomic.py

**Files:**
- Create: `scripts/fusion_ops/split_to_atomic.py`

- [ ] **Step 1: Write the script**

This is the largest piece. The script reads the 4 verified/ content files and splits each into atomic notes.

```python
#!/usr/bin/env python3
"""One-time migration: split verified/ files into atomic notes.

Reads docs/knowledge/verified/*.md and creates individual note files
in docs/knowledge/notes/ with frontmatter and wikilinks.

Usage:
    python scripts/fusion_ops/split_to_atomic.py
    python scripts/fusion_ops/split_to_atomic.py --verified-dir docs/knowledge/verified --notes-dir docs/knowledge/notes
    python scripts/fusion_ops/split_to_atomic.py --dry-run
"""

import argparse
import re
import sys
from pathlib import Path


def slugify(text: str) -> str:
    """Convert text to filesystem-safe slug."""
    # Remove special chars, keep alphanumeric, hyphens, underscores
    slug = re.sub(r"[^\w\s-]", "", text)
    slug = re.sub(r"[\s_]+", "-", slug).strip("-")
    return slug[:80]  # cap length


def split_api_whitelist(filepath: Path, platform: str, notes_dir: Path, dry_run: bool) -> int:
    """Split api_whitelist file into one note per API."""
    content = filepath.read_text(errors="ignore")
    count = 0
    current_section = ""

    # Collect all API names for cross-referencing
    all_apis = set(re.findall(r"^### (\w+)", content, re.MULTILINE))

    for match in re.finditer(
        r"^### (\w+)\n((?:- \*\*.+\n)+)",
        content,
        re.MULTILINE,
    ):
        api_name = match.group(1)
        body_lines = match.group(2).strip()

        # Extract sdk_source from body
        sdk_match = re.search(r"`([^`]+)`", body_lines.split("\n")[0])
        sdk_source = sdk_match.group(1) if sdk_match else "unknown"

        # Build note content
        note = f"""---
type: api
platform: {platform}
verified: true
sdk_source: "{sdk_source}"
verified_date: "2026-04-07"
tags: [api, verified]
---

# {api_name}

{body_lines}
"""
        out_dir = notes_dir / "api" / platform
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{api_name}.md"

        if dry_run:
            count += 1
            continue

        out_path.write_text(note)
        count += 1

    return count


def split_pitfalls(filepath: Path, notes_dir: Path, dry_run: bool) -> int:
    """Split pitfalls.md into one note per pitfall."""
    content = filepath.read_text(errors="ignore")
    count = 0

    # Split on ## PNNN: pattern
    entries = re.split(r"\n(?=## P\d{3}:)", content)

    for entry in entries:
        match = re.match(r"## (P\d{3}): (.+)\n", entry)
        if not match:
            continue

        pid = match.group(1)
        title = match.group(2).strip()
        body = entry[match.end():].strip()

        # Determine platform from **平台** field
        platform_match = re.search(r"\*\*平台\*\*:\s*(.+)", body)
        platform_text = platform_match.group(1).strip() if platform_match else ""

        if "通用" in platform_text or ("950" in platform_text and "910b" in platform_text):
            platform_dir = "common"
            platform_fm = "common"
        elif "910b" in platform_text or "membase" in platform_text:
            platform_dir = "910b-membase"
            platform_fm = "910b-membase"
        elif "950" in platform_text or "regbase" in platform_text:
            platform_dir = "950-regbase"
            platform_fm = "950-regbase"
        else:
            platform_dir = "common"
            platform_fm = "common"

        slug = slugify(f"{pid}-{title}")
        note = f"""---
type: pitfall
platform: {platform_fm}
verified: true
tags: [pitfall, verified]
---

# {pid}: {title}

{body}
"""
        out_dir = notes_dir / "pitfalls" / platform_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{slug}.md"

        if dry_run:
            count += 1
            continue

        out_path.write_text(note)
        count += 1

    return count


def split_hardware(filepath: Path, notes_dir: Path, dry_run: bool) -> int:
    """Split hardware_spec.md into one note per subsection."""
    content = filepath.read_text(errors="ignore")
    count = 0

    # Split by ## heading (top-level platform sections)
    sections = re.split(r"\n(?=## )", content)

    for section in sections:
        heading_match = re.match(r"## (.+)\n", section)
        if not heading_match:
            continue

        heading = heading_match.group(1).strip()
        section_body = section[heading_match.end():]

        # Determine platform directory
        if "950" in heading.lower():
            platform_dir = "950"
            platform_fm = "950"
        elif "910b" in heading.lower():
            platform_dir = "910b"
            platform_fm = "910b"
        else:
            platform_dir = "common"
            platform_fm = "common"

        # Split by ### subsections within this platform
        subsections = re.split(r"\n(?=### )", section_body)

        for sub in subsections:
            sub_match = re.match(r"### (.+)\n", sub)
            if sub_match:
                sub_title = sub_match.group(1).strip()
                sub_body = sub[sub_match.end():].strip()
            else:
                # No ### heading — this is the intro or bullet list directly under ##
                sub_body = sub.strip()
                if not sub_body:
                    continue
                sub_title = heading
                # Skip if body is just whitespace or separator
                if sub_body.strip() in ("", "---"):
                    continue

            slug = slugify(f"{platform_dir}-{sub_title}")
            note = f"""---
type: hardware
platform: "{platform_fm}"
verified: true
source: "SDK / CANN docs"
tags: [hardware, verified]
---

# {sub_title}

{sub_body}
"""
            out_dir = notes_dir / "hardware" / platform_dir
            out_dir.mkdir(parents=True, exist_ok=True)
            out_path = out_dir / f"{slug}.md"

            if dry_run:
                count += 1
                continue

            out_path.write_text(note)
            count += 1

    return count


def generate_moc(notes_dir: Path, dry_run: bool):
    """Generate Map of Content index file."""
    moc = """---
type: index
tags: [moc]
---

# Knowledge Base — Map of Content

## API

### ascend950 regbase
"""
    # List API files
    api_950 = sorted((notes_dir / "api" / "950-regbase").glob("*.md")) if (notes_dir / "api" / "950-regbase").exists() else []
    for f in api_950:
        name = f.stem
        moc += f"- [[{name}]]\n"

    moc += "\n### ascend910b membase\n"
    api_910b = sorted((notes_dir / "api" / "910b-membase").glob("*.md")) if (notes_dir / "api" / "910b-membase").exists() else []
    for f in api_910b:
        name = f.stem
        moc += f"- [[{name}]]\n"

    moc += "\n## Pitfalls\n\n"
    for subdir in ["common", "950-regbase", "910b-membase"]:
        pit_dir = notes_dir / "pitfalls" / subdir
        if pit_dir.exists():
            pits = sorted(pit_dir.glob("*.md"))
            if pits:
                moc += f"### {subdir}\n"
                for f in pits:
                    moc += f"- [[{f.stem}]]\n"
                moc += "\n"

    moc += "## Hardware\n\n"
    for subdir in ["950", "910b", "common"]:
        hw_dir = notes_dir / "hardware" / subdir
        if hw_dir.exists():
            hws = sorted(hw_dir.glob("*.md"))
            if hws:
                moc += f"### {subdir}\n"
                for f in hws:
                    moc += f"- [[{f.stem}]]\n"
                moc += "\n"

    if not dry_run:
        (notes_dir / "MOC.md").write_text(moc)


def main():
    parser = argparse.ArgumentParser(description="Split verified/ into atomic notes")
    parser.add_argument("--verified-dir", default="docs/knowledge/verified",
                        help="Path to verified directory")
    parser.add_argument("--notes-dir", default="docs/knowledge/notes",
                        help="Path to notes output directory")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show counts without writing files")
    args = parser.parse_args()

    verified_dir = Path(args.verified_dir)
    notes_dir = Path(args.notes_dir)

    if not verified_dir.exists():
        print(f"ERROR: {verified_dir} not found", file=sys.stderr)
        sys.exit(1)

    print(f"Splitting {verified_dir} -> {notes_dir}")

    total = 0

    # Split API whitelists
    for platform, filename in [
        ("950-regbase", "api_whitelist_950_regbase.md"),
        ("910b-membase", "api_whitelist_910b_membase.md"),
    ]:
        filepath = verified_dir / filename
        if filepath.exists():
            n = split_api_whitelist(filepath, platform, notes_dir, args.dry_run)
            print(f"  {filename}: {n} API notes")
            total += n

    # Split pitfalls
    pitfalls_file = verified_dir / "pitfalls.md"
    if pitfalls_file.exists():
        n = split_pitfalls(pitfalls_file, notes_dir, args.dry_run)
        print(f"  pitfalls.md: {n} pitfall notes")
        total += n

    # Split hardware
    hw_file = verified_dir / "hardware_spec.md"
    if hw_file.exists():
        n = split_hardware(hw_file, notes_dir, args.dry_run)
        print(f"  hardware_spec.md: {n} hardware notes")
        total += n

    # Generate MOC
    if not args.dry_run:
        generate_moc(notes_dir, args.dry_run)
        print("  Generated MOC.md")

    print(f"\nTotal: {total} atomic notes created")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Verify syntax**

```bash
cd /mnt/workspace/code/opensource_skill
python -c "import ast; ast.parse(open('scripts/fusion_ops/split_to_atomic.py').read())"
```

Expected: no output.

- [ ] **Step 3: Commit**

```bash
git add scripts/fusion_ops/split_to_atomic.py
git commit -m "feat: add split_to_atomic.py for one-time verified → notes migration"
```

---

### Task 4: Run migration — split, compile, verify

**Files:**
- Run: `scripts/fusion_ops/split_to_atomic.py`
- Run: `scripts/fusion_ops/compile_knowledge.py`
- Verify: compiled/ matches verified/ content

- [ ] **Step 1: Dry run split to check counts**

```bash
cd /mnt/workspace/code/opensource_skill
python scripts/fusion_ops/split_to_atomic.py --dry-run
```

Expected: ~228 + ~179 + ~35 + ~50 = ~490+ notes.

- [ ] **Step 2: Run split for real**

```bash
python scripts/fusion_ops/split_to_atomic.py
```

- [ ] **Step 3: Verify notes directory structure**

```bash
echo "=== api ===" && find docs/knowledge/notes/api -name "*.md" | wc -l
echo "=== pitfalls ===" && find docs/knowledge/notes/pitfalls -name "*.md" | wc -l
echo "=== hardware ===" && find docs/knowledge/notes/hardware -name "*.md" | wc -l
echo "=== MOC ===" && test -f docs/knowledge/notes/MOC.md && echo "exists"
```

- [ ] **Step 4: Run compile**

```bash
python scripts/fusion_ops/compile_knowledge.py
```

Expected: creates 8 files in docs/knowledge/compiled/.

- [ ] **Step 5: Verify compiled output**

```bash
ls -la docs/knowledge/compiled/
wc -l docs/knowledge/compiled/*.md
```

Check that compiled files are non-empty and cover all platform combinations.

- [ ] **Step 6: Spot-check a few atomic notes**

```bash
cat docs/knowledge/notes/api/950-regbase/Abs.md
cat docs/knowledge/notes/pitfalls/common/P001-*.md
cat docs/knowledge/notes/hardware/950/950-*.md | head -30
```

Verify frontmatter is well-formed and content is correct.

- [ ] **Step 7: Commit notes and compiled**

```bash
git add docs/knowledge/notes/ docs/knowledge/compiled/
git commit -m "feat: split verified knowledge into atomic notes + compiled output"
```

---

### Task 5: Delete verified/, install hook, update INDEX.md

**Files:**
- Delete: `docs/knowledge/verified/` (all files)
- Modify: `docs/knowledge/INDEX.md`
- Run: `scripts/fusion_ops/install_hooks.sh`

- [ ] **Step 1: Delete verified/ directory**

```bash
cd /mnt/workspace/code/opensource_skill
git rm -r docs/knowledge/verified/
```

- [ ] **Step 2: Update INDEX.md**

Replace contents of `docs/knowledge/INDEX.md` with:

```markdown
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
```

- [ ] **Step 3: Install git hook**

```bash
bash scripts/fusion_ops/install_hooks.sh
```

Expected: "Installed knowledge compile hook to .git/hooks/pre-commit"

- [ ] **Step 4: Test the hook works**

Make a trivial change to a note and commit:

```bash
# Add a blank line to one note
echo "" >> docs/knowledge/notes/api/950-regbase/Abs.md
git add docs/knowledge/notes/api/950-regbase/Abs.md
git commit -m "test: verify pre-commit hook compiles knowledge"
```

Expected: commit output includes "Knowledge notes changed, recompiling..." and compiled/ is auto-staged.

- [ ] **Step 5: Commit deletions and INDEX update**

```bash
git add docs/knowledge/INDEX.md
git add -A docs/knowledge/verified/
git commit -m "refactor: delete verified/, update INDEX.md, install compile hook"
```

---

### Task 6: Final verification

**Files:** None (read-only)

- [ ] **Step 1: Verify directory structure**

```bash
cd /mnt/workspace/code/opensource_skill
echo "=== root ===" && ls docs/knowledge/
echo "=== notes ===" && ls docs/knowledge/notes/
echo "=== compiled ===" && ls docs/knowledge/compiled/
echo "=== no verified ===" && ls docs/knowledge/verified/ 2>&1
```

Expected:
- root: compiled/, draft/, notes/, INDEX.md, VERIFICATION.md
- notes: api/, hardware/, pitfalls/, MOC.md
- compiled: 8 .md files
- verified: "No such file or directory"

- [ ] **Step 2: Verify compiled files are auto-generated headers**

```bash
head -2 docs/knowledge/compiled/api_whitelist_950_regbase.md
head -2 docs/knowledge/compiled/pitfalls_common.md
```

Expected: both start with `<!-- Auto-generated by compile_knowledge.py`

- [ ] **Step 3: Verify note count**

```bash
find docs/knowledge/notes -name "*.md" ! -name "MOC.md" | wc -l
```

Expected: ~490+ files.

- [ ] **Step 4: Verify round-trip — compile produces consistent output**

```bash
# Run compile twice, second run should produce identical output
python scripts/fusion_ops/compile_knowledge.py
md5sum docs/knowledge/compiled/*.md > /tmp/first.md5
python scripts/fusion_ops/compile_knowledge.py
md5sum docs/knowledge/compiled/*.md > /tmp/second.md5
diff /tmp/first.md5 /tmp/second.md5
```

Expected: no diff (idempotent, ignoring timestamp in header — timestamps will differ but content won't if we use the same notes).

Note: the timestamp in the auto-generated header will differ between runs. To verify content stability, compare just the note content portion, or accept that the md5 will differ only due to the timestamp line.

- [ ] **Step 5: Final commit if fixes needed**

```bash
git status
git diff --cached --quiet && git diff --quiet || (git add -A && git commit -m "fix: final atomic notes verification fixes")
```
