"""
extract_cann_docs.py - Split large CANN API doc files into per-API section files.

Each API section (starting with a ##### heading like "##### 4.4.2.6.3 ReduceSum")
is written to output/cann_api_docs/{ApiName}.md.

Usage:
    python scripts/fusion_ops/extract_cann_docs.py
    python scripts/fusion_ops/extract_cann_docs.py --doc-dir docs/ascendc_dev_guide/04_API参考
    python scripts/fusion_ops/extract_cann_docs.py --output-dir output/cann_api_docs
"""

import argparse
import os
import re
import sys


# Matches lines like: ##### 4.4.2.1.1 Exp  or  ##### 4.5.1.1.1 Tanh
SECTION_RE = re.compile(r'^#####\s+[\d.]+\s+(.+)$')

# Strip parenthetical suffixes like "(ISASI)" from the name
PAREN_RE = re.compile(r'\s*\(.*?\)\s*$')


def parse_api_name(raw_name: str) -> str | None:
    """Return cleaned API name, or None if this section should be skipped."""
    name = raw_name.strip()
    # Strip trailing parenthetical suffix
    name = PAREN_RE.sub('', name).strip()
    # Skip sections where the name doesn't start with a capital letter
    if not name or not name[0].isupper():
        return None
    # Sanitize for use as a filename (remove characters unsafe on most filesystems)
    name = re.sub(r'[<>:"/\\|?*]', '_', name)
    return name


def extract_sections(filepath: str) -> dict[str, str]:
    """Parse a doc file and return {api_name: section_text} mapping."""
    sections: dict[str, str] = {}

    with open(filepath, encoding='utf-8') as fh:
        lines = fh.readlines()

    current_name: str | None = None
    current_lines: list[str] = []

    def flush():
        if current_name is not None and current_lines:
            sections[current_name] = ''.join(current_lines)

    for line in lines:
        m = SECTION_RE.match(line)
        if m:
            flush()
            api_name = parse_api_name(m.group(1))
            if api_name:
                current_name = api_name
                current_lines = [line]
            else:
                # Skip section - don't accumulate lines
                current_name = None
                current_lines = []
        else:
            if current_name is not None:
                current_lines.append(line)

    flush()
    return sections


def main():
    parser = argparse.ArgumentParser(
        description='Split CANN API doc files into per-API section files.'
    )
    parser.add_argument(
        '--doc-dir',
        default='docs/ascendc_dev_guide/04_API参考',
        help='Directory containing 04_基础API.md and 05_高阶API.md',
    )
    parser.add_argument(
        '--output-dir',
        default='output/cann_api_docs',
        help='Directory to write per-API .md files',
    )
    args = parser.parse_args()

    doc_dir = args.doc_dir
    output_dir = args.output_dir

    source_files = [
        os.path.join(doc_dir, '04_基础API.md'),
        os.path.join(doc_dir, '05_高阶API.md'),
    ]

    # Verify source files exist
    for f in source_files:
        if not os.path.isfile(f):
            print(f'ERROR: Source file not found: {f}', file=sys.stderr)
            sys.exit(1)

    os.makedirs(output_dir, exist_ok=True)

    # Process files in order; later file (高阶API) overrides duplicates
    all_sections: dict[str, str] = {}
    for filepath in source_files:
        print(f'Parsing {filepath} ...')
        sections = extract_sections(filepath)
        print(f'  Found {len(sections)} API sections')
        all_sections.update(sections)

    # Write output files
    written = 0
    for api_name, content in all_sections.items():
        out_path = os.path.join(output_dir, f'{api_name}.md')
        with open(out_path, 'w', encoding='utf-8') as fh:
            fh.write(content)
        written += 1

    print(f'\nDone. Wrote {written} API files to {output_dir}/')


if __name__ == '__main__':
    main()
