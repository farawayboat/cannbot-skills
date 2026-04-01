#!/usr/bin/env python3
"""Proactive knowledge matcher — extracts keywords from spec/design,
searches @keywords metadata in knowledge files, returns ranked matches.

Usage:
  python scripts/knowledge_match.py \
    --spec output/op/spec.json \
    --design output/op/design.md \
    --platform-dir docs/knowledge/950 \
    --agent implementer \
    --top 5

  # Or with explicit keywords:
  python scripts/knowledge_match.py \
    --keywords IgnoreContiguous fp8 block_stride \
    --platform-dir docs/knowledge/950 \
    --agent implementer
"""

import argparse
import json
import re
import sys
from pathlib import Path

STOP_WORDS = frozenset({
    "tensor", "float", "int", "input", "output", "buffer", "data",
    "size", "shape", "kernel", "op", "operator", "compute", "process",
    "tiling", "const", "true", "false", "none", "type", "default",
    "value", "name", "mode", "num", "count", "index", "result",
})

# Map agent prompt names to @agents tag abbreviations
AGENT_ABBREV = {
    "implementer": "impl",
    "designer": "des",
    "validator": "val",
    "compile_debugger": "comp",
    "precision_debugger": "prec",
    "tester": "ttk",
    "requirements_analyst": "req",
}


def extract_from_spec(spec_path: Path) -> set[str]:
    """Extract keywords from spec.json."""
    keywords = set()
    try:
        spec = json.loads(spec_path.read_text())
    except (json.JSONDecodeError, FileNotFoundError):
        return keywords

    # Attr names
    for attr in spec.get("attrs", []):
        name = attr.get("name", "")
        if name and name.lower() not in STOP_WORDS:
            keywords.add(name)

    # Dtype list
    for dt in spec.get("dtypes", []):
        if isinstance(dt, str) and dt.lower() not in STOP_WORDS:
            keywords.add(dt)

    # Features list
    for feat in spec.get("features", []):
        if isinstance(feat, str) and feat.lower() not in STOP_WORDS:
            keywords.add(feat)

    # Op name (may help match op-specific pitfalls)
    op_name = spec.get("op_name", "")
    if op_name and op_name.lower() not in STOP_WORDS:
        keywords.add(op_name)

    return keywords


def extract_from_design(design_path: Path) -> set[str]:
    """Extract keywords from design.md — API names, patterns, dtypes."""
    keywords = set()
    try:
        text = design_path.read_text()
    except FileNotFoundError:
        return keywords

    # Vec::XXX, Pipe::XXX API names
    for m in re.finditer(r'(?:Vec|Pipe|Scalar)::(\w+)', text):
        keywords.add(m.group(0))
        keywords.add(m.group(1))

    # Capitalized identifiers that look like features/patterns
    for m in re.finditer(r'\b([A-Z][a-z]+(?:[A-Z][a-z]+)+)\b', text):
        word = m.group(1)
        if word.lower() not in STOP_WORDS and len(word) > 4:
            keywords.add(word)

    # dtype mentions
    for m in re.finditer(
            r'\b(bf16|fp16|fp32|fp8|int8|mxfp8|float8|e4m3|e5m2|bfloat16)\b',
            text, re.IGNORECASE):
        keywords.add(m.group(1).lower())

    # Explicit pattern keywords
    for pattern in ["non.contiguous", "IgnoreContiguous", "in.place",
                    "CeilDiv", "RoundUp", "fold.two", "broadcast",
                    "reduce", "scatter", "gather"]:
        if re.search(pattern, text, re.IGNORECASE):
            keywords.add(re.sub(r'\.', '_', pattern))

    return keywords


_SECTION_PATTERNS = [
    # ## 4. Kernel 陷阱
    (re.compile(r'^## (\d+)\.\s+(.+)'), lambda m: f"§{m.group(1)}"),
    # ## §1 Vec:: 白名单  /  ## §SPR 控制寄存器
    (re.compile(r'^## §(\w+)\s+(.+)'), lambda m: f"§{m.group(1)}"),
    # ## Category 1: SUCCESSFUL - DAG-Based...
    (re.compile(r'^## (Category \d+):\s+(.+)'), lambda m: m.group(1)),
    # ## Executive Summary  (fallback, no number)
    (re.compile(r'^## ([^#].+)'), lambda m: m.group(1)[:20]),
]


def parse_sections(md_path: Path) -> list[dict]:
    """Parse a knowledge markdown file into sections with metadata.

    Metadata lines (@agents, @keywords) appear BEFORE section headers
    in our knowledge files, so we buffer them and apply to the next
    section header encountered.

    Supports multiple header formats:
      ## N. Title | ## §N Title | ## Category N: Title | ## Title
    """
    sections = []
    try:
        lines = md_path.read_text().splitlines()
    except FileNotFoundError:
        return sections

    current = None
    pending_agents = []
    pending_keywords = []

    for i, line in enumerate(lines):
        # Buffer metadata tags for the upcoming section
        am = re.search(r'@agents:\s*([^@]+?)(?:\s+@|\s*-->)', line)
        if am:
            pending_agents = [a.strip() for a in am.group(1).split(",")]

        km = re.search(r'@keywords:\s*(.+?)-->', line)
        if km:
            pending_keywords = [
                k.strip() for k in km.group(1).split(",")
                if k.strip()]

        # Try each section header pattern (first match wins)
        for pattern, section_id_fn in _SECTION_PATTERNS:
            m = pattern.match(line)
            if m:
                if current:
                    current["end_line"] = i
                    sections.append(current)
                # Extract title: group(2) if exists, else group(1)
                title = (m.group(2) if m.lastindex >= 2
                         else m.group(1)).strip()
                current = {
                    "file": str(md_path),
                    "section": section_id_fn(m),
                    "line": i + 1,  # 1-indexed
                    "title": title,
                    "agents": pending_agents,
                    "keywords": pending_keywords,
                }
                pending_agents = []
                pending_keywords = []
                break  # first pattern wins

    if current:
        current["end_line"] = len(lines)
        sections.append(current)

    return sections


def match_sections(
        sections: list[dict],
        keywords: set[str],
        agent: str,
        top: int,
) -> list[dict]:
    """Match keywords against sections, filter by agent, return top N."""
    agent_abbrev = AGENT_ABBREV.get(agent, agent)
    results = []

    for sec in sections:
        # Agent filter: if section has @agents, check if current agent matches
        if sec["agents"] and agent_abbrev not in sec["agents"]:
            # Also check full name
            if agent not in sec["agents"]:
                continue

        score = 0
        matched_kws = []

        for kw in keywords:
            kw_lower = kw.lower()
            if kw_lower in STOP_WORDS:
                continue

            # Phase 1: @keywords match (highest weight)
            if any(kw_lower in k.lower() for k in sec["keywords"]):
                score += 2
                matched_kws.append(kw)
                continue

            # Phase 2: title match (medium weight)
            if kw_lower in sec["title"].lower():
                score += 1
                matched_kws.append(kw)

        if score >= 2 and matched_kws:
            results.append({
                "file": sec["file"],
                "section": sec["section"],
                "line": sec["line"],
                "end_line": sec.get("end_line", sec["line"] + 50),
                "title": sec["title"],
                "matched_keywords": matched_kws,
                "score": score,
            })

    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:top]


def format_read_instructions(matched: list[dict]) -> str:
    """Format matched sections as Read() instructions for Task prompt injection."""
    if not matched:
        return "（无匹配结果，跳过知识预注入）"

    lines = ["## 知识匹配结果（MasterAgent 预注入，必须 Read）", ""]
    for idx, m in enumerate(matched, 1):
        kws = ", ".join(m["matched_keywords"][:5])
        line_count = m["end_line"] - m["line"] + 1
        lines.append(
            f"{idx}. {Path(m['file']).name} {m['section']} "
            f"{m['title']} (score={m['score']}, 匹配: {kws})"
        )
        lines.append(
            f'   → Read("{m["file"]}", offset={m["line"]}, limit={line_count})'
        )
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Proactive knowledge matcher")
    parser.add_argument("--spec", type=Path, help="Path to spec.json")
    parser.add_argument("--design", type=Path, help="Path to design.md")
    parser.add_argument("--platform-dir", type=Path, required=True,
                        help="Knowledge platform directory (e.g. docs/knowledge/950)")
    parser.add_argument("--agent", default="implementer",
                        help="Agent role for filtering")
    parser.add_argument("--top", type=int, default=5,
                        help="Max results to return")
    parser.add_argument("--keywords", nargs="*", default=[],
                        help="Extra keywords (in addition to spec/design)")
    parser.add_argument("--format", dest="output_format",
                        choices=["json", "read_instructions"],
                        default="json",
                        help="Output format: json (default) or read_instructions")
    args = parser.parse_args()

    # 1. Extract keywords
    keywords = set(args.keywords)
    if args.spec:
        keywords |= extract_from_spec(args.spec)
    if args.design:
        keywords |= extract_from_design(args.design)

    # Filter stop words
    keywords = {k for k in keywords if k.lower() not in STOP_WORDS}

    # 2. Parse all knowledge files
    all_sections = []
    for md_file in sorted(args.platform_dir.rglob("*.md")):
        all_sections.extend(parse_sections(md_file))

    # Also scan operator cards directory
    operator_cards_dir = args.platform_dir.parent / "operator_cards"
    if operator_cards_dir.is_dir():
        for md_file in sorted(operator_cards_dir.rglob("*.md")):
            all_sections.extend(parse_sections(md_file))

    # 3. Match
    matched = match_sections(all_sections, keywords, args.agent, args.top)

    # 4. Output
    if args.output_format == "read_instructions":
        print(format_read_instructions(matched))
    else:
        output = {
            "extracted_keywords": sorted(keywords),
            "total_sections_scanned": len(all_sections),
            "matched": matched,
        }
        json.dump(output, sys.stdout, indent=2, ensure_ascii=False)
        print()  # trailing newline


if __name__ == "__main__":
    main()
