# Knowledge Base Overhaul Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Clean, reorganize, and verify the knowledge base — split into verified/ (AI-consumable, evidence-backed) and draft/ (Obsidian-managed, unverified), with automated verification tooling.

**Architecture:** Two scripts (verify_whitelist.py, classify_knowledge.py) analyze the existing 62 knowledge files against CANN SDK headers and official docs. Results drive a migration: verified content goes to 3-5 curated files in verified/, everything else to draft/. Obsidian manages the draft→verified lifecycle.

**Tech Stack:** Python 3.8+, Markdown, CANN SDK headers at `$ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include/` (727 .h files)

**Spec:** `docs/superpowers/specs/2026-04-07-knowledge-base-overhaul-design.md`

---

## File Structure

### New Files

| File | Responsibility |
|------|---------------|
| `scripts/fusion_ops/verify_whitelist.py` | Parse api_whitelist md, grep SDK headers, output verification report |
| `scripts/fusion_ops/classify_knowledge.py` | Classify all 62 knowledge files by source type and verifiability |
| `docs/knowledge/verified/VERIFICATION.md` | Verification standards document |
| `docs/knowledge/verified/api_whitelist_950_regbase.md` | Verified API whitelist for ascend950 regbase |
| `docs/knowledge/verified/api_whitelist_910b_membase.md` | Verified API whitelist for ascend910b membase |
| `docs/knowledge/verified/pitfalls.md` | Pitfalls with real cases only |
| `docs/knowledge/verified/hardware_spec.md` | Hardware constraints with source citations |
| `docs/knowledge/INDEX.md` | Obsidian vault homepage |

### Modified Files

| File | Change |
|------|--------|
| `.gitignore` | Add `.obsidian/` |

### Moved Files

| From | To |
|------|-----|
| `docs/knowledge/950/**` | `docs/knowledge/draft/950/**` |
| `docs/knowledge/910b/**` | `docs/knowledge/draft/910b/**` |
| `docs/knowledge/common/**` | `docs/knowledge/draft/common/**` |
| `docs/knowledge/operator_cards/**` | `docs/knowledge/draft/operator_cards/**` |

---

## Task Dependency Graph

```
Task 1 (verify_whitelist.py) ──► Task 3 (run verify) ──► Task 5 (build verified/api_whitelist)
Task 2 (classify_knowledge.py) ──► Task 4 (run classify) ──► Task 6 (migrate to draft/)
                                                             Task 7 (build verified/pitfalls + hardware_spec)
Task 5, 6, 7 ──► Task 8 (VERIFICATION.md + INDEX.md + .gitignore)
Task 8 ──► Task 9 (final verification)
```

---

### Task 1: Write verify_whitelist.py

**Files:**
- Create: `scripts/fusion_ops/verify_whitelist.py`

- [ ] **Step 1: Write the script**

```python
#!/usr/bin/env python3
"""Verify api_whitelist.md entries against CANN SDK header files.

Usage:
    python scripts/fusion_ops/verify_whitelist.py \
        --whitelist docs/knowledge/910b/api_whitelist.md \
        --include-dir $ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include

    # JSON output:
    python scripts/fusion_ops/verify_whitelist.py \
        --whitelist docs/knowledge/950/regbase/api_whitelist.md \
        --include-dir $ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include \
        --format json
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


def extract_api_names(whitelist_path: str) -> list[dict]:
    """Extract API names from backtick-quoted identifiers in the whitelist md.

    Returns list of {name, section, line_number}.
    """
    apis = []
    current_section = ""
    with open(whitelist_path) as f:
        for i, line in enumerate(f, 1):
            if line.startswith("## "):
                current_section = line.strip("# \n")
            # Match backtick-quoted API names in list items or standalone
            # Pattern: `ApiName` at start of a list line, or comma-separated `Api1`, `Api2`
            for match in re.finditer(r"`([A-Z][A-Za-z0-9_]+)`", line):
                name = match.group(1)
                # Skip known non-API identifiers
                if name in (
                    "LocalTensor", "GlobalTensor", "TPipe", "TQue", "TBuf",
                    "MaskMergeMode", "QuePosition", "TilingData", "TilingKey",
                    "OpDag", "ElewiseBaseTiling", "VECIN", "VECOUT",
                    "GM_ADDR", "AscendC",
                ):
                    continue
                apis.append({
                    "name": name,
                    "section": current_section,
                    "line": i,
                })
    # Deduplicate by name, keep first occurrence
    seen = set()
    unique = []
    for api in apis:
        if api["name"] not in seen:
            seen.add(api["name"])
            unique.append(api)
    return unique


def grep_header(api_name: str, include_dir: str) -> dict | None:
    """Search for API declaration in SDK headers using grep.

    Returns {file, line_number, declaration} or None.
    """
    # Search patterns: function declarations, template functions, macros
    patterns = [
        rf"\b{re.escape(api_name)}\s*\(",        # function call/decl
        rf"\b{re.escape(api_name)}\b",            # any mention
    ]
    for pattern in patterns:
        try:
            result = subprocess.run(
                ["grep", "-rn", "-E", pattern, include_dir],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0 and result.stdout.strip():
                # Take first meaningful match (skip comments)
                for match_line in result.stdout.strip().split("\n"):
                    if "//" not in match_line.split(":")[0]:  # skip if only in comments
                        parts = match_line.split(":", 2)
                        if len(parts) >= 3:
                            return {
                                "file": parts[0].replace(include_dir, "$INCLUDE_DIR"),
                                "line_number": parts[1],
                                "declaration": parts[2].strip()[:200],
                            }
        except subprocess.TimeoutExpired:
            continue
    return None


def verify(whitelist_path: str, include_dir: str) -> dict:
    """Run verification, return results dict."""
    apis = extract_api_names(whitelist_path)
    results = {"confirmed": [], "not_found": [], "total": len(apis)}

    for api in apis:
        match = grep_header(api["name"], include_dir)
        entry = {**api}
        if match:
            entry["sdk_source"] = f"{match['file']}:{match['line_number']}"
            entry["declaration"] = match["declaration"]
            results["confirmed"].append(entry)
        else:
            results["not_found"].append(entry)

    results["confirmed_count"] = len(results["confirmed"])
    results["not_found_count"] = len(results["not_found"])
    results["confirmed_rate"] = (
        f"{len(results['confirmed']) / len(apis) * 100:.1f}%"
        if apis else "N/A"
    )
    return results


def print_report(results: dict, fmt: str):
    """Print results in text or json format."""
    if fmt == "json":
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return

    print(f"\n{'='*60}")
    print(f"API Whitelist Verification Report")
    print(f"{'='*60}")
    print(f"Total APIs: {results['total']}")
    print(f"Confirmed:  {results['confirmed_count']} ({results['confirmed_rate']})")
    print(f"Not Found:  {results['not_found_count']}")
    print()

    if results["not_found"]:
        print("--- NOT FOUND ---")
        for api in results["not_found"]:
            print(f"  [{api['section']}] {api['name']} (line {api['line']})")
        print()

    if results["confirmed"]:
        print("--- CONFIRMED (first 10) ---")
        for api in results["confirmed"][:10]:
            print(f"  {api['name']}: {api['sdk_source']}")
        if len(results["confirmed"]) > 10:
            print(f"  ... and {len(results['confirmed']) - 10} more")


def main():
    parser = argparse.ArgumentParser(description="Verify api_whitelist.md against SDK headers")
    parser.add_argument("--whitelist", required=True, help="Path to api_whitelist.md")
    parser.add_argument("--include-dir", required=True, help="Path to CANN SDK include directory")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args()

    if not Path(args.whitelist).exists():
        print(f"ERROR: {args.whitelist} not found", file=sys.stderr)
        sys.exit(1)
    if not Path(args.include_dir).exists():
        print(f"ERROR: {args.include_dir} not found", file=sys.stderr)
        sys.exit(1)

    results = verify(args.whitelist, args.include_dir)
    print_report(results, args.format)

    # Exit code: 0 if all confirmed, 1 if any not found
    sys.exit(0 if results["not_found_count"] == 0 else 1)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Verify syntax**

```bash
cd /mnt/workspace/code/opensource_skill
python -c "import ast; ast.parse(open('scripts/fusion_ops/verify_whitelist.py').read())"
```

Expected: no output (no syntax errors).

- [ ] **Step 3: Commit**

```bash
git add scripts/fusion_ops/verify_whitelist.py
git commit -m "feat: add verify_whitelist.py for API whitelist validation against SDK headers"
```

---

### Task 2: Write classify_knowledge.py

**Files:**
- Create: `scripts/fusion_ops/classify_knowledge.py`

- [ ] **Step 1: Write the script**

```python
#!/usr/bin/env python3
"""Classify knowledge files by source type and verifiability.

Usage:
    python scripts/fusion_ops/classify_knowledge.py \
        --knowledge-dir docs/knowledge/ \
        --include-dir $ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include \
        --guide-dir docs/ascendc_dev_guide/

    # JSON output:
    python scripts/fusion_ops/classify_knowledge.py \
        --knowledge-dir docs/knowledge/ \
        --include-dir $ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include \
        --guide-dir docs/ascendc_dev_guide/ \
        --format json
"""

import argparse
import json
import re
import sys
from pathlib import Path


def detect_source_tag(content: str) -> str | None:
    """Check for @source metadata tag."""
    match = re.search(r"@source:\s*(.+)", content)
    return match.group(1).strip() if match else None


def extract_api_names_from_content(content: str) -> set[str]:
    """Extract backtick-quoted API-like identifiers."""
    return {
        m.group(1)
        for m in re.finditer(r"`([A-Z][A-Za-z0-9_]+)`", content)
        if len(m.group(1)) > 2
    }


def count_api_in_headers(api_names: set[str], include_dir: Path) -> int:
    """Count how many API names appear in SDK headers (quick check)."""
    if not include_dir.exists():
        return 0
    # Build a set of all identifiers in headers (cached)
    header_text = ""
    for h in include_dir.rglob("*.h"):
        try:
            header_text += h.read_text(errors="ignore")
        except Exception:
            continue
    found = sum(1 for api in api_names if api in header_text)
    return found


def compute_title_keyword_overlap(content: str, guide_dir: Path) -> tuple[float, str]:
    """Compute overlap between file's headings and guide headings.

    Returns (overlap_ratio, best_match_file).
    """
    if not guide_dir.exists():
        return 0.0, ""

    # Extract headings from this file
    file_headings = set()
    for line in content.split("\n"):
        if line.startswith("#"):
            words = set(re.findall(r"[\u4e00-\u9fff]+|[A-Za-z_]{3,}", line))
            file_headings.update(words)

    if not file_headings:
        return 0.0, ""

    best_overlap = 0.0
    best_file = ""
    for guide_file in guide_dir.rglob("*.md"):
        try:
            guide_content = guide_file.read_text(errors="ignore")
        except Exception:
            continue
        guide_headings = set()
        for line in guide_content.split("\n"):
            if line.startswith("#"):
                words = set(re.findall(r"[\u4e00-\u9fff]+|[A-Za-z_]{3,}", line))
                guide_headings.update(words)
        if not guide_headings:
            continue
        overlap = len(file_headings & guide_headings) / len(file_headings)
        if overlap > best_overlap:
            best_overlap = overlap
            best_file = str(guide_file)

    return best_overlap, best_file


def classify_file(
    file_path: Path,
    include_dir: Path,
    guide_dir: Path,
    header_text_cache: str,
) -> dict:
    """Classify a single knowledge file."""
    content = file_path.read_text(errors="ignore")
    lines = len(content.split("\n"))
    source_tag = detect_source_tag(content)
    api_names = extract_api_names_from_content(content)

    # Check API verifiability
    api_found = sum(1 for api in api_names if api in header_text_cache)
    api_rate = api_found / len(api_names) if api_names else 0.0

    # Check guide overlap
    guide_overlap, guide_match = compute_title_keyword_overlap(content, guide_dir)

    # Determine recommendation
    if guide_overlap > 0.7:
        recommendation = "duplicate"
        reason = f"High overlap ({guide_overlap:.0%}) with {guide_match}"
    elif "api_whitelist" in file_path.name:
        recommendation = "verify_with_script"
        reason = f"API whitelist — run verify_whitelist.py ({len(api_names)} APIs, {api_rate:.0%} found in headers)"
    elif "hardware_spec" in file_path.name:
        recommendation = "manual_verify"
        reason = "Hardware spec — needs manual verification against SDK/docs"
    elif "pitfalls" in file_path.name:
        recommendation = "extract_with_cases"
        reason = "Pitfalls file — extract entries with real cases to verified/"
    elif api_rate > 0.5 and len(api_names) > 5:
        recommendation = "draft_high_value"
        reason = f"High API verifiability ({api_rate:.0%}), worth manual review"
    else:
        recommendation = "draft"
        reason = "No automated verification path"

    return {
        "file": str(file_path),
        "lines": lines,
        "source_tag": source_tag,
        "api_count": len(api_names),
        "api_verified_rate": f"{api_rate:.0%}",
        "guide_overlap": f"{guide_overlap:.0%}",
        "guide_match": guide_match if guide_overlap > 0.3 else "",
        "recommendation": recommendation,
        "reason": reason,
    }


def main():
    parser = argparse.ArgumentParser(description="Classify knowledge files by verifiability")
    parser.add_argument("--knowledge-dir", required=True, help="Path to docs/knowledge/")
    parser.add_argument("--include-dir", required=True, help="Path to CANN SDK include directory")
    parser.add_argument("--guide-dir", required=True, help="Path to docs/ascendc_dev_guide/")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args()

    knowledge_dir = Path(args.knowledge_dir)
    include_dir = Path(args.include_dir)
    guide_dir = Path(args.guide_dir)

    # Pre-cache all header text for fast API lookup
    header_text = ""
    if include_dir.exists():
        for h in include_dir.rglob("*.h"):
            try:
                header_text += h.read_text(errors="ignore")
            except Exception:
                continue
        print(f"Loaded {len(header_text)} chars from SDK headers", file=sys.stderr)

    # Classify each file
    results = []
    for md_file in sorted(knowledge_dir.rglob("*.md")):
        # Skip INDEX.md and files in verified/ or draft/ (if already migrated)
        if md_file.name == "INDEX.md":
            continue
        rel = md_file.relative_to(knowledge_dir)
        if str(rel).startswith("verified/") or str(rel).startswith("draft/"):
            continue
        results.append(classify_file(md_file, include_dir, guide_dir, header_text))

    # Summary
    summary = {}
    for r in results:
        rec = r["recommendation"]
        summary[rec] = summary.get(rec, 0) + 1

    output = {"files": results, "summary": summary, "total": len(results)}

    if args.format == "json":
        print(json.dumps(output, indent=2, ensure_ascii=False))
        return

    # Text report
    print(f"\n{'='*60}")
    print(f"Knowledge File Classification Report")
    print(f"{'='*60}")
    print(f"Total files: {len(results)}")
    print(f"Summary: {json.dumps(summary, indent=2)}")
    print()

    for rec_type in ["duplicate", "verify_with_script", "manual_verify",
                      "extract_with_cases", "draft_high_value", "draft"]:
        files = [r for r in results if r["recommendation"] == rec_type]
        if not files:
            continue
        print(f"\n--- {rec_type.upper()} ({len(files)} files) ---")
        for r in files:
            print(f"  {r['file']} ({r['lines']} lines)")
            print(f"    {r['reason']}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Verify syntax**

```bash
cd /mnt/workspace/code/opensource_skill
python -c "import ast; ast.parse(open('scripts/fusion_ops/classify_knowledge.py').read())"
```

Expected: no output (no syntax errors).

- [ ] **Step 3: Commit**

```bash
git add scripts/fusion_ops/classify_knowledge.py
git commit -m "feat: add classify_knowledge.py for knowledge file triage"
```

---

### Task 3: Run verify_whitelist.py on both api_whitelist files

**Files:**
- Test: `scripts/fusion_ops/verify_whitelist.py`

- [ ] **Step 1: Run on 950 regbase whitelist**

```bash
cd /mnt/workspace/code/opensource_skill
python scripts/fusion_ops/verify_whitelist.py \
    --whitelist docs/knowledge/950/regbase/api_whitelist.md \
    --include-dir $ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include \
    --format json > output/verify_950_regbase.json
```

Review the JSON output. Note confirmed_rate and not_found list.

- [ ] **Step 2: Run on 910b whitelist**

```bash
python scripts/fusion_ops/verify_whitelist.py \
    --whitelist docs/knowledge/910b/api_whitelist.md \
    --include-dir $ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include \
    --format json > output/verify_910b_membase.json
```

- [ ] **Step 3: Review results and decide on not_found APIs**

Read both JSON files. For each not_found API:
- If it's a typo or alias → note the correct name
- If it genuinely doesn't exist in this SDK version → mark for removal from verified whitelist
- If uncertain → leave in draft with `#unverified` tag

No commit — results are intermediate artifacts.

---

### Task 4: Run classify_knowledge.py

**Files:**
- Test: `scripts/fusion_ops/classify_knowledge.py`

- [ ] **Step 1: Run classification**

```bash
cd /mnt/workspace/code/opensource_skill
python scripts/fusion_ops/classify_knowledge.py \
    --knowledge-dir docs/knowledge/ \
    --include-dir $ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include \
    --guide-dir docs/ascendc_dev_guide/ \
    --format json > output/classify_report.json
```

- [ ] **Step 2: Review classification report**

Read `output/classify_report.json`. Check:
- How many files are marked `duplicate`? (candidates for deletion)
- How many have high API verifiability? (candidates for verified/)
- How many pitfalls files have real cases?

No commit — results are intermediate artifacts.

---

### Task 5: Build verified/api_whitelist files

**Files:**
- Create: `docs/knowledge/verified/api_whitelist_950_regbase.md`
- Create: `docs/knowledge/verified/api_whitelist_910b_membase.md`

- [ ] **Step 1: Create verified/ directory**

```bash
mkdir -p docs/knowledge/verified
```

- [ ] **Step 2: Build api_whitelist_950_regbase.md**

Using `output/verify_950_regbase.json` as source:
- Include only `confirmed` APIs
- For each API, write in the format specified in spec §5.1:
  - Name, SDK source (file:line), verification status
- Group by section from original whitelist
- Omit `not_found` APIs (they stay in draft)

- [ ] **Step 3: Build api_whitelist_910b_membase.md**

Same process using `output/verify_910b_membase.json`.

- [ ] **Step 4: Verify both files are non-empty and well-formed**

```bash
wc -l docs/knowledge/verified/api_whitelist_*.md
head -20 docs/knowledge/verified/api_whitelist_950_regbase.md
head -20 docs/knowledge/verified/api_whitelist_910b_membase.md
```

- [ ] **Step 5: Commit**

```bash
git add docs/knowledge/verified/api_whitelist_*.md
git commit -m "feat: add verified API whitelists built from SDK header validation"
```

---

### Task 6: Migrate existing files to draft/

**Files:**
- Move: all files under `docs/knowledge/950/`, `910b/`, `common/`, `operator_cards/`

- [ ] **Step 1: Create draft directory structure**

```bash
cd /mnt/workspace/code/opensource_skill
mkdir -p docs/knowledge/draft
```

- [ ] **Step 2: Move files to draft/**

```bash
# Move platform and common directories
git mv docs/knowledge/950 docs/knowledge/draft/950
git mv docs/knowledge/910b docs/knowledge/draft/910b
git mv docs/knowledge/common docs/knowledge/draft/common
git mv docs/knowledge/operator_cards docs/knowledge/draft/operator_cards
```

- [ ] **Step 3: Verify structure**

```bash
find docs/knowledge/draft -type f -name "*.md" | wc -l
ls docs/knowledge/draft/
```

Expected: ~62 files, directories: 950/, 910b/, common/, operator_cards/

- [ ] **Step 4: Verify verified/ was not moved**

```bash
ls docs/knowledge/verified/
```

Expected: api_whitelist_950_regbase.md, api_whitelist_910b_membase.md

- [ ] **Step 5: Commit**

```bash
git add -A docs/knowledge/
git commit -m "refactor: migrate existing knowledge files to draft/ directory"
```

---

### Task 7: Build verified/pitfalls.md and verified/hardware_spec.md

**Files:**
- Create: `docs/knowledge/verified/pitfalls.md`
- Create: `docs/knowledge/verified/hardware_spec.md`

- [ ] **Step 1: Scan pitfalls files for entries with real cases**

```bash
cd /mnt/workspace/code/opensource_skill
# After migration, pitfalls are in draft/
for f in docs/knowledge/draft/950/regbase/pitfalls_*.md docs/knowledge/draft/910b/pitfalls_*.md docs/knowledge/draft/950/dag/pitfalls_dag.md; do
    [ -f "$f" ] || continue
    echo "=== $f ==="
    # Look for concrete error messages, commit refs, or specific test results
    grep -n "编译.*报错\|error:\|commit\|测试.*失败\|精度.*偏差\|实际.*遇到\|案例\|case:" "$f" | head -5
    echo ""
done
```

Review output. Only entries with concrete evidence get into verified/pitfalls.md.

- [ ] **Step 2: Write verified/pitfalls.md**

For each pitfall entry with a real case, write in the format from spec §5.2:
```markdown
## PNNN: [one-line description]

**平台**: [platform]
**症状**: [what goes wrong]
**case**: [concrete evidence — error message, commit, test result]
**原因**: [root cause]
**修复**: [fix]
```

If no pitfall entries have real cases, create the file with a header and a note:
```markdown
# Verified Pitfalls

> No pitfalls with verified real-world cases yet. Add entries as they are encountered during development.
```

- [ ] **Step 3: Build verified/hardware_spec.md**

Read `docs/knowledge/draft/950/hardware_spec.md` and `docs/knowledge/draft/910b/hardware_spec.md`. For each claim:
- If it can be traced to a SDK header or CANN doc → include with source citation
- If it's a general statement without source → omit

Write in the format from spec §5.3, with `来源` field for every entry.

- [ ] **Step 4: Commit**

```bash
git add docs/knowledge/verified/pitfalls.md docs/knowledge/verified/hardware_spec.md
git commit -m "feat: add verified pitfalls and hardware_spec (evidence-backed entries only)"
```

---

### Task 8: Write VERIFICATION.md, INDEX.md, update .gitignore

**Files:**
- Create: `docs/knowledge/verified/VERIFICATION.md`
- Create: `docs/knowledge/INDEX.md`
- Modify: `.gitignore`

- [ ] **Step 1: Write VERIFICATION.md**

```markdown
# Knowledge Verification Standards

## Purpose

This document defines the standards for knowledge to be included in `verified/`.
Only knowledge meeting these standards is consumed by the AI agent system.
Everything else lives in `draft/` and is managed via Obsidian.

## Verification Criteria

Each entry must satisfy at least one:

| Criterion | Evidence Required | Applies To |
|-----------|-------------------|------------|
| SDK Header Match | API name found in `$ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include/` with matching declaration | api_whitelist |
| Real Compilation Evidence | Actual compiler error message or successful build log | pitfalls |
| Real Precision Case | Specific operator name + precision test result (max_abs_err, cosine_sim) | pitfalls |
| Official Documentation | Direct quote or paraphrase with CANN doc section reference | hardware_spec |

## Verification Process

1. Draft knowledge lives in `draft/` with Obsidian tag `#unverified`
2. During verification, tag changes to `#verifying`
3. Run `python scripts/fusion_ops/verify_whitelist.py` for API entries
4. Manual review for pitfalls and hardware specs
5. Verified entries are extracted to `verified/` files
6. Draft entry is tagged `#migrated` with link to verified location

## Adding New Knowledge

- New knowledge from real development (compilation errors, precision issues) goes directly to `verified/` if it meets criteria
- Speculative or AI-generated knowledge goes to `draft/` for later verification
- Never add unverified content to `verified/`
```

- [ ] **Step 2: Write INDEX.md**

```markdown
# Knowledge Base

This is the Obsidian vault for Ascend C operator development knowledge.

## Verified (AI-consumable)

Curated, evidence-backed knowledge files:

- [[verified/api_whitelist_950_regbase]] — Ascend950 regbase API whitelist (SDK-verified)
- [[verified/api_whitelist_910b_membase]] — Ascend910b membase API whitelist (SDK-verified)
- [[verified/pitfalls]] — Pitfalls with real cases
- [[verified/hardware_spec]] — Hardware constraints with source citations
- [[verified/VERIFICATION]] — Verification standards

## Draft (Under Review)

Unverified reference material, managed via Obsidian:

- `draft/950/` — Ascend950 platform knowledge
- `draft/910b/` — Ascend910b platform knowledge
- `draft/common/` — Cross-platform knowledge
- `draft/operator_cards/` — Operator algorithm cards

## Tools

- `scripts/fusion_ops/verify_whitelist.py` — Validate API whitelist against SDK headers
- `scripts/fusion_ops/classify_knowledge.py` — Classify and triage knowledge files
```

- [ ] **Step 3: Update .gitignore**

Add to `.gitignore`:
```
.obsidian/
```

- [ ] **Step 4: Commit**

```bash
git add docs/knowledge/verified/VERIFICATION.md docs/knowledge/INDEX.md .gitignore
git commit -m "feat: add VERIFICATION.md, INDEX.md, and .obsidian to gitignore"
```

---

### Task 9: Final verification

**Files:** None (read-only verification)

- [ ] **Step 1: Verify directory structure**

```bash
cd /mnt/workspace/code/opensource_skill
echo "=== verified/ ===" && ls docs/knowledge/verified/
echo "=== draft/ ===" && ls docs/knowledge/draft/
echo "=== root ===" && ls docs/knowledge/
```

Expected:
- verified/: 5 files (2 api_whitelist + pitfalls + hardware_spec + VERIFICATION.md)
- draft/: 4 directories (950/, 910b/, common/, operator_cards/)
- root: verified/, draft/, INDEX.md

- [ ] **Step 2: Verify no knowledge files left in old locations**

```bash
# Should be empty — all moved to draft/ or verified/
find docs/knowledge/ -maxdepth 1 -name "*.md" ! -name "INDEX.md" -type f
find docs/knowledge/950 -type f 2>/dev/null
find docs/knowledge/910b -type f 2>/dev/null
find docs/knowledge/common -type f 2>/dev/null
```

Expected: no output (all files moved).

- [ ] **Step 3: Verify verified/ files have proper format**

```bash
# api_whitelists should have SDK source citations
grep -c "SDK 来源\|sdk_source\|confirmed" docs/knowledge/verified/api_whitelist_950_regbase.md
grep -c "SDK 来源\|sdk_source\|confirmed" docs/knowledge/verified/api_whitelist_910b_membase.md

# pitfalls should have case fields (or be empty with explanation)
grep -c "case:\|case :" docs/knowledge/verified/pitfalls.md

# hardware_spec should have source citations
grep -c "来源\|source:" docs/knowledge/verified/hardware_spec.md
```

Expected: non-zero counts for each (or valid empty-state message for pitfalls).

- [ ] **Step 4: Verify .gitignore includes .obsidian**

```bash
grep ".obsidian" .gitignore
```

Expected: `.obsidian/`

- [ ] **Step 5: Run verify_whitelist.py on new verified files to confirm consistency**

```bash
python scripts/fusion_ops/verify_whitelist.py \
    --whitelist docs/knowledge/verified/api_whitelist_950_regbase.md \
    --include-dir $ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include
```

Expected: 100% confirmed rate (since we only included confirmed APIs).

- [ ] **Step 6: Final commit if any fixes needed**

```bash
git status
git diff --cached --quiet && git diff --quiet || (git add -A && git commit -m "fix: final knowledge base overhaul verification fixes")
```
