#!/usr/bin/env python3
"""
enrich_signatures.py - Enrich API atomic notes with signatures and parameter tables
extracted from SDK header files.

For each note in docs/knowledge/notes/api/**/*.md:
1. Reads frontmatter to get sdk_source
2. Resolves path to real SDK header
3. Finds all function declarations matching the API name
4. Extracts: full template+signature, @brief comment, @param annotations
5. Writes ## 签名 and ## 参数 sections into the note
6. Preserves existing frontmatter and ## 相关 section
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path


# Default paths
DEFAULT_NOTES_DIR = "docs/knowledge/notes/api"
DEFAULT_INCLUDE_DIR = "/home/developer/Ascend/cann-9.0.0/ascend-toolkit/latest/asc/include"


def parse_frontmatter(content: str) -> tuple[dict, str]:
    """Parse YAML frontmatter from markdown content.
    Returns (frontmatter_dict, rest_of_content).
    """
    if not content.startswith("---"):
        return {}, content

    end = content.find("\n---", 3)
    if end == -1:
        return {}, content

    fm_text = content[3:end].strip()
    rest = content[end + 4:].lstrip("\n")

    fm = {}
    for line in fm_text.splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            fm[key.strip()] = value.strip().strip('"')

    return fm, rest


def split_note(content: str) -> tuple[str, str, str]:
    """Split note into: frontmatter_block, body (before ## 相关), related (## 相关 + rest).
    Returns (frontmatter_block, body, related).
    """
    # Extract frontmatter block
    frontmatter_block = ""
    body_start = 0
    if content.startswith("---"):
        end = content.find("\n---", 3)
        if end != -1:
            frontmatter_block = content[:end + 4]
            body_start = end + 4
            # Skip leading newlines after frontmatter
            while body_start < len(content) and content[body_start] == "\n":
                body_start += 1

    rest = content[body_start:]

    # Find ## 相关 section
    related_match = re.search(r'\n## 相关\b', rest)
    if related_match:
        body = rest[:related_match.start()]
        related = rest[related_match.start():]
    else:
        body = rest
        related = ""

    # Remove existing ## 签名 and ## 参数 sections from body
    body = re.sub(r'\n## 签名\b.*?(?=\n## |\Z)', '', body, flags=re.DOTALL)
    body = re.sub(r'\n## 参数\b.*?(?=\n## |\Z)', '', body, flags=re.DOTALL)
    body = body.rstrip()

    return frontmatter_block, body, related


def find_header_file(sdk_source: str, include_dir: str) -> tuple[str | None, int]:
    """Resolve $INCLUDE_DIR/... to actual path. Returns (path, line_number)."""
    sdk_source = sdk_source.strip().strip('"').strip("'")
    line_num = 0

    # Handle line number suffix like "path.h:252"
    if ":" in sdk_source:
        path_part, _, line_part = sdk_source.rpartition(":")
        try:
            line_num = int(line_part)
            sdk_source = path_part
        except ValueError:
            pass

    # Replace $INCLUDE_DIR placeholder
    sdk_source = sdk_source.replace("$INCLUDE_DIR", include_dir)

    if os.path.exists(sdk_source):
        return sdk_source, line_num

    return None, line_num


def find_header_by_grep(api_name: str, include_dir: str) -> str | None:
    """Fallback: grep -rl for api_name in include_dir."""
    try:
        result = subprocess.run(
            ["grep", "-rl", f"void {api_name}(", include_dir],
            capture_output=True, text=True, timeout=30
        )
        files = result.stdout.strip().splitlines()
        if files:
            return files[0]
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass
    return None


def read_header(header_path: str) -> str:
    """Read header file content."""
    with open(header_path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def extract_declarations(header_content: str, api_name: str) -> list[dict]:
    """Extract all function declarations for api_name from header content.

    Returns list of dicts:
      {
        'template': str or None,
        'signature': str,
        'brief': str,
        'params': list of {'name': str, 'direction': str, 'desc': str}
      }
    """
    results = []

    # Tokenize into lines for processing
    lines = header_content.splitlines()
    n = len(lines)

    i = 0
    while i < n:
        line = lines[i]

        # Look for function declaration line matching api_name
        # Pattern: possibly with __aicore__ inline or __simd_callee__ inline
        # The function name must appear as a standalone word followed by (
        decl_pattern = re.compile(
            r'\b(?:__aicore__|__simd_callee__\s+)?(?:inline\s+)?(?:void|int|bool|auto)\s+' +
            re.escape(api_name) + r'\s*[<(]'
        )
        # Also match template lines preceding the function
        # Or direct match on function name
        func_pattern = re.compile(
            r'\b' + re.escape(api_name) + r'\s*[<(]'
        )

        if func_pattern.search(line) and not line.strip().startswith("//") and not line.strip().startswith("*"):
            # Check it's actually a function declaration (not a call, not a comment)
            # Must contain void/return type before api_name, or be on a template line
            # Look backwards for template and doc comment
            template_line = None
            brief = ""
            params = []

            # Find the template line (immediately before the declaration)
            j = i - 1
            while j >= 0 and lines[j].strip() == "":
                j -= 1

            if j >= 0 and lines[j].strip().startswith("template"):
                template_line = lines[j].strip()
                # Look further back for comment block
                k = j - 1
                while k >= 0 and lines[k].strip() == "":
                    k -= 1
                # Check if there's a comment block ending at k
                if k >= 0 and (lines[k].strip().endswith("*/") or lines[k].strip().startswith("*")):
                    brief, params = extract_comment_block(lines, k)
            elif j >= 0 and (lines[j].strip().endswith("*/") or lines[j].strip().startswith("*")):
                brief, params = extract_comment_block(lines, j)

            # Now collect the full declaration (may span multiple lines until ;)
            decl_lines = []
            k = i
            while k < n:
                decl_lines.append(lines[k])
                if ";" in lines[k]:
                    break
                if "{" in lines[k]:
                    # Function body starts - not a declaration
                    decl_lines = []
                    break
                k += 1

            if decl_lines:
                full_decl = "\n".join(decl_lines)
                # Clean up: remove __aicore__ and inline keywords
                full_decl = re.sub(r'\b__aicore__\s+', '', full_decl)
                full_decl = re.sub(r'\b__simd_callee__\s+', '', full_decl)
                full_decl = re.sub(r'\binline\s+', '', full_decl)
                full_decl = full_decl.rstrip(";").rstrip()

                # Verify api_name is in declaration (avoid false matches)
                if re.search(r'\b' + re.escape(api_name) + r'\s*[<(]', full_decl):
                    # Check it's a function declaration pattern
                    if re.search(r'\b(void|int|bool|auto|T|U)\s+' + re.escape(api_name), full_decl) or \
                       (template_line and re.search(r'\b' + re.escape(api_name) + r'\s*[<(]', full_decl)):
                        entry = {
                            'template': template_line,
                            'signature': full_decl.strip(),
                            'brief': brief,
                            'params': params,
                        }
                        results.append(entry)
                        i = k + 1
                        continue

        i += 1

    # Deduplicate by signature
    seen = set()
    unique = []
    for r in results:
        key = r['signature']
        if key not in seen:
            seen.add(key)
            unique.append(r)

    return unique


def extract_comment_block(lines: list[str], end_idx: int) -> tuple[str, list[dict]]:
    """Find the comment block ending at end_idx and extract @brief and @param."""
    # Find start of comment block
    start = end_idx
    while start > 0:
        stripped = lines[start].strip()
        if stripped.startswith("/*") or stripped.startswith("//"):
            break
        if stripped.startswith("*") or stripped == "":
            start -= 1
            continue
        break

    brief = ""
    params = []

    for idx in range(start, end_idx + 1):
        line = lines[idx].strip()
        # Strip comment markers
        line = re.sub(r'^/\*+\s*', '', line)
        line = re.sub(r'^\*+/?\s*', '', line)
        line = re.sub(r'^//+\s*', '', line)
        line = line.strip()

        brief_match = re.match(r'@brief\s+(.*)', line)
        if brief_match:
            brief = brief_match.group(1).strip()
            continue

        param_match = re.match(r'@param\s+\[(\w+)\]\s+(\w+)\s+(.*)', line)
        if param_match:
            direction = param_match.group(1).strip()
            name = param_match.group(2).strip()
            desc = param_match.group(3).strip()
            params.append({'name': name, 'direction': direction, 'desc': desc})

    return brief, params


def build_signature_section(declarations: list[dict], api_name: str) -> str:
    """Build the ## 签名 markdown section."""
    if not declarations:
        return ""

    lines = ["", "## 签名", "", "```cpp"]
    for idx, decl in enumerate(declarations):
        if idx > 0:
            lines.append("")
            lines.append(f"// 重载 {idx + 1}")
        if decl['template']:
            lines.append(decl['template'])
        lines.append(decl['signature'] + ";")
    lines.append("```")

    return "\n".join(lines)


def build_params_section(declarations: list[dict]) -> str:
    """Build the ## 参数 markdown section from merged params across all overloads."""
    if not declarations:
        return ""

    # Collect all unique params (by name), preserving order
    seen_names = set()
    all_params = []
    for decl in declarations:
        for p in decl['params']:
            if p['name'] not in seen_names:
                seen_names.add(p['name'])
                all_params.append(p)

    if not all_params:
        return ""

    lines = ["", "## 参数", "", "| 参数 | 方向 | 说明 |", "|------|------|------|"]
    for p in all_params:
        name = p['name']
        direction = p['direction']
        desc = p['desc']
        lines.append(f"| {name} | {direction} | {desc} |")

    return "\n".join(lines)


def enrich_note(note_path: Path, include_dir: str, dry_run: bool = False) -> str:
    """Enrich a single note file. Returns status string."""
    content = note_path.read_text(encoding="utf-8")

    # Skip already enriched notes
    if "## 签名" in content:
        return "skipped (already enriched)"

    # Parse frontmatter
    fm, _ = parse_frontmatter(content)
    sdk_source = fm.get("sdk_source", "")
    if not sdk_source:
        return "skipped (no sdk_source)"

    # Get API name from note filename (without .md)
    api_name = note_path.stem

    # Resolve header path
    header_path, _ = find_header_file(sdk_source, include_dir)

    if header_path is None:
        # Fallback: search by grep
        header_path = find_header_by_grep(api_name, include_dir)
        if header_path is None:
            return f"skipped (header not found: {sdk_source})"

    # Read header and extract declarations
    header_content = read_header(header_path)
    declarations = extract_declarations(header_content, api_name)

    if not declarations:
        return f"no declarations found in {os.path.basename(header_path)}"

    # Split note into parts
    frontmatter_block, body, related = split_note(content)

    # Build new sections
    sig_section = build_signature_section(declarations, api_name)
    params_section = build_params_section(declarations)

    # Assemble new content
    parts = []
    if frontmatter_block:
        parts.append(frontmatter_block)
    if body:
        parts.append(body)
    if sig_section:
        parts.append(sig_section)
    if params_section:
        parts.append(params_section)
    if related:
        parts.append(related)

    new_content = "\n".join(parts) + "\n"

    if dry_run:
        print(f"\n{'='*60}")
        print(f"[DRY RUN] {note_path}")
        print(f"{'='*60}")
        print(new_content[:2000])
        if len(new_content) > 2000:
            print(f"... (truncated, {len(new_content)} total chars)")
    else:
        note_path.write_text(new_content, encoding="utf-8")

    return f"enriched ({len(declarations)} overload(s))"


def main():
    parser = argparse.ArgumentParser(
        description="Enrich API notes with signatures from SDK headers"
    )
    parser.add_argument(
        "--notes-dir",
        default=DEFAULT_NOTES_DIR,
        help=f"Root notes directory (default: {DEFAULT_NOTES_DIR})",
    )
    parser.add_argument(
        "--include-dir",
        default=DEFAULT_INCLUDE_DIR,
        help=f"SDK include root (default: {DEFAULT_INCLUDE_DIR})",
    )
    parser.add_argument(
        "--api",
        help="Process only this API name (stem, no .md extension)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would be written without modifying files",
    )
    args = parser.parse_args()

    # Resolve notes dir relative to script location or cwd
    notes_dir = Path(args.notes_dir)
    if not notes_dir.is_absolute():
        # Try relative to repo root (two levels up from scripts/fusion_ops/)
        script_dir = Path(__file__).parent
        repo_root = script_dir.parent.parent
        notes_dir = repo_root / args.notes_dir

    if not notes_dir.exists():
        print(f"Error: notes directory not found: {notes_dir}", file=sys.stderr)
        sys.exit(1)

    # Collect note files
    if args.api:
        note_files = list(notes_dir.rglob(f"{args.api}.md"))
        if not note_files:
            print(f"Error: no notes found for API '{args.api}' in {notes_dir}", file=sys.stderr)
            sys.exit(1)
    else:
        note_files = sorted(notes_dir.rglob("*.md"))

    stats = {"enriched": 0, "skipped": 0, "no_decl": 0, "error": 0}

    for note_path in note_files:
        try:
            status = enrich_note(note_path, args.include_dir, dry_run=args.dry_run)
            rel = note_path.relative_to(notes_dir)
            print(f"  {rel}: {status}")
            if status.startswith("enriched"):
                stats["enriched"] += 1
            elif status.startswith("no declarations"):
                stats["no_decl"] += 1
            elif status.startswith("skipped"):
                stats["skipped"] += 1
        except Exception as e:
            rel = note_path.relative_to(notes_dir) if notes_dir in note_path.parents else note_path
            print(f"  {rel}: ERROR - {e}", file=sys.stderr)
            stats["error"] += 1

    print(f"\nSummary: {stats['enriched']} enriched, {stats['skipped']} skipped, "
          f"{stats['no_decl']} no_decl, {stats['error']} errors")


if __name__ == "__main__":
    main()
