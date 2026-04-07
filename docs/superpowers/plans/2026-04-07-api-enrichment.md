# API Notes Enrichment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enrich 407 API atomic notes with function signatures (from SDK headers), parameter tables, usage docs (from CANN official docs for 910b), and inferred descriptions (for 950-regbase).

**Architecture:** A Python script extracts signatures from SDK headers and updates all notes. A second script extracts per-API doc sections from CANN docs into individual files. Then agents process notes in batches, adding descriptions, usage docs, and wikilinks. Finally, compile_knowledge.py regenerates compiled/ files.

**Tech Stack:** Python 3.8+, Bash, CANN SDK headers, CANN official docs (Markdown)

**Spec:** `docs/superpowers/specs/2026-04-07-api-enrichment-design.md`

---

## File Structure

### New Files

| File | Responsibility |
|------|---------------|
| `scripts/fusion_ops/enrich_signatures.py` | Extract signatures from SDK headers, update API notes |
| `scripts/fusion_ops/extract_cann_docs.py` | Split CANN doc files into per-API sections in a temp dir |

### Modified Files

| File | Change |
|------|--------|
| `docs/knowledge/notes/api/950-regbase/*.md` (228) | Add signatures, params, inferred descriptions |
| `docs/knowledge/notes/api/910b-membase/*.md` (179) | Add signatures, params, CANN docs, descriptions |
| `docs/knowledge/compiled/api_whitelist_*.md` (2) | Recompiled with enriched content |

---

## Task Dependency Graph

```
Task 1 (enrich_signatures.py) ──► Task 3 (run signatures)
Task 2 (extract_cann_docs.py) ──► Task 4 (run extract)
Task 3 + Task 4 ──► Task 5 (agent enrich 910b) ──► Task 7 (recompile)
Task 3 ──► Task 6 (agent enrich 950) ──► Task 7
```

---

### Task 1: Write enrich_signatures.py

**Files:**
- Create: `scripts/fusion_ops/enrich_signatures.py`

- [ ] **Step 1: Write the script**

```python
#!/usr/bin/env python3
"""Extract function signatures from SDK headers and update API atomic notes.

For each API note in notes/api/, finds the corresponding SDK header,
extracts all function overloads with their @brief/@param annotations,
and writes ## 签名 and ## 参数 sections into the note.

Usage:
    python scripts/fusion_ops/enrich_signatures.py
    python scripts/fusion_ops/enrich_signatures.py --notes-dir docs/knowledge/notes/api
    python scripts/fusion_ops/enrich_signatures.py --api ReduceSum  # single API
    python scripts/fusion_ops/enrich_signatures.py --dry-run
"""

import argparse
import re
import sys
from pathlib import Path


def parse_frontmatter(content: str) -> tuple[dict, str]:
    """Parse YAML frontmatter, return (dict, body)."""
    if not content.startswith("---"):
        return {}, content
    end = content.find("\n---\n", 3)
    if end == -1:
        return {}, content
    fm_text = content[3:end].strip()
    body = content[end + 5:]
    fm = {}
    for line in fm_text.split("\n"):
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        fm[key.strip()] = value.strip().strip('"').strip("'")
    return fm, body


def resolve_header_path(sdk_source: str, include_dir: Path) -> Path | None:
    """Resolve $INCLUDE_DIR/... to actual path."""
    rel = sdk_source.split("$INCLUDE_DIR/")[-1] if "$INCLUDE_DIR" in sdk_source else sdk_source
    # Strip line number
    rel = rel.split(":")[0]
    path = include_dir / rel
    return path if path.exists() else None


def extract_signatures_from_header(api_name: str, header_path: Path) -> dict:
    """Extract all overloads of api_name from a header file.

    Returns {
        'brief': str or None,
        'params': [{'name': str, 'direction': str, 'desc': str}],
        'signatures': [str],
    }
    """
    content = header_path.read_text(errors="ignore")
    lines = content.split("\n")

    result = {"brief": None, "params": [], "signatures": []}
    seen_params = set()

    i = 0
    while i < len(lines):
        line = lines[i]

        # Look for function declaration matching api_name
        # Pattern: void ApiName( or inline void ApiName(
        if re.search(rf"\b{re.escape(api_name)}\s*\(", line):
            # Check if this is a declaration (not a comment or string)
            stripped = line.lstrip()
            if stripped.startswith("//") or stripped.startswith("*"):
                i += 1
                continue

            # Collect full signature (may span multiple lines)
            sig_lines = [line.rstrip()]
            j = i + 1
            while j < len(lines) and ";" not in sig_lines[-1] and "{" not in sig_lines[-1]:
                sig_lines.append(lines[j].rstrip())
                j += 1

            sig = " ".join(l.strip() for l in sig_lines)
            # Clean up: remove __aicore__ inline, keep template + return + name + params
            sig = re.sub(r"__aicore__\s+", "", sig)
            sig = re.sub(r"\binline\b\s*", "", sig)
            sig = sig.split(";")[0].rstrip() + ";"
            sig = sig.strip()

            if sig and sig not in result["signatures"]:
                result["signatures"].append(sig)

            # Look backwards for comment block
            if not result["brief"]:
                k = i - 1
                comment_lines = []
                while k >= 0 and (lines[k].strip().startswith("*") or lines[k].strip().startswith("/*")):
                    comment_lines.insert(0, lines[k])
                    if "/*" in lines[k]:
                        break
                    k -= 1

                comment_text = "\n".join(comment_lines)

                # Extract @brief
                brief_match = re.search(r"@brief\s+(.+)", comment_text)
                if brief_match:
                    result["brief"] = brief_match.group(1).strip()

                # Extract @param
                for pm in re.finditer(r"@param\s+\[(\w+)\]\s+(\w+)\s+(.*)", comment_text):
                    pname = pm.group(2)
                    if pname not in seen_params:
                        seen_params.add(pname)
                        result["params"].append({
                            "name": pname,
                            "direction": pm.group(1),
                            "desc": pm.group(3).strip(),
                        })

            i = j if j > i else i + 1
        else:
            i += 1

    return result


def build_signature_section(sig_data: dict) -> str:
    """Build markdown ## 签名 and ## 参数 sections."""
    parts = []

    if sig_data["signatures"]:
        parts.append("## 签名\n")
        parts.append("```cpp")
        for i, sig in enumerate(sig_data["signatures"]):
            if i > 0:
                parts.append("")
                parts.append(f"// 重载 {i + 1}")
            parts.append(sig)
        parts.append("```")

    if sig_data["params"]:
        parts.append("\n## 参数\n")
        parts.append("| 参数 | 方向 | 说明 |")
        parts.append("|------|------|------|")
        for p in sig_data["params"]:
            parts.append(f"| {p['name']} | {p['direction']} | {p['desc']} |")

    return "\n".join(parts)


def update_note(note_path: Path, sig_data: dict, dry_run: bool) -> bool:
    """Update a note file with signature data. Returns True if updated."""
    content = note_path.read_text(errors="ignore")
    fm, body = parse_frontmatter(content)

    # Check if already enriched
    if "## 签名" in body:
        return False

    if not sig_data["signatures"]:
        return False

    # Build new sections
    sig_section = build_signature_section(sig_data)

    # Find insertion point: after # Title line, before ## 相关
    lines = body.split("\n")
    title_end = 0
    related_start = len(lines)

    for i, line in enumerate(lines):
        if line.startswith("# ") and title_end == 0:
            title_end = i + 1
        if line.startswith("## 相关"):
            related_start = i
            break

    # Find end of existing content (before ## 相关)
    existing_content = "\n".join(lines[title_end:related_start]).strip()
    related_content = "\n".join(lines[related_start:]).strip()

    # Build brief line
    brief_line = ""
    if sig_data["brief"]:
        brief_line = f"\n{sig_data['brief']}\n"

    # Reassemble
    new_body = "\n".join(lines[:title_end])
    if brief_line:
        new_body += brief_line
    new_body += "\n"
    if existing_content:
        new_body += existing_content + "\n\n"
    new_body += sig_section + "\n"
    if related_content:
        new_body += "\n" + related_content + "\n"

    # Rebuild with frontmatter
    fm_block = content[:content.find("\n---\n", 3) + 5]
    new_content = fm_block + new_body

    if not dry_run:
        note_path.write_text(new_content)
    return True


def main():
    parser = argparse.ArgumentParser(description="Enrich API notes with SDK signatures")
    parser.add_argument("--notes-dir", default="docs/knowledge/notes/api",
                        help="Path to API notes directory")
    parser.add_argument("--include-dir",
                        default="/home/developer/Ascend/cann-9.0.0/ascend-toolkit/latest/asc/include",
                        help="Path to CANN SDK include directory")
    parser.add_argument("--api", help="Enrich a single API by name")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    notes_dir = Path(args.notes_dir)
    include_dir = Path(args.include_dir)

    if not include_dir.exists():
        print(f"ERROR: {include_dir} not found", file=sys.stderr)
        sys.exit(1)

    updated = 0
    skipped = 0
    no_sig = 0
    total = 0

    for platform_dir in sorted(notes_dir.iterdir()):
        if not platform_dir.is_dir():
            continue
        for note_path in sorted(platform_dir.glob("*.md")):
            api_name = note_path.stem
            if api_name.startswith("_"):
                continue
            if args.api and api_name != args.api:
                continue

            total += 1
            content = note_path.read_text(errors="ignore")
            fm, _ = parse_frontmatter(content)
            sdk_source = fm.get("sdk_source", "")

            header_path = resolve_header_path(sdk_source, include_dir)
            if not header_path:
                # Try grep fallback
                import subprocess
                try:
                    result = subprocess.run(
                        ["grep", "-rl", f"\\b{api_name}\\b", str(include_dir)],
                        capture_output=True, text=True, timeout=10,
                    )
                    if result.stdout.strip():
                        header_path = Path(result.stdout.strip().split("\n")[0])
                except Exception:
                    pass

            if not header_path or not header_path.exists():
                no_sig += 1
                continue

            sig_data = extract_signatures_from_header(api_name, header_path)

            if update_note(note_path, sig_data, args.dry_run):
                updated += 1
                if not args.dry_run:
                    print(f"  ✓ {platform_dir.name}/{api_name} ({len(sig_data['signatures'])} overloads)")
            else:
                skipped += 1

    print(f"\nDone: {updated} updated, {skipped} skipped (already enriched), {no_sig} no signature found, {total} total")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Verify syntax**

```bash
cd /mnt/workspace/code/opensource_skill
python -c "import ast; ast.parse(open('scripts/fusion_ops/enrich_signatures.py').read())"
```

Expected: no output.

- [ ] **Step 3: Commit**

```bash
git add scripts/fusion_ops/enrich_signatures.py
git commit -m "feat: add enrich_signatures.py for extracting API signatures from SDK headers"
```

---

### Task 2: Write extract_cann_docs.py

**Files:**
- Create: `scripts/fusion_ops/extract_cann_docs.py`

- [ ] **Step 1: Write the script**

This script splits the large CANN doc files (41K + 46K lines) into per-API section files that agents can read individually.

```python
#!/usr/bin/env python3
"""Extract per-API doc sections from CANN official documentation.

Splits docs/ascendc_dev_guide/04_API参考/04_基础API.md and 05_高阶API.md
into individual files in output/cann_api_docs/{ApiName}.md.

Usage:
    python scripts/fusion_ops/extract_cann_docs.py
    python scripts/fusion_ops/extract_cann_docs.py --output-dir output/cann_api_docs
"""

import argparse
import re
import sys
from pathlib import Path


def extract_api_sections(doc_path: Path) -> dict[str, str]:
    """Extract ##### N.N.N.N ApiName sections from a CANN doc file.

    Returns {api_name: section_content}.
    """
    content = doc_path.read_text(errors="ignore")
    sections = {}

    # Split on ##### headings (API section markers)
    # Pattern: ##### 4.4.2.1.1 Exp
    parts = re.split(r"\n(?=##### \d[\d.]+\s+)", content)

    for part in parts:
        match = re.match(r"##### [\d.]+\s+(\S+)", part)
        if not match:
            continue

        api_name = match.group(1)
        # Clean up: remove parenthetical suffixes like "(ISASI)"
        clean_name = re.sub(r"\(.*?\)", "", api_name).strip()

        # Skip "更多样例" or other non-API sections
        if not re.match(r"[A-Z]", clean_name):
            continue

        sections[clean_name] = part.strip()

    return sections


def main():
    parser = argparse.ArgumentParser(description="Extract per-API CANN doc sections")
    parser.add_argument("--doc-dir", default="docs/ascendc_dev_guide/04_API参考",
                        help="Path to CANN API reference directory")
    parser.add_argument("--output-dir", default="output/cann_api_docs",
                        help="Output directory for per-API docs")
    args = parser.parse_args()

    doc_dir = Path(args.doc_dir)
    output_dir = Path(args.output_dir)

    doc_files = [
        doc_dir / "04_基础API.md",
        doc_dir / "05_高阶API.md",
    ]

    all_sections = {}
    for doc_file in doc_files:
        if not doc_file.exists():
            print(f"WARNING: {doc_file} not found, skipping", file=sys.stderr)
            continue
        sections = extract_api_sections(doc_file)
        print(f"  {doc_file.name}: {len(sections)} API sections extracted")
        # Later files override earlier (高阶API may have same names)
        all_sections.update(sections)

    output_dir.mkdir(parents=True, exist_ok=True)
    for api_name, content in sorted(all_sections.items()):
        out_path = output_dir / f"{api_name}.md"
        out_path.write_text(content)

    print(f"\nTotal: {len(all_sections)} API doc sections -> {output_dir}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Verify syntax**

```bash
cd /mnt/workspace/code/opensource_skill
python -c "import ast; ast.parse(open('scripts/fusion_ops/extract_cann_docs.py').read())"
```

- [ ] **Step 3: Commit**

```bash
git add scripts/fusion_ops/extract_cann_docs.py
git commit -m "feat: add extract_cann_docs.py for splitting CANN docs into per-API files"
```

---

### Task 3: Run enrich_signatures.py on all 407 notes

**Files:**
- Modify: `docs/knowledge/notes/api/**/*.md` (407 files)

- [ ] **Step 1: Run the script**

```bash
cd /mnt/workspace/code/opensource_skill
python scripts/fusion_ops/enrich_signatures.py
```

Expected: ~300+ notes updated with signatures (some may not match).

- [ ] **Step 2: Spot-check results**

```bash
cat docs/knowledge/notes/api/950-regbase/ReduceSum.md
cat docs/knowledge/notes/api/910b-membase/Add.md
```

Verify: each has `## 签名` with code block and `## 参数` with table.

- [ ] **Step 3: Commit**

```bash
git add docs/knowledge/notes/api/
git commit -m "feat: enrich API notes with SDK header signatures (batch)"
```

---

### Task 4: Run extract_cann_docs.py

**Files:**
- Create: `output/cann_api_docs/*.md` (~400 files, temp artifacts)

- [ ] **Step 1: Run the script**

```bash
cd /mnt/workspace/code/opensource_skill
python scripts/fusion_ops/extract_cann_docs.py
```

Expected: ~400 per-API doc files in output/cann_api_docs/.

- [ ] **Step 2: Verify output**

```bash
ls output/cann_api_docs/ | wc -l
cat output/cann_api_docs/ReduceSum.md | head -30
```

No commit — these are temp artifacts (output/ is gitignored).

---

### Task 5: Agent enriches 910b-membase notes (179 APIs)

**Files:**
- Modify: `docs/knowledge/notes/api/910b-membase/*.md` (179 files)

This is the largest task. An agent reads each note (now with signatures from Task 3) plus its matching CANN doc section (from Task 4), and adds: one-line description, usage docs, notes, and wikilinks.

- [ ] **Step 1: Dispatch agent with batch processing instructions**

The agent should:
1. List all files in `docs/knowledge/notes/api/910b-membase/`
2. For each API note:
   a. Read the note (has frontmatter + existing content + signatures)
   b. Check if `output/cann_api_docs/{ApiName}.md` exists
   c. If exists: read it, extract 功能说明, usage patterns, 注意事项
   d. Update the note: add one-line description after `# Title`, add `## 使用说明`, add `## 注意事项`
   e. If CANN doc not found: add `<!-- no CANN doc entry -->` comment, skip doc sections
   f. Add `## 相关` with wikilinks to related APIs (same category)
3. Process all 179 files
4. Commit: `git add docs/knowledge/notes/api/910b-membase/ && git commit -m "feat: enrich 910b API notes with CANN docs"`

Key rules for the agent:
- Preserve existing frontmatter exactly
- Preserve existing `## 签名` and `## 参数` sections exactly
- Add new sections AFTER existing content, BEFORE `## 相关`
- For `## 使用说明`: extract key usage patterns, computation method, code examples from CANN doc. Keep concise (5-15 lines). If the CANN doc section is very long, summarize the most important points.
- For `## 注意事项`: extract constraints, edge cases, product support. Keep concise (3-10 lines).
- For one-line description: first sentence of 功能说明 from CANN doc, placed right after `# ApiName`
- For `## 相关`: link to 2-5 related APIs that appear in the same CANN doc category

- [ ] **Step 2: Verify enrichment**

```bash
# Check a few notes
head -40 docs/knowledge/notes/api/910b-membase/ReduceSum.md
head -40 docs/knowledge/notes/api/910b-membase/DataCopy.md
head -40 docs/knowledge/notes/api/910b-membase/Sigmoid.md

# Check enrichment rate
enriched=$(grep -rl "## 使用说明" docs/knowledge/notes/api/910b-membase/ | wc -l)
total=$(ls docs/knowledge/notes/api/910b-membase/*.md | wc -l)
echo "$enriched / $total enriched"
```

---

### Task 6: Agent enriches 950-regbase notes (228 APIs)

**Files:**
- Modify: `docs/knowledge/notes/api/950-regbase/*.md` (228 files)

Simpler than Task 5 — no CANN docs, just inferred descriptions.

- [ ] **Step 1: Dispatch agent**

The agent should:
1. List all files in `docs/knowledge/notes/api/950-regbase/`
2. For each API note:
   a. Read the note (has frontmatter + signatures from Task 3)
   b. Based on the API name, signatures, and @brief annotation, write a one-line Chinese description
   c. Add `<!-- source: inferred -->` after the description
   d. Add `## 相关` with wikilinks to related APIs
3. Process all 228 files
4. Commit: `git add docs/knowledge/notes/api/950-regbase/ && git commit -m "feat: enrich 950 API notes with inferred descriptions"`

Key rules for the agent:
- Preserve existing frontmatter, `## 签名`, `## 参数` exactly
- One-line description after `# Title`, followed by `<!-- source: inferred -->`
- Description should be in Chinese, concise (10-30 chars), describing what the function does
- Examples: "对所有输入元素求和。", "逐元素取绝对值。", "数据搬运：GM ↔ UB。"
- No `## 使用说明` or `## 注意事项` (no source docs for regbase)
- `## 相关`: link to 2-3 related APIs based on category similarity

- [ ] **Step 2: Verify**

```bash
head -20 docs/knowledge/notes/api/950-regbase/ReduceSum.md
head -20 docs/knowledge/notes/api/950-regbase/Abs.md
grep -c "source: inferred" docs/knowledge/notes/api/950-regbase/*.md | tail -5
```

---

### Task 7: Recompile and final verification

**Files:**
- Modify: `docs/knowledge/compiled/api_whitelist_*.md` (2 files, auto-generated)

- [ ] **Step 1: Run compile**

```bash
cd /mnt/workspace/code/opensource_skill
python scripts/fusion_ops/compile_knowledge.py
```

- [ ] **Step 2: Check compiled file sizes grew**

```bash
wc -l docs/knowledge/compiled/api_whitelist_*.md
```

Expected: significantly larger than before (was 1611 + 1268 lines, should be 3x-5x bigger).

- [ ] **Step 3: Spot-check compiled content**

```bash
grep -A 20 "ReduceSum" docs/knowledge/compiled/api_whitelist_910b_membase.md | head -25
grep -A 15 "Abs" docs/knowledge/compiled/api_whitelist_950_regbase.md | head -20
```

Verify: signatures, params, descriptions are present in compiled output.

- [ ] **Step 4: Commit and push**

```bash
git add docs/knowledge/compiled/
git commit -m "feat: recompile API whitelists with enriched content"
git push origin master
```
