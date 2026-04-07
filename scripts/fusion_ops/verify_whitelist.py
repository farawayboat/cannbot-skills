#!/usr/bin/env python3
"""verify_whitelist.py - Validate api_whitelist.md entries against real SDK headers.

Usage:
    python scripts/fusion_ops/verify_whitelist.py \\
        --whitelist docs/knowledge/950/regbase/api_whitelist.md \\
        --include-dir /home/developer/Ascend/cann-9.0.0/ascend-toolkit/latest/asc/include \\
        --format text

Exit codes:
    0  - all extracted APIs confirmed in headers
    1  - one or more APIs not found in headers
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Known non-API identifiers to skip (types, macros, concepts, not functions)
# ---------------------------------------------------------------------------
SKIP_IDENTIFIERS = {
    "LocalTensor",
    "GlobalTensor",
    "TPipe",
    "TQue",
    "TBuf",
    "MaskMergeMode",
    "QuePosition",
    "TilingData",
    "TilingKey",
    "OpDag",
    "ElewiseBaseTiling",
    "VECIN",
    "VECOUT",
    "GM_ADDR",
    "AscendC",
}

# ---------------------------------------------------------------------------
# Extraction helpers
# ---------------------------------------------------------------------------

# Match backtick-quoted tokens that look like API/function names:
# - Start with uppercase letter
# - Followed by alphanumeric or underscore
# - Optionally followed by template args, function call parens, :: qualifiers, etc.
# We extract just the base name (up to the first `<`, `(`, or `:`)
_BACKTICK_RE = re.compile(r"`([^`]+)`")
_API_NAME_RE = re.compile(r"^([A-Z][A-Za-z0-9_]+)")


def extract_apis_from_markdown(md_path: str) -> List[Tuple[str, int]]:
    """Return list of (api_name, line_number) deduplicated by name (first occurrence)."""
    seen: Dict[str, int] = {}  # name -> line_number

    with open(md_path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            for match in _BACKTICK_RE.finditer(line):
                token = match.group(1).strip()
                # Extract leading PascalCase/UpperCase identifier
                name_match = _API_NAME_RE.match(token)
                if not name_match:
                    continue
                name = name_match.group(1)
                if name in SKIP_IDENTIFIERS:
                    continue
                if name not in seen:
                    seen[name] = lineno

    # Return sorted by first occurrence line
    return sorted(seen.items(), key=lambda x: x[1])


# ---------------------------------------------------------------------------
# Header search helpers
# ---------------------------------------------------------------------------

def find_api_in_headers(api_name: str, include_dir: str) -> List[str]:
    """
    Search for `api_name(` or standalone `api_name` in .h files under include_dir.
    Returns list of "file:lineno:snippet" strings (at most 5 hits).
    Uses grep for performance across 727 files.
    """
    # Pattern: word boundary + api_name + optional whitespace + opening paren
    # We use two passes: first strict (function declaration), then loose (any mention)
    patterns = [
        rf"\b{re.escape(api_name)}\s*(",  # function call/decl pattern
    ]

    results: List[str] = []
    for pattern in patterns:
        try:
            proc = subprocess.run(
                [
                    "grep",
                    "-r",
                    "-n",
                    "--include=*.h",
                    "-m", "5",       # max 5 matches per file
                    "-P",            # Perl regex for \b
                    pattern,
                    include_dir,
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                for line in proc.stdout.strip().splitlines()[:5]:
                    results.append(line)
                break  # found with strict pattern, no need for loose
        except subprocess.TimeoutExpired:
            results.append(f"<timeout searching for {api_name}>")
            break
        except FileNotFoundError:
            # grep not available, fall back to Python search
            results = _python_search(api_name, include_dir)
            break

    # If strict pattern found nothing, try loose (any occurrence)
    if not results:
        try:
            proc = subprocess.run(
                [
                    "grep",
                    "-r",
                    "-n",
                    "--include=*.h",
                    "-m", "3",
                    "-w",            # whole word
                    api_name,
                    include_dir,
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                for line in proc.stdout.strip().splitlines()[:3]:
                    results.append(line)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            pass

    return results


def _python_search(api_name: str, include_dir: str) -> List[str]:
    """Pure-Python fallback for environments without grep."""
    pattern = re.compile(rf"\b{re.escape(api_name)}\s*\(")
    results: List[str] = []
    for h_file in Path(include_dir).rglob("*.h"):
        try:
            with open(h_file, "r", encoding="utf-8", errors="ignore") as f:
                for lineno, line in enumerate(f, start=1):
                    if pattern.search(line):
                        snippet = line.strip()[:120]
                        results.append(f"{h_file}:{lineno}:{snippet}")
                        if len(results) >= 5:
                            return results
        except OSError:
            continue
    return results


# ---------------------------------------------------------------------------
# Main verification logic
# ---------------------------------------------------------------------------

def verify(
    whitelist_path: str,
    include_dir: str,
    fmt: str = "text",
    fix: bool = False,
) -> int:
    """Run verification. Returns exit code (0=all ok, 1=some not found)."""

    if not os.path.isfile(whitelist_path):
        print(f"ERROR: whitelist file not found: {whitelist_path}", file=sys.stderr)
        return 2

    if not os.path.isdir(include_dir):
        print(f"ERROR: include directory not found: {include_dir}", file=sys.stderr)
        return 2

    apis = extract_apis_from_markdown(whitelist_path)
    if not apis:
        print("WARNING: no API names extracted from whitelist.", file=sys.stderr)
        return 0

    confirmed: List[Dict] = []
    not_found: List[Dict] = []

    total = len(apis)
    for idx, (api_name, src_line) in enumerate(apis, start=1):
        if fmt == "text":
            print(f"[{idx:3d}/{total}] Checking {api_name!r} ...", end="", flush=True)

        hits = find_api_in_headers(api_name, include_dir)

        entry = {
            "name": api_name,
            "whitelist_line": src_line,
        }

        if hits:
            entry["hits"] = hits
            confirmed.append(entry)
            if fmt == "text":
                # Show first hit concisely
                first = hits[0]
                # Shorten absolute path for display
                short = first.replace(include_dir, "$INCLUDE")
                print(f"  OK  -> {short[:100]}")
        else:
            not_found.append(entry)
            if fmt == "text":
                print("  NOT FOUND")

    # ------------------------------------------------------------------
    # Output report
    # ------------------------------------------------------------------
    if fmt == "json":
        report = {
            "whitelist": whitelist_path,
            "include_dir": include_dir,
            "total": total,
            "confirmed_count": len(confirmed),
            "not_found_count": len(not_found),
            "confirmed": confirmed,
            "not_found": not_found,
        }
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print()
        print("=" * 70)
        print(f"SUMMARY: {total} APIs extracted from whitelist")
        print(f"  Confirmed (found in headers): {len(confirmed)}")
        print(f"  NOT FOUND:                    {len(not_found)}")
        print()
        if not_found:
            print("NOT FOUND APIs:")
            for entry in not_found:
                print(f"  - {entry['name']}  (whitelist line {entry['whitelist_line']})")
        else:
            print("All APIs confirmed in SDK headers.")

    # ------------------------------------------------------------------
    # Optional --fix: append verification comments to the md file
    # ------------------------------------------------------------------
    if fix:
        _apply_fix(whitelist_path, confirmed, not_found)

    return 0 if not not_found else 1


def _apply_fix(whitelist_path: str, confirmed: List[Dict], not_found: List[Dict]) -> None:
    """Append a verification status section to the whitelist markdown."""
    confirmed_names = {e["name"] for e in confirmed}
    not_found_names = {e["name"]: e for e in not_found}

    with open(whitelist_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Remove any previous verification block
    marker = "\n<!-- @verified -->"
    if marker in content:
        content = content[: content.index(marker)]

    lines = [
        "",
        "<!-- @verified -->",
        "## Verification Status (auto-generated by verify_whitelist.py)",
        "",
        f"- **Confirmed**: {len(confirmed_names)} APIs found in SDK headers",
        f"- **Not found**: {len(not_found_names)} APIs NOT found in SDK headers",
        "",
    ]

    if not_found_names:
        lines.append("### APIs not found in SDK headers")
        lines.append("")
        for name in sorted(not_found_names):
            lines.append(f"- `{name}` — NOT FOUND (line {not_found_names[name]['whitelist_line']})")
        lines.append("")

    new_content = content + "\n".join(lines) + "\n"

    with open(whitelist_path, "w", encoding="utf-8") as f:
        f.write(new_content)

    print(f"\n[fix] Updated {whitelist_path} with verification status.")


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main() -> None:
    default_include = os.path.join(
        os.environ.get("ASCEND_HOME_PATH", "/home/developer/Ascend/cann-9.0.0"),
        "ascend-toolkit/latest/asc/include",
    )

    parser = argparse.ArgumentParser(
        description="Verify api_whitelist.md entries against CANN SDK header files."
    )
    parser.add_argument(
        "--whitelist",
        required=True,
        help="Path to api_whitelist.md file",
    )
    parser.add_argument(
        "--include-dir",
        default=default_include,
        help=(
            f"Path to CANN SDK include directory "
            f"(default: $ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include, "
            f"currently: {default_include})"
        ),
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text)",
    )
    parser.add_argument(
        "--fix",
        action="store_true",
        help="Append verification status comments to the whitelist md file",
    )

    args = parser.parse_args()
    sys.exit(verify(args.whitelist, args.include_dir, args.format, args.fix))


if __name__ == "__main__":
    main()
