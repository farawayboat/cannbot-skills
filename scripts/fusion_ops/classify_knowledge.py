#!/usr/bin/env python3
"""
classify_knowledge.py — Triage knowledge markdown files by source type and verifiability.

Classification logic:
  - api_whitelist in filename   → verify_with_script
  - hardware_spec in filename   → manual_verify
  - pitfalls in filename        → extract_with_cases
  - guide overlap >70%          → duplicate  (with best matching guide file)
  - API verifiability >50% and >5 APIs → draft_high_value
  - everything else             → draft
"""

import argparse
import ast
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_header_text(include_dir: str) -> str:
    """Read all .h files under include_dir into one large string for fast membership lookup."""
    include_path = Path(include_dir)
    if not include_path.exists():
        print(f"[WARN] include_dir not found: {include_dir}", file=sys.stderr)
        return ""
    parts = []
    for h_file in include_path.rglob("*.h"):
        try:
            parts.append(h_file.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            pass
    return "\n".join(parts)


def extract_source_tags(text: str) -> list[str]:
    """Extract @source metadata tag values from HTML comments."""
    # e.g. <!-- @source: official_doc --> or @source in frontmatter comments
    return re.findall(r"@source\s*:\s*(\S+)", text)


def extract_api_identifiers(text: str) -> list[str]:
    """Extract backtick-quoted identifiers that look like API names (CamelCase or snake_case)."""
    candidates = re.findall(r"`([A-Za-z_][A-Za-z0-9_:<>]*)`", text)
    # Keep only names that look like function/type names (not short words or paths)
    api_like = []
    for c in candidates:
        # Must contain at least one letter, length >= 3, not pure numeric
        if len(c) >= 3 and re.search(r"[A-Za-z]", c):
            # Exclude obvious non-API patterns: file paths, numeric, single lowercase words
            if "/" not in c and "\\" not in c and "." not in c:
                api_like.append(c)
    # Deduplicate preserving order
    seen = set()
    result = []
    for a in api_like:
        if a not in seen:
            seen.add(a)
            result.append(a)
    return result


def api_verifiability(apis: list[str], header_text: str) -> float:
    """Return fraction of API identifiers found in the header text."""
    if not apis or not header_text:
        return 0.0
    found = sum(1 for a in apis if a in header_text)
    return found / len(apis)


def extract_keywords(text: str) -> set[str]:
    """Extract meaningful words from headings: Chinese chars and English words >= 3 chars."""
    keywords: set[str] = set()
    # Extract heading lines only (lines starting with #)
    heading_lines = [ln for ln in text.splitlines() if ln.strip().startswith("#")]
    for line in heading_lines:
        # Chinese characters (each char treated as a token)
        chinese = re.findall(r"[\u4e00-\u9fff]", line)
        keywords.update(chinese)
        # English words >= 3 chars (case-insensitive, lowered)
        english = re.findall(r"[A-Za-z]{3,}", line)
        keywords.update(w.lower() for w in english)
    return keywords


def guide_overlap(file_keywords: set[str], guide_keywords_map: dict[str, set[str]]) -> tuple[float, Optional[str]]:
    """Compute max Jaccard overlap between file_keywords and any guide file's keywords."""
    if not file_keywords or not guide_keywords_map:
        return 0.0, None
    best_score = 0.0
    best_guide: Optional[str] = None
    for guide_path, gkw in guide_keywords_map.items():
        if not gkw:
            continue
        intersection = len(file_keywords & gkw)
        union = len(file_keywords | gkw)
        score = intersection / union if union > 0 else 0.0
        if score > best_score:
            best_score = score
            best_guide = guide_path
    return best_score, best_guide


def load_guide_keywords(guide_dir: str) -> dict[str, set[str]]:
    """Pre-compute keyword sets for all guide .md files."""
    guide_path = Path(guide_dir)
    result: dict[str, set[str]] = {}
    if not guide_path.exists():
        print(f"[WARN] guide_dir not found: {guide_dir}", file=sys.stderr)
        return result
    for md_file in guide_path.rglob("*.md"):
        try:
            text = md_file.read_text(encoding="utf-8", errors="replace")
            result[str(md_file)] = extract_keywords(text)
        except OSError:
            pass
    return result


def should_skip(md_path: Path) -> bool:
    """Return True if the file should be skipped."""
    if md_path.name == "INDEX.md":
        return True
    # Skip files already in verified/ or draft/ subdirectories
    parts = md_path.parts
    for part in parts:
        if part in ("verified", "draft"):
            return True
    return False


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------

def classify_file(
    md_path: Path,
    header_text: str,
    guide_keywords_map: dict[str, set[str]],
) -> dict:
    """Classify a single knowledge file and return a result dict."""
    try:
        text = md_path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return {
            "file": str(md_path),
            "recommendation": "draft",
            "reason": f"read error: {e}",
            "source_tags": [],
            "api_count": 0,
            "api_verifiability": 0.0,
            "guide_overlap": 0.0,
            "best_guide": None,
        }

    filename = md_path.name

    # Rule 1: api_whitelist in filename
    if "api_whitelist" in filename:
        return _make_result(md_path, text, header_text, guide_keywords_map,
                            "verify_with_script", "filename contains api_whitelist")

    # Rule 2: hardware_spec in filename
    if "hardware_spec" in filename:
        return _make_result(md_path, text, header_text, guide_keywords_map,
                            "manual_verify", "filename contains hardware_spec")

    # Rule 3: pitfalls in filename
    if "pitfalls" in filename:
        return _make_result(md_path, text, header_text, guide_keywords_map,
                            "extract_with_cases", "filename contains pitfalls")

    # Compute shared metrics for remaining rules
    file_kw = extract_keywords(text)
    overlap_score, best_guide = guide_overlap(file_kw, guide_keywords_map)

    # Rule 4: guide overlap > 70%
    if overlap_score > 0.70:
        return _make_result(md_path, text, header_text, guide_keywords_map,
                            "duplicate", f"guide overlap {overlap_score:.0%}",
                            _overlap=overlap_score, _best_guide=best_guide)

    # Rule 5: API verifiability > 50% and > 5 APIs
    apis = extract_api_identifiers(text)
    ver = api_verifiability(apis, header_text)
    if ver > 0.50 and len(apis) > 5:
        return _make_result(md_path, text, header_text, guide_keywords_map,
                            "draft_high_value",
                            f"API verifiability {ver:.0%} ({len(apis)} APIs)",
                            _apis=apis, _ver=ver,
                            _overlap=overlap_score, _best_guide=best_guide)

    # Default
    return _make_result(md_path, text, header_text, guide_keywords_map,
                        "draft", "no special pattern matched",
                        _apis=apis, _ver=ver,
                        _overlap=overlap_score, _best_guide=best_guide)


def _make_result(
    md_path: Path,
    text: str,
    header_text: str,
    guide_keywords_map: dict[str, set[str]],
    recommendation: str,
    reason: str,
    *,
    _apis: Optional[list] = None,
    _ver: Optional[float] = None,
    _overlap: Optional[float] = None,
    _best_guide: Optional[str] = None,
) -> dict:
    source_tags = extract_source_tags(text)
    if _apis is None:
        _apis = extract_api_identifiers(text)
    if _ver is None:
        _ver = api_verifiability(_apis, header_text)
    if _overlap is None:
        file_kw = extract_keywords(text)
        _overlap, _best_guide = guide_overlap(file_kw, guide_keywords_map)

    return {
        "file": str(md_path),
        "recommendation": recommendation,
        "reason": reason,
        "source_tags": source_tags,
        "api_count": len(_apis),
        "api_verifiability": round(_ver, 3),
        "guide_overlap": round(_overlap, 3),
        "best_guide": _best_guide,
    }


# ---------------------------------------------------------------------------
# Output formatting
# ---------------------------------------------------------------------------

RECOMMENDATION_ORDER = [
    "verify_with_script",
    "manual_verify",
    "extract_with_cases",
    "duplicate",
    "draft_high_value",
    "draft",
]

RECOMMENDATION_COLORS = {
    "verify_with_script": "\033[32m",   # green
    "manual_verify":      "\033[33m",   # yellow
    "extract_with_cases": "\033[36m",   # cyan
    "duplicate":          "\033[31m",   # red
    "draft_high_value":   "\033[34m",   # blue
    "draft":              "\033[90m",   # dark gray
}
RESET = "\033[0m"


def format_text(results: list[dict]) -> str:
    lines = []
    # Group by recommendation
    grouped: dict[str, list[dict]] = {r: [] for r in RECOMMENDATION_ORDER}
    for res in results:
        rec = res["recommendation"]
        grouped.setdefault(rec, []).append(res)

    for rec in RECOMMENDATION_ORDER:
        group = grouped.get(rec, [])
        if not group:
            continue
        color = RECOMMENDATION_COLORS.get(rec, "")
        lines.append(f"\n{color}=== {rec.upper()} ({len(group)} files) ==={RESET}")
        for r in sorted(group, key=lambda x: x["file"]):
            lines.append(f"  {r['file']}")
            lines.append(f"    reason       : {r['reason']}")
            if r["source_tags"]:
                lines.append(f"    source_tags  : {', '.join(r['source_tags'])}")
            lines.append(f"    api_count    : {r['api_count']}")
            lines.append(f"    api_verify   : {r['api_verifiability']:.1%}")
            lines.append(f"    guide_overlap: {r['guide_overlap']:.1%}")
            if r["best_guide"]:
                # Shorten best_guide path for readability
                bg = r["best_guide"]
                try:
                    bg = str(Path(bg).relative_to(Path.cwd()))
                except ValueError:
                    pass
                lines.append(f"    best_guide   : {bg}")

    # Summary
    lines.append("\n--- SUMMARY ---")
    total = len(results)
    for rec in RECOMMENDATION_ORDER:
        count = len(grouped.get(rec, []))
        if count:
            pct = count / total * 100 if total else 0
            lines.append(f"  {rec:<22}: {count:3d}  ({pct:.0f}%)")
    lines.append(f"  {'TOTAL':<22}: {total:3d}")
    return "\n".join(lines)


def format_json(results: list[dict]) -> str:
    counts: dict[str, int] = {}
    for r in results:
        counts[r["recommendation"]] = counts.get(r["recommendation"], 0) + 1
    output = {
        "total": len(results),
        "summary": counts,
        "files": results,
    }
    return json.dumps(output, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Classify knowledge .md files by source type and verifiability."
    )
    parser.add_argument(
        "--knowledge-dir",
        default="docs/knowledge/",
        help="Root directory of knowledge markdown files (default: docs/knowledge/)",
    )
    parser.add_argument(
        "--include-dir",
        default="/home/developer/Ascend/cann-9.0.0/ascend-toolkit/latest/asc/include/",
        help="SDK headers directory for API lookup",
    )
    parser.add_argument(
        "--guide-dir",
        default="docs/ascendc_dev_guide/",
        help="Official guide docs directory for overlap computation",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text)",
    )
    args = parser.parse_args()

    knowledge_dir = Path(args.knowledge_dir)
    if not knowledge_dir.exists():
        print(f"[ERROR] knowledge_dir not found: {knowledge_dir}", file=sys.stderr)
        sys.exit(1)

    print("[INFO] Loading SDK header text...", file=sys.stderr)
    header_text = load_header_text(args.include_dir)
    print(f"[INFO] Loaded {len(header_text):,} chars from headers.", file=sys.stderr)

    print("[INFO] Loading guide keyword sets...", file=sys.stderr)
    guide_keywords_map = load_guide_keywords(args.guide_dir)
    print(f"[INFO] Loaded {len(guide_keywords_map)} guide files.", file=sys.stderr)

    print("[INFO] Scanning knowledge files...", file=sys.stderr)
    md_files = sorted(knowledge_dir.rglob("*.md"))
    to_classify = [f for f in md_files if not should_skip(f)]
    print(f"[INFO] Found {len(to_classify)} files to classify ({len(md_files) - len(to_classify)} skipped).",
          file=sys.stderr)

    results = []
    for md_path in to_classify:
        result = classify_file(md_path, header_text, guide_keywords_map)
        results.append(result)

    if args.format == "json":
        print(format_json(results))
    else:
        print(format_text(results))


if __name__ == "__main__":
    main()
