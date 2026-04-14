#!/usr/bin/env python3
"""
convert_agent_frontmatter.py

Convert agent .md files from OpenCode frontmatter format to Claude Code format.

OpenCode frontmatter fields:
    name, description, mode, skills, permission, ...

Claude Code allowed frontmatter fields:
    name, description, model, tools, skills, permissionMode

Conversion rules:
    - Keep: name, description, model, tools, skills, permissionMode
    - Drop: mode, permission, and any other unknown fields
    - If `model` is missing, inject `model: inherit`
    - Body content is preserved as-is

Usage:
    convert_agent_frontmatter.py <source.md> <dest.md>
    convert_agent_frontmatter.py --in-place <file.md> [<file.md> ...]
    convert_agent_frontmatter.py --check <file.md>    # exit 0 if already Claude-Code format
"""

import argparse
import re
import sys
from pathlib import Path

# Fields that Claude Code recognizes in agent frontmatter
CLAUDE_CODE_ALLOWED = {"name", "description", "model", "tools", "skills", "permissionMode"}


def split_frontmatter(text: str):
    """Split a markdown file into (frontmatter_text, body_text).

    Returns (None, text) if no frontmatter block is found.
    """
    if not text.startswith("---\n") and not text.startswith("---\r\n"):
        return None, text

    # Find the closing --- delimiter
    lines = text.splitlines(keepends=True)
    if len(lines) < 2:
        return None, text

    closing_idx = None
    for i in range(1, len(lines)):
        if lines[i].rstrip("\r\n") == "---":
            closing_idx = i
            break

    if closing_idx is None:
        return None, text

    frontmatter = "".join(lines[1:closing_idx])
    body = "".join(lines[closing_idx + 1:])
    return frontmatter, body


def parse_simple_yaml(fm: str) -> dict:
    """Parse a limited YAML subset used in agent frontmatter.

    Supports:
        key: value
        key: "quoted value"
        key:
          - list item 1
          - list item 2
        key:
          sub_key: sub_value

    Returns a flat dict where nested block values are stored as raw strings.
    Unknown structures are kept as raw strings so we can at least detect them.
    """
    result = {}
    lines = fm.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Skip blank lines and comments
        if not stripped or stripped.startswith("#"):
            i += 1
            continue

        # Only process top-level keys (no leading whitespace)
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*)$", line)
        if not m:
            i += 1
            continue

        key, rest = m.group(1), m.group(2).strip()

        if rest:
            # Inline value
            result[key] = rest
            i += 1
        else:
            # Block value: collect subsequent indented lines
            block_lines = []
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if nxt.strip() == "":
                    block_lines.append(nxt)
                    i += 1
                    continue
                if nxt.startswith(" ") or nxt.startswith("\t"):
                    block_lines.append(nxt)
                    i += 1
                else:
                    break
            # Detect empty block (key followed by nothing meaningful)
            non_empty = [ln for ln in block_lines if ln.strip()]
            if non_empty:
                result[key] = "\n".join(block_lines).rstrip()
            else:
                # Empty block - treat as null
                result[key] = None

    return result


def quote_description(value: str) -> str:
    """Serialize a description value back to YAML.

    Preserves multi-line `description: |` blocks and quoted strings.
    """
    if value is None:
        return '""'
    v = value.strip()
    # Multi-line block scalar — preserve as-is
    if v.startswith("|"):
        return v
    # Already quoted
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        return v
    # Single-line string: leave unquoted if safe, otherwise quote
    if any(ch in v for ch in [":", "#", "\n"]):
        escaped = v.replace('"', '\\"')
        return f'"{escaped}"'
    return v


def convert_frontmatter(fm_text: str) -> tuple[str, list[str]]:
    """Convert OpenCode frontmatter text to Claude Code format.

    Returns (new_frontmatter_text, list_of_dropped_fields).
    """
    parsed = parse_simple_yaml(fm_text)

    dropped = []
    kept = {}

    for key, value in parsed.items():
        if key in CLAUDE_CODE_ALLOWED:
            kept[key] = value
        else:
            dropped.append(key)

    # Inject model: inherit if missing
    if "model" not in kept:
        kept["model"] = "inherit"

    # Serialize back in a canonical order
    order = ["name", "description", "model", "tools", "skills", "permissionMode"]
    out_lines = []
    for key in order:
        if key not in kept:
            continue
        value = kept[key]
        if key == "description":
            serialized = quote_description(str(value) if value is not None else "")
            if serialized.startswith("|"):
                # Multi-line block
                out_lines.append(f"{key}: {serialized}")
            else:
                out_lines.append(f"{key}: {serialized}")
        elif value is None:
            out_lines.append(f"{key}:")
        elif isinstance(value, str) and ("\n" in value or value.lstrip().startswith("- ") or value.lstrip().startswith("read:") or ":" in value.lstrip()[:20]):
            # Preserve multi-line blocks (e.g. tools list, skills list)
            out_lines.append(f"{key}:\n{value}")
        else:
            out_lines.append(f"{key}: {value}")

    return "\n".join(out_lines) + "\n", dropped


def is_already_claude_code(fm_text: str) -> bool:
    """Check if frontmatter only contains Claude Code allowed fields."""
    parsed = parse_simple_yaml(fm_text)
    unknown = [k for k in parsed if k not in CLAUDE_CODE_ALLOWED]
    return len(unknown) == 0


def convert_file(src: Path, dst: Path, verbose: bool = True) -> tuple[bool, list[str]]:
    """Convert a single file.

    Returns (changed, dropped_fields).
    """
    text = src.read_text(encoding="utf-8")
    fm, body = split_frontmatter(text)

    if fm is None:
        if verbose:
            print(f"  [skip] No frontmatter: {src}", file=sys.stderr)
        if src != dst:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(text, encoding="utf-8")
        return False, []

    new_fm, dropped = convert_frontmatter(fm)
    new_text = f"---\n{new_fm}---\n{body}"

    # Only write if content differs
    if dst.exists() and dst.read_text(encoding="utf-8") == new_text:
        return False, dropped

    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(new_text, encoding="utf-8")
    return True, dropped


def main():
    parser = argparse.ArgumentParser(
        description="Convert agent frontmatter from OpenCode to Claude Code format"
    )
    parser.add_argument("--in-place", action="store_true",
                        help="Overwrite files in place instead of requiring dest")
    parser.add_argument("--check", action="store_true",
                        help="Exit 0 if already Claude Code format, 1 otherwise. No writes.")
    parser.add_argument("--quiet", "-q", action="store_true",
                        help="Suppress per-file output")
    parser.add_argument("files", nargs="+",
                        help="Source file(s), or src + dst pair if neither --in-place nor --check")
    args = parser.parse_args()

    if args.check:
        # Pure check mode
        all_ok = True
        for f in args.files:
            p = Path(f)
            text = p.read_text(encoding="utf-8")
            fm, _ = split_frontmatter(text)
            if fm is None:
                if not args.quiet:
                    print(f"[skip] {f}: no frontmatter")
                continue
            if is_already_claude_code(fm):
                if not args.quiet:
                    print(f"[ok]   {f}")
            else:
                parsed = parse_simple_yaml(fm)
                unknown = [k for k in parsed if k not in CLAUDE_CODE_ALLOWED]
                print(f"[bad]  {f}: contains {unknown}")
                all_ok = False
        sys.exit(0 if all_ok else 1)

    if args.in_place:
        changed_count = 0
        for f in args.files:
            p = Path(f)
            changed, dropped = convert_file(p, p, verbose=not args.quiet)
            if changed:
                changed_count += 1
                if not args.quiet:
                    msg = f"[converted] {f}"
                    if dropped:
                        msg += f" (dropped: {', '.join(dropped)})"
                    print(msg)
            elif not args.quiet:
                print(f"[unchanged] {f}")
        sys.exit(0)

    # src -> dst mode
    if len(args.files) != 2:
        parser.error("src/dst mode requires exactly 2 file arguments")
    src = Path(args.files[0])
    dst = Path(args.files[1])
    changed, dropped = convert_file(src, dst, verbose=not args.quiet)
    if not args.quiet:
        if changed:
            msg = f"[converted] {src} -> {dst}"
            if dropped:
                msg += f" (dropped: {', '.join(dropped)})"
            print(msg)
        else:
            print(f"[unchanged] {dst}")
    sys.exit(0)


if __name__ == "__main__":
    main()
