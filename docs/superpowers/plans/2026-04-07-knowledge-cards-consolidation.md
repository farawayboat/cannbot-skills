# 知识卡片体系整合 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 draft/ 技术文档拆分为原子知识卡片，扩展 compile_knowledge.py 支持 pattern×platform 多对多编译，更新所有 workflow 文件的知识消费路径。

**Architecture:** notes/knowledge_cards/ 和 notes/operator_cards/ 作为新的知识源，compile_knowledge.py 按 frontmatter 中的 patterns 列表分组编译到 compiled/knowledge_cards_{pattern}_{platform}.md。workflow 文件中的 draft 路径和旧 operator_cards 路径全部替换为 compiled 知识卡片路径。

**Tech Stack:** Python 3 (compile_knowledge.py), Markdown with YAML frontmatter, Obsidian-compatible wikilinks

---

### Task 1: 创建目录结构和 patterns 词表

**Files:**
- Create: `docs/knowledge/notes/knowledge_cards/_patterns.yaml`
- Create: `docs/knowledge/notes/operator_cards/.gitkeep`

- [ ] **Step 1: 创建 knowledge_cards 目录和 _patterns.yaml**

```bash
mkdir -p docs/knowledge/notes/knowledge_cards
mkdir -p docs/knowledge/notes/operator_cards
```

Write `docs/knowledge/notes/knowledge_cards/_patterns.yaml`:

```yaml
# 计算模式受控词表
# compile_knowledge.py 读取此文件，卡片 frontmatter 中的 patterns 值必须在此列表中
# 先粗后细，等卡片积累后再拆分子类
patterns:
  - elementwise         # 逐元素计算（单步/多步融合）
  - reduction           # 聚合操作（reduce_sum, reduce_max, ...）
  - transpose           # 数据重排（NCHW→NHWC, permute, ...）
  - normalization       # 归一化（LayerNorm, BatchNorm, Softmax, ...）
  - matmul              # 矩阵乘
  - quantization        # 量化/反量化
  - data_movement       # 纯搬运（pad, slice, concat, ...）
  - double_buffer       # 双缓冲流水（通用技巧）
  - memory_management   # UB 规划、内存对齐（通用技巧）
  - dtype_conversion    # 类型转换技巧（通用技巧）
  - tiling              # Tiling 策略（通用技巧）
```

- [ ] **Step 2: 创建 operator_cards 占位**

```bash
touch docs/knowledge/notes/operator_cards/.gitkeep
```

- [ ] **Step 3: Commit**

```bash
git add docs/knowledge/notes/knowledge_cards/_patterns.yaml docs/knowledge/notes/operator_cards/.gitkeep
git commit -m "feat: create knowledge_cards and operator_cards directories with patterns vocab"
```

---

### Task 2: 扩展 compile_knowledge.py — frontmatter 列表解析

**Files:**
- Modify: `scripts/fusion_ops/compile_knowledge.py:49-78` (parse_frontmatter)

- [ ] **Step 1: 写测试 — 验证列表解析**

Write `scripts/fusion_ops/tests/test_compile_knowledge.py`:

```python
#!/usr/bin/env python3
"""Tests for compile_knowledge.py frontmatter parsing extensions."""

import sys
from pathlib import Path

# Add parent dir to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from compile_knowledge import parse_frontmatter, parse_list_value


def test_parse_list_value_bracket_syntax():
    assert parse_list_value("[a, b, c]") == ["a", "b", "c"]


def test_parse_list_value_single():
    assert parse_list_value("reduction") == ["reduction"]


def test_parse_list_value_empty_brackets():
    assert parse_list_value("[]") == []


def test_parse_list_value_quoted():
    assert parse_list_value('[  "a" , "b" ]') == ["a", "b"]


def test_parse_list_value_single_quoted():
    assert parse_list_value("['a', 'b']") == ["a", "b"]


def test_frontmatter_with_patterns():
    text = """---
type: knowledge_card
platform: 950-regbase
verified: true
patterns: [reduction, double_buffer]
tags: [tiling, TQue]
---

# Some content
"""
    fields, body = parse_frontmatter(text)
    assert fields["type"] == "knowledge_card"
    assert fields["patterns"] == "[reduction, double_buffer]"
    assert "# Some content" in body


if __name__ == "__main__":
    test_parse_list_value_bracket_syntax()
    test_parse_list_value_single()
    test_parse_list_value_empty_brackets()
    test_parse_list_value_quoted()
    test_parse_list_value_single_quoted()
    test_frontmatter_with_patterns()
    print("All tests passed.")
```

- [ ] **Step 2: 运行测试，确认失败**

```bash
cd scripts/fusion_ops && python tests/test_compile_knowledge.py
```

Expected: `ImportError` — `parse_list_value` not defined yet.

- [ ] **Step 3: 实现 parse_list_value**

在 `scripts/fusion_ops/compile_knowledge.py` 的 `parse_frontmatter` 函数之后添加：

```python
def parse_list_value(raw: str) -> list[str]:
    """Parse a YAML-like list value: '[a, b, c]' → ['a', 'b', 'c'].

    Also handles single scalar values: 'reduction' → ['reduction'].
    """
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        if not inner:
            return []
        items = []
        for item in inner.split(","):
            item = item.strip()
            # Strip quotes
            if (item.startswith('"') and item.endswith('"')) or \
               (item.startswith("'") and item.endswith("'")):
                item = item[1:-1]
            if item:
                items.append(item)
        return items
    # Single scalar
    if raw:
        return [raw]
    return []
```

- [ ] **Step 4: 运行测试，确认通过**

```bash
cd scripts/fusion_ops && python tests/test_compile_knowledge.py
```

Expected: `All tests passed.`

- [ ] **Step 5: Commit**

```bash
git add scripts/fusion_ops/compile_knowledge.py scripts/fusion_ops/tests/test_compile_knowledge.py
git commit -m "feat: add parse_list_value for frontmatter list fields"
```

---

### Task 3: 扩展 compile_knowledge.py — patterns 词表加载和校验

**Files:**
- Modify: `scripts/fusion_ops/compile_knowledge.py`
- Modify: `scripts/fusion_ops/tests/test_compile_knowledge.py`

- [ ] **Step 1: 写测试 — 词表加载**

在 `scripts/fusion_ops/tests/test_compile_knowledge.py` 追加：

```python
import tempfile
import os


def test_load_patterns_vocab():
    with tempfile.TemporaryDirectory() as tmpdir:
        kc_dir = Path(tmpdir) / "knowledge_cards"
        kc_dir.mkdir()
        (kc_dir / "_patterns.yaml").write_text(
            "patterns:\n  - reduction\n  - elementwise\n  - tiling\n"
        )
        vocab = load_patterns_vocab(Path(tmpdir))
        assert vocab == {"reduction", "elementwise", "tiling"}


def test_load_patterns_vocab_missing_file():
    with tempfile.TemporaryDirectory() as tmpdir:
        vocab = load_patterns_vocab(Path(tmpdir))
        assert vocab == set()
```

更新 import 行：

```python
from compile_knowledge import parse_frontmatter, parse_list_value, load_patterns_vocab
```

更新 `__main__` 块追加：

```python
    test_load_patterns_vocab()
    test_load_patterns_vocab_missing_file()
```

- [ ] **Step 2: 运行测试，确认失败**

```bash
cd scripts/fusion_ops && python tests/test_compile_knowledge.py
```

Expected: `ImportError` — `load_patterns_vocab` not defined.

- [ ] **Step 3: 实现 load_patterns_vocab**

在 `scripts/fusion_ops/compile_knowledge.py` 的 `parse_list_value` 函数之后添加：

```python
def load_patterns_vocab(notes_dir: Path) -> set[str]:
    """Load allowed patterns from knowledge_cards/_patterns.yaml.

    Returns empty set if file not found.
    """
    vocab_path = notes_dir / "knowledge_cards" / "_patterns.yaml"
    if not vocab_path.exists():
        print(f"[WARN] Patterns vocab not found: {vocab_path}", file=sys.stderr)
        return set()

    text = vocab_path.read_text(encoding="utf-8")
    patterns = set()
    in_list = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("patterns:"):
            in_list = True
            continue
        if in_list:
            if stripped.startswith("- "):
                # Extract value, strip comments
                value = stripped[2:].split("#")[0].strip()
                if value:
                    patterns.add(value)
            elif stripped and not stripped.startswith("#"):
                # New top-level key, stop
                break
    return patterns
```

- [ ] **Step 4: 运行测试，确认通过**

```bash
cd scripts/fusion_ops && python tests/test_compile_knowledge.py
```

Expected: `All tests passed.`

- [ ] **Step 5: Commit**

```bash
git add scripts/fusion_ops/compile_knowledge.py scripts/fusion_ops/tests/test_compile_knowledge.py
git commit -m "feat: add load_patterns_vocab for controlled pattern taxonomy"
```

---

### Task 4: 扩展 compile_knowledge.py — knowledge_card 分组和编译

**Files:**
- Modify: `scripts/fusion_ops/compile_knowledge.py` (group_notes, compile_notes, get_output_filename)
- Modify: `scripts/fusion_ops/tests/test_compile_knowledge.py`

- [ ] **Step 1: 写集成测试 — knowledge_card 编译**

在 `scripts/fusion_ops/tests/test_compile_knowledge.py` 追加：

```python
from compile_knowledge import compile_notes, generate_api_index


def test_knowledge_card_compile_end_to_end():
    """Test that knowledge cards with patterns produce per-pattern compiled files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        notes_dir = Path(tmpdir) / "notes"
        output_dir = Path(tmpdir) / "compiled"
        notes_dir.mkdir()
        output_dir.mkdir()

        # Create patterns vocab
        kc_dir = notes_dir / "knowledge_cards"
        kc_dir.mkdir()
        (kc_dir / "_patterns.yaml").write_text(
            "patterns:\n  - reduction\n  - double_buffer\n  - tiling\n"
        )

        # Card 1: tagged with reduction + double_buffer
        (kc_dir / "reduce_tiling.md").write_text(
            "---\n"
            "type: knowledge_card\n"
            "platform: 950-regbase\n"
            "verified: true\n"
            "patterns: [reduction, double_buffer]\n"
            "tags: [tiling]\n"
            "---\n\n"
            "# Reduction Tiling\n\nContent about reduction.\n"
        )

        # Card 2: tagged with reduction only
        (kc_dir / "reduce_optimization.md").write_text(
            "---\n"
            "type: knowledge_card\n"
            "platform: 950-regbase\n"
            "verified: true\n"
            "patterns: [reduction]\n"
            "tags: [perf]\n"
            "---\n\n"
            "# Reduction Optimization\n\nOptimization content.\n"
        )

        # Card 3: unverified — should be skipped
        (kc_dir / "unverified_card.md").write_text(
            "---\n"
            "type: knowledge_card\n"
            "platform: 950-regbase\n"
            "verified: false\n"
            "patterns: [reduction]\n"
            "tags: [draft]\n"
            "---\n\n"
            "# Unverified\n\nShould not appear.\n"
        )

        compile_notes(notes_dir=notes_dir, output_dir=output_dir)

        # reduction file should have both cards
        reduction_file = output_dir / "knowledge_cards_reduction_950_regbase.md"
        assert reduction_file.exists(), "reduction compiled file missing"
        content = reduction_file.read_text()
        assert "Reduction Tiling" in content
        assert "Reduction Optimization" in content
        assert "Unverified" not in content

        # double_buffer file should have only card 1
        db_file = output_dir / "knowledge_cards_double_buffer_950_regbase.md"
        assert db_file.exists(), "double_buffer compiled file missing"
        db_content = db_file.read_text()
        assert "Reduction Tiling" in db_content
        assert "Reduction Optimization" not in db_content

        # tiling file should NOT exist (no cards tagged with tiling pattern)
        tiling_file = output_dir / "knowledge_cards_tiling_950_regbase.md"
        assert not tiling_file.exists(), "tiling file should not exist (no cards)"


def test_operator_card_not_compiled():
    """Test that operator_cards are NOT compiled into any output file."""
    with tempfile.TemporaryDirectory() as tmpdir:
        notes_dir = Path(tmpdir) / "notes"
        output_dir = Path(tmpdir) / "compiled"
        notes_dir.mkdir()
        output_dir.mkdir()

        kc_dir = notes_dir / "knowledge_cards"
        kc_dir.mkdir()
        (kc_dir / "_patterns.yaml").write_text("patterns:\n  - reduction\n")

        oc_dir = notes_dir / "operator_cards"
        oc_dir.mkdir()
        (oc_dir / "sample_permute.md").write_text(
            "---\n"
            "type: operator_card\n"
            "platform: 950-regbase\n"
            "verified: true\n"
            "knowledge_refs: [reduce_tiling]\n"
            "tags: [sample_permute]\n"
            "---\n\n"
            "# Sample Permute\n\nOperator card content.\n"
        )

        compile_notes(notes_dir=notes_dir, output_dir=output_dir)

        # No operator_cards compiled file should exist
        for f in output_dir.iterdir():
            assert "operator_card" not in f.name, f"Unexpected compiled file: {f.name}"
```

更新 import 行和 `__main__` 块。

- [ ] **Step 2: 运行测试，确认失败**

```bash
cd scripts/fusion_ops && python tests/test_compile_knowledge.py
```

Expected: FAIL — knowledge_card 类型没有映射，被 skip。

- [ ] **Step 3: 修改 compile_knowledge.py 的分组和编译逻辑**

修改 `group_notes` 函数，在原有逻辑基础上为 knowledge_card 按 pattern 展开：

```python
def group_notes(
    notes: list[tuple[Path, dict[str, str], str]],
    patterns_vocab: set[str] | None = None,
) -> dict[tuple[str, ...], list[tuple[Path, str]]]:
    """Group notes by (type, platform) or (type, pattern, platform) for knowledge_cards."""
    groups: dict[tuple[str, ...], list[tuple[Path, str]]] = {}
    for path, fields, body in notes:
        note_type = fields["type"].lower()
        platform = fields["platform"].lower()

        if note_type == "knowledge_card":
            # Expand by patterns
            raw_patterns = fields.get("patterns", "")
            note_patterns = parse_list_value(raw_patterns)
            for pattern in note_patterns:
                if patterns_vocab and pattern not in patterns_vocab:
                    print(
                        f"[WARN] Unknown pattern '{pattern}' in {path} — skipping this pattern",
                        file=sys.stderr,
                    )
                    continue
                key = ("knowledge_card", pattern, platform)
                groups.setdefault(key, []).append((path, body))
        elif note_type == "operator_card":
            # Operator cards are not compiled — skip
            continue
        else:
            # Existing logic: (type, platform)
            key = (note_type, platform)
            groups.setdefault(key, []).append((path, body))

    return groups
```

添加动态文件名函数：

```python
PLATFORM_SUFFIX_MAP = {
    "950-regbase": "950_regbase",
    "910b-membase": "910b_membase",
    "common": "common",
}


def get_output_filename(group_key: tuple[str, ...]) -> str | None:
    """Map a group key to an output filename.

    For knowledge_card: dynamic filename based on pattern + platform.
    For others: use static GROUP_TO_FILE mapping.
    """
    if group_key[0] == "knowledge_card":
        _, pattern, platform = group_key
        suffix = PLATFORM_SUFFIX_MAP.get(platform, platform.replace("-", "_"))
        return f"knowledge_cards_{pattern}_{suffix}.md"
    else:
        return GROUP_TO_FILE.get((group_key[0], group_key[1]))
```

修改 `compile_notes` 函数：将 `GROUP_TO_FILE.get(group_key)` 替换为 `get_output_filename(group_key)`，并传递 `patterns_vocab` 给 `group_notes`：

```python
def compile_notes(
    notes_dir: Path,
    output_dir: Path,
    dry_run: bool = False,
) -> None:
    """Main entry point: collect, group, and write compiled files."""
    notes = collect_notes(notes_dir)
    print(f"Found {len(notes)} verified note(s) in {notes_dir}")

    patterns_vocab = load_patterns_vocab(notes_dir)
    groups = group_notes(notes, patterns_vocab)

    expected_outputs: set[str] = set()

    written = 0
    skipped_unknown = 0

    for group_key, entries in sorted(groups.items()):
        filename = get_output_filename(group_key)
        if filename is None:
            print(
                f"[WARN] No output mapping for {group_key!r} "
                f"({len(entries)} note(s)) — skipping"
            )
            skipped_unknown += 1
            continue

        expected_outputs.add(filename)
        output_path = output_dir / filename
        content = build_compiled_content(group_key, entries)

        if dry_run:
            print(
                f"[DRY-RUN] Would write {output_path} "
                f"({len(entries)} note(s), {len(content)} bytes)"
            )
        else:
            output_dir.mkdir(parents=True, exist_ok=True)
            output_path.write_text(content, encoding="utf-8")
            print(f"  Wrote {output_path} ({len(entries)} note(s), {len(content)} bytes)")
            written += 1

    # Remove stale compiled files that carry the auto-generated header
    if not dry_run and output_dir.exists():
        for existing in sorted(output_dir.glob("*.md")):
            if existing.name not in expected_outputs:
                try:
                    first_line = existing.read_text(encoding="utf-8", errors="replace").split("\n", 1)[0]
                except OSError:
                    continue
                if first_line.strip() == AUTO_HEADER:
                    print(f"  Removed stale compiled file: {existing}")
                    existing.unlink()

    if dry_run:
        print(f"\nDry-run complete: {len(groups)} group(s) would be processed.")
    else:
        print(f"\nSummary: {written} file(s) written, {skipped_unknown} group(s) skipped (no mapping).")
```

Also update `build_compiled_content` to handle 3-element group_key tuples:

```python
def build_compiled_content(group_key: tuple[str, ...], entries: list[tuple[Path, str]]) -> str:
    """Build the full compiled file content for a group."""
    if len(group_key) == 3:
        note_type, pattern, platform = group_key
        header_comment = f"<!-- type={note_type} pattern={pattern} platform={platform} notes={len(entries)} -->"
    else:
        note_type, platform = group_key
        header_comment = f"<!-- type={note_type} platform={platform} notes={len(entries)} -->"

    lines = [AUTO_HEADER, "", header_comment, ""]

    for i, (path, body) in enumerate(entries):
        if i > 0:
            lines.append("")
            lines.append("---")
            lines.append("")
        lines.append(body)

    lines.append("")
    return "\n".join(lines)
```

- [ ] **Step 4: 运行测试，确认通过**

```bash
cd scripts/fusion_ops && python tests/test_compile_knowledge.py
```

Expected: `All tests passed.`

- [ ] **Step 5: 运行现有 compile 确认无回归**

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/compile_knowledge.py --dry-run
```

Expected: 现有 api/pitfall/hardware 的输出不变，无新 warning（notes/knowledge_cards/ 尚无卡片文件）。

- [ ] **Step 6: Commit**

```bash
git add scripts/fusion_ops/compile_knowledge.py scripts/fusion_ops/tests/test_compile_knowledge.py
git commit -m "feat: extend compile_knowledge.py for knowledge_card pattern×platform compilation"
```

---

### Task 5: 路径一致性检查脚本

**Files:**
- Create: `scripts/fusion_ops/tests/test_knowledge_paths.py`

这个脚本在每次修改 workflow 或 CLAUDE.md 后运行，确保路径引用正确、无残留旧路径。

- [ ] **Step 1: 写测试脚本**

Write `scripts/fusion_ops/tests/test_knowledge_paths.py`:

```python
#!/usr/bin/env python3
"""Path consistency checks for knowledge card system.

Validates that workflow files and CLAUDE.md reference correct paths
and don't contain stale references to old knowledge locations.

Run after any workflow or CLAUDE.md modification:
  python scripts/fusion_ops/tests/test_knowledge_paths.py
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent

WORKFLOW_DIR = REPO_ROOT / "teams" / "ascendc-fusion-ops-team" / "references" / "workflows"
CLAUDE_MD = REPO_ROOT / "teams" / "ascendc-fusion-ops-team" / "CLAUDE.md"
PATTERNS_YAML = REPO_ROOT / "docs" / "knowledge" / "notes" / "knowledge_cards" / "_patterns.yaml"

# Files to check
WORKFLOW_FILES = [
    WORKFLOW_DIR / "new_operator.md",
    WORKFLOW_DIR / "kernel_direct_invoke.md",
    WORKFLOW_DIR / "modify_operator.md",
]

errors: list[str] = []


def load_patterns_vocab() -> set[str]:
    """Load patterns from _patterns.yaml."""
    if not PATTERNS_YAML.exists():
        errors.append(f"MISSING: {PATTERNS_YAML}")
        return set()
    patterns = set()
    for line in PATTERNS_YAML.read_text().splitlines():
        stripped = line.strip()
        if stripped.startswith("- "):
            value = stripped[2:].split("#")[0].strip()
            if value:
                patterns.add(value)
    return patterns


def check_no_stale_operator_cards(path: Path, text: str):
    """Check no references to old operator_cards/algorithms or operator_cards/templates paths."""
    for i, line in enumerate(text.splitlines(), 1):
        if "operator_cards/algorithms" in line or "operator_cards/templates" in line:
            errors.append(f"STALE PATH: {path}:{i} — old operator_cards reference: {line.strip()[:80]}")


def check_no_platform_draft_dir_variable(path: Path, text: str):
    """Check no PLATFORM_DRAFT_DIR variable references (except in P3 sub-agent blocks)."""
    in_p3_block = False
    for i, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        # Detect P3 sub-agent block (structure/conventions — allowed to use draft)
        if "子 agent P3" in stripped or "sub-agent P3" in stripped:
            in_p3_block = True
        # Reset at next sub-agent or section header
        if in_p3_block and (
            re.match(r"^#{1,4}\s", stripped)
            or ("子 agent P4" in stripped)
            or ("sub-agent P4" in stripped)
        ):
            in_p3_block = False

        if "PLATFORM_DRAFT_DIR" in line and not in_p3_block:
            # Allow in variable definition comments that explain it's removed
            if "删除" in line or "不再" in line or "removed" in line.lower():
                continue
            errors.append(
                f"STALE VAR: {path}:{i} — PLATFORM_DRAFT_DIR outside P3 block: {stripped[:80]}"
            )


def check_knowledge_card_patterns_valid(path: Path, text: str, vocab: set[str]):
    """Check that knowledge_cards_{PATTERN}_ references use valid pattern names."""
    # Match literal pattern names in compiled paths (not {PATTERN} placeholders)
    for i, line in enumerate(text.splitlines(), 1):
        for m in re.finditer(r"knowledge_cards_(\w+)_(?:950_regbase|910b_membase|common)", line):
            pattern = m.group(1)
            if pattern not in vocab:
                errors.append(
                    f"UNKNOWN PATTERN: {path}:{i} — '{pattern}' not in _patterns.yaml: {line.strip()[:80]}"
                )


def check_claude_md_has_knowledge_cards():
    """Check CLAUDE.md references the new knowledge_cards paths."""
    if not CLAUDE_MD.exists():
        errors.append(f"MISSING: {CLAUDE_MD}")
        return
    text = CLAUDE_MD.read_text()
    if "notes/knowledge_cards/" not in text:
        errors.append("MISSING REF: CLAUDE.md does not mention notes/knowledge_cards/")
    if "notes/operator_cards/" not in text:
        errors.append("MISSING REF: CLAUDE.md does not mention notes/operator_cards/")


def check_workflow_has_knowledge_cards(path: Path, text: str):
    """Check workflow files reference compiled knowledge cards in their resource-gathering sections."""
    if "knowledge_cards_{PATTERN}" not in text and "knowledge_cards_" not in text:
        errors.append(f"MISSING REF: {path.name} does not reference compiled knowledge_cards")


def main():
    vocab = load_patterns_vocab()

    all_files = WORKFLOW_FILES + [CLAUDE_MD]
    for path in all_files:
        if not path.exists():
            errors.append(f"MISSING: {path}")
            continue
        text = path.read_text()

        check_no_stale_operator_cards(path, text)
        check_no_platform_draft_dir_variable(path, text)
        if vocab:
            check_knowledge_card_patterns_valid(path, text, vocab)

    check_claude_md_has_knowledge_cards()
    for path in WORKFLOW_FILES:
        if path.exists():
            check_workflow_has_knowledge_cards(path, path.read_text())

    if errors:
        print(f"FAIL: {len(errors)} issue(s) found:\n")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)
    else:
        print("PASS: All path consistency checks passed.")
        sys.exit(0)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 运行测试，确认能检测到当前的旧路径**

```bash
python scripts/fusion_ops/tests/test_knowledge_paths.py
```

Expected: FAIL — 当前 workflow 文件仍有旧的 `operator_cards/algorithms` 引用和 `PLATFORM_DRAFT_DIR` 变量。这证明脚本能捕获问题。

记录输出的 issue 数量，后续 Task 修改后逐步减少直到全部 PASS。

- [ ] **Step 3: Commit**

```bash
git add scripts/fusion_ops/tests/test_knowledge_paths.py
git commit -m "test: add path consistency checker for knowledge card system"
```

---

### Task 6: 创建示例知识卡片并验证 compile 端到端

**Files:**
- Create: `docs/knowledge/notes/knowledge_cards/tiling_checklist_950.md`
- Create: `docs/knowledge/notes/knowledge_cards/tiling_checklist_910b.md`

选两个最简单的 draft 文件（`tiling_checklist.md`）做首批迁移，验证完整流程。

- [ ] **Step 1: Read draft 源文件**

```bash
# Read both platform versions
cat docs/knowledge/draft/950/tiling_checklist.md
cat docs/knowledge/draft/910b/tiling_checklist.md
```

- [ ] **Step 2: 拆分为知识卡片**

以 950 版本为例，Write `docs/knowledge/notes/knowledge_cards/tiling_checklist_950.md`：

```markdown
---
type: knowledge_card
platform: 950-regbase
verified: true
patterns: [tiling]
tags: [tiling, checklist, 检查项]
---

# Tiling Checklist (ascend950 regbase)

{从 draft/950/tiling_checklist.md 提取的完整内容，去掉旧的 HTML 注释 metadata}
```

同理 Write `docs/knowledge/notes/knowledge_cards/tiling_checklist_910b.md`（platform 改为 `910b-membase`）。

- [ ] **Step 3: 运行 compile，验证产出**

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/compile_knowledge.py
```

Expected output includes:
```
  Wrote .../compiled/knowledge_cards_tiling_950_regbase.md (1 note(s), ...)
  Wrote .../compiled/knowledge_cards_tiling_910b_membase.md (1 note(s), ...)
```

- [ ] **Step 4: 验证 compiled 文件内容**

```bash
head -20 docs/knowledge/compiled/knowledge_cards_tiling_950_regbase.md
```

Expected: auto-generated header + tiling checklist content.

- [ ] **Step 5: 确认现有 compiled 文件无回归**

```bash
# Check existing files still present and unchanged
ls docs/knowledge/compiled/pitfalls_*.md docs/knowledge/compiled/hardware_*.md docs/knowledge/compiled/api_whitelist_*.md
```

- [ ] **Step 6: Commit**

```bash
git add docs/knowledge/notes/knowledge_cards/tiling_checklist_950.md docs/knowledge/notes/knowledge_cards/tiling_checklist_910b.md docs/knowledge/compiled/knowledge_cards_tiling_*.md
git commit -m "feat: first knowledge cards (tiling_checklist) — validate compile pipeline"
```

---

### Task 7: 迁移 operator_cards

**Files:**
- Create: `docs/knowledge/notes/operator_cards/dynamic_mx_quant.md`
- Create: `docs/knowledge/notes/operator_cards/elewise_membase_template.md`

- [ ] **Step 1: Read 现有 draft operator_cards**

```bash
cat docs/knowledge/draft/operator_cards/algorithms/dynamic_mx_quant.md
cat docs/knowledge/draft/operator_cards/templates/elewise_membase.md
```

- [ ] **Step 2: 加 frontmatter 迁移 dynamic_mx_quant**

Write `docs/knowledge/notes/operator_cards/dynamic_mx_quant.md`：

```markdown
---
type: operator_card
platform: 950-regbase
verified: true
knowledge_refs: []
tags: [dynamic_mx_quant, quantization, MX, FP4, FP8]
---

{原 dynamic_mx_quant.md 的完整内容}
```

- [ ] **Step 3: 加 frontmatter 迁移 elewise_membase 模板**

Write `docs/knowledge/notes/operator_cards/elewise_membase_template.md`：

```markdown
---
type: operator_card
platform: 910b-membase
verified: true
knowledge_refs: []
tags: [template, elementwise, membase]
---

{原 elewise_membase.md 的完整内容}
```

- [ ] **Step 4: 运行 compile 确认 operator_cards 不产出 compiled 文件**

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/compile_knowledge.py --dry-run
```

Expected: 无 `operator_card` 相关输出（operator_card 被跳过）。

- [ ] **Step 5: Commit**

```bash
git add docs/knowledge/notes/operator_cards/
git commit -m "feat: migrate operator cards to notes/operator_cards/ with frontmatter"
```

---

### Task 8: 更新 new_operator.md workflow

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`

- [ ] **Step 1: 更新 Step 2.1a 资料搜集路径**

在 `new_operator.md` 中找到 Step 2.1a 的 MasterAgent 直读列表（约 line 96-102），替换为：

旧：
```
- N 张算法卡片: docs/knowledge/operator_cards/algorithms/{name}.md（reference_algorithm_cards 有多少读多少）
- 1 张模板卡片: docs/knowledge/operator_cards/templates/{reference_template_card}.md
- 无算法卡片时：主 agent 去 ops-* 读源码按 TEMPLATE.md 生成卡片
```

新：
```
- 知识卡片（按算子计算模式）: `{COMPILED_DIR}/knowledge_cards_{PATTERN}_{PLATFORM_SUFFIX}.md`（按需多个，{PATTERN} 由 spec 分析出的计算模式决定）
- 知识卡片（通用）: `{COMPILED_DIR}/knowledge_cards_{PATTERN}_common.md`（如存在）
- 算子卡片（参考算子）: `docs/knowledge/notes/operator_cards/{ref_op}.md`（如存在，按需单读）
```

- [ ] **Step 2: 更新子 Agent P4 Tiling 策略源**

找到 P4 的 Task prompt（约 line 146-155），替换文档路径：

旧：
```
文档路径: {PLATFORM_DRAFT_DIR}/tiling_strategies.md, {PLATFORM_DRAFT_DIR}/tiling_pattern_{matched_pattern}.md, {PLATFORM_DRAFT_DIR}/tiling_checklist.md
```

新：
```
文档路径: {COMPILED_DIR}/knowledge_cards_tiling_{PLATFORM_SUFFIX}.md, {COMPILED_DIR}/knowledge_cards_{matched_pattern}_{PLATFORM_SUFFIX}.md
如有 common 版本也读: {COMPILED_DIR}/knowledge_cards_tiling_common.md, {COMPILED_DIR}/knowledge_cards_{matched_pattern}_common.md
```

- [ ] **Step 3: 更新 Step 3.1a 知识注入模板**

找到 Step 3.1a 的知识注入模板（约 line 267-284），在已有 `## 必读陷阱` 之后追加：

```
## 知识卡片参考
{从 compiled/knowledge_cards_{PATTERN}_{PLATFORM_SUFFIX}.md 提取的代码模板和已知陷阱}
{从 compiled/knowledge_cards_{PATTERN}_common.md 提取的通用技巧（如存在）}
```

- [ ] **Step 4: 更新 Step 4.6 调试注入模板**

找到 Step 4.6 的知识注入模板（约 line 584-598），在已有条目之后追加：

```
## 知识卡片（相关模式）
{compiled/knowledge_cards_{PATTERN}_{PLATFORM_SUFFIX}.md 全文}
{compiled/knowledge_cards_{PATTERN}_common.md 全文（如存在）}
```

- [ ] **Step 5: 删除所有 PLATFORM_DRAFT_DIR 引用**

搜索 `new_operator.md` 中所有 `PLATFORM_DRAFT_DIR` 引用。除 P3（算子结构规范 — coding_conventions.md 和 op_structure_guide 仍在 draft）外，替换为 compiled 知识卡片路径。P3 保留 draft 引用（这些不是知识卡片）。

- [ ] **Step 6: 删除 `> 变量说明` 中的 PLATFORM_DRAFT_DIR 定义**

找到变量说明注释块（约 line 104），删除 `PLATFORM_DRAFT_DIR` 行。仅保留 `COMPILED_DIR` 和 `PLATFORM_SUFFIX`。

注意：P3 子 agent 仍需读 draft 中的结构规范文件，在 P3 的 Task prompt 中直接写完整路径（如 `docs/knowledge/draft/950/op_structure_guide_regbase.md`），不再使用变量。

- [ ] **Step 7: 运行路径一致性检查（增量验证）**

```bash
python scripts/fusion_ops/tests/test_knowledge_paths.py
```

Expected: new_operator.md 相关的 STALE PATH / STALE VAR 错误消失。其他 workflow 文件的错误暂时还在（后续 Task 修复）。

- [ ] **Step 8: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/new_operator.md
git commit -m "feat: update new_operator.md to consume compiled knowledge cards"
```

---

### Task 9: 更新 kernel_direct_invoke.md workflow

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md`

- [ ] **Step 1: 更新 D2 Step A 资料搜集路径**

找到 D2 Step A 的 MasterAgent 直读列表（约 line 120-127），做与 Task 8 Step 1 完全一致的替换：

旧：
```
- N 张算法卡片: `docs/knowledge/operator_cards/algorithms/{name}.md`（reference_algorithm_cards 有多少读多少）
- 1 张模板卡片: `docs/knowledge/operator_cards/templates/{reference_template_card}.md`
- 无算法卡片时：主 agent 去 ops-* 读源码按 TEMPLATE.md 生成卡片
```

新：
```
- 知识卡片（按算子计算模式）: `{COMPILED_DIR}/knowledge_cards_{PATTERN}_{PLATFORM_SUFFIX}.md`（按需多个）
- 知识卡片（通用）: `{COMPILED_DIR}/knowledge_cards_{PATTERN}_common.md`（如存在）
- 算子卡片（参考算子）: `docs/knowledge/notes/operator_cards/{ref_op}.md`（如存在）
```

- [ ] **Step 2: 更新 D2 子 Agent P4 Tiling 策略源**

与 Task 8 Step 2 完全一致的替换。

- [ ] **Step 3: 更新 D5 知识注入模板**

找到 D5 的知识注入模板（约 line 322-340），在已有 `## 必读陷阱` 之后追加：

```
## 知识卡片参考
{从 compiled/knowledge_cards_{PATTERN}_{PLATFORM_SUFFIX}.md 提取的代码模板和已知陷阱}
```

- [ ] **Step 4: 更新 D7.1 调试注入**

找到 D7.1 精度调试循环的知识注入部分，追加知识卡片注入（与 Task 8 Step 4 同）。

- [ ] **Step 5: 删除 PLATFORM_DRAFT_DIR 引用**

搜索所有 `PLATFORM_DRAFT_DIR` 引用，按 Task 8 Step 5 同样规则处理（P3 保留，其余替换）。

删除前置变量表中的 `PLATFORM_DRAFT_DIR` 行（约 line 44）。

- [ ] **Step 6: 更新 D5 sub-agent 补充资料路径**

找到 D5 Task prompt 后面的"sub-agent 可自行 Read 以下补充资料"列表（约 line 393-396），将 `{PLATFORM_DRAFT_DIR}` 替换为具体 draft 路径：

```
- `docs/knowledge/draft/{platform}/coding_conventions.md`
- `docs/knowledge/draft/{platform}/api_reference_host.md`
- `docs/knowledge/draft/{platform}/regbase/api_reference.md`（ascend950）或 `docs/knowledge/draft/{platform}/api_reference.md`（ascend910b）
```

这些是编码规范和 API 参考，不是知识卡片，保留在 draft 中。

- [ ] **Step 7: 运行路径一致性检查**

```bash
python scripts/fusion_ops/tests/test_knowledge_paths.py
```

Expected: kernel_direct_invoke.md 相关错误消失。

- [ ] **Step 8: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
git commit -m "feat: update kernel_direct_invoke.md to consume compiled knowledge cards"
```

---

### Task 10: 更新 modify_operator.md workflow

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/modify_operator.md`

- [ ] **Step 1: Read 完整文件**

```bash
cat teams/ascendc-fusion-ops-team/references/workflows/modify_operator.md
```

- [ ] **Step 2: 更新 Step 2.1 知识读取**

找到 Step 2.1 的知识读取说明（引用 new_operator.md § 2.1a），补充知识卡片路径说明：

在现有"与新建模式 Step 2.1a 相同"的引用后追加一行：
```
注意：new_operator.md § 2.1a 已更新为读取 compiled/knowledge_cards_{PATTERN}_{PLATFORM_SUFFIX}.md（替代旧的 operator_cards/ 和 draft/ 路径），本流程随之变更。
```

- [ ] **Step 3: 搜索并替换所有 PLATFORM_DRAFT_DIR 引用**

按 Task 8 同规则。

- [ ] **Step 4: 运行路径一致性检查**

```bash
python scripts/fusion_ops/tests/test_knowledge_paths.py
```

Expected: modify_operator.md 相关错误消失。

- [ ] **Step 5: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/modify_operator.md
git commit -m "feat: update modify_operator.md to consume compiled knowledge cards"
```

---

### Task 11: 更新 CLAUDE.md 和重新生成 agent.md

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/CLAUDE.md`
- Regenerate: via `python scripts/fusion_ops/gen_agent_md.py`

- [ ] **Step 1: 更新 CLAUDE.md 项目资源表**

找到"项目资源"表格，更新算子卡片行：

旧：
```
| 算子目录 | `teams/ascendc-fusion-ops-team/references/operator_catalog.json` | 694 个算子的结构化元数据 |
```

该行不变。找到"文档与知识"行后追加：

```
| 知识卡片 | `docs/knowledge/notes/knowledge_cards/` | 可复用技术模式（按 pattern×platform 编译到 compiled/） |
| 算子卡片 | `docs/knowledge/notes/operator_cards/` | 具体算子实现方案（按需单读，不编译） |
```

- [ ] **Step 2: 更新知识注入路径说明**

找到"知识库路径约定"部分（`COMPILED_DIR` / `PLATFORM_SUFFIX` 说明），在已有条目后追加：

```
  - 知识卡片：`{COMPILED_DIR}/knowledge_cards_{PATTERN}_{PLATFORM_SUFFIX}.md`（PATTERN 由算子计算模式决定，可多个）
  - 知识卡片（通用）：`{COMPILED_DIR}/knowledge_cards_{PATTERN}_common.md`（如存在）
  - 算子卡片：直接 Read `docs/knowledge/notes/operator_cards/{name}.md`（不通过 compiled/）
```

- [ ] **Step 3: 删除旧 operator_cards 路径引用**

搜索 CLAUDE.md 中 `operator_cards/algorithms` 和 `operator_cards/templates` 引用，删除或替换。

- [ ] **Step 4: 重新生成 agent.md**

```bash
python scripts/fusion_ops/gen_agent_md.py
```

- [ ] **Step 5: 验证 agent.md 更新**

```bash
grep "knowledge_cards" teams/ascendc-fusion-ops-team/agent.md
```

Expected: 新的知识卡片路径出现在 agent.md 中。

- [ ] **Step 6: 运行路径一致性检查（全量 PASS）**

```bash
python scripts/fusion_ops/tests/test_knowledge_paths.py
```

Expected: `PASS: All path consistency checks passed.` — 所有 workflow + CLAUDE.md 修改完毕，全部检查通过。如有 FAIL，修复后重新运行。

- [ ] **Step 7: Commit**

```bash
git add teams/ascendc-fusion-ops-team/CLAUDE.md teams/ascendc-fusion-ops-team/agent.md
git commit -m "feat: update CLAUDE.md and agent.md with knowledge cards paths"
```

---

### Task 12: 批量拆分 draft 文件为知识卡片

**Files:**
- Create: ~60-80 个 `docs/knowledge/notes/knowledge_cards/*.md` 文件
- Run: `python scripts/fusion_ops/compile_knowledge.py`

这是最大的 Task，按平台分批执行。每个 draft 文件的拆分逻辑：

1. Read draft 文件
2. 按 `## ` 标题拆分为独立知识点
3. 每个知识点写为一张卡片（frontmatter + 内容）
4. 不适合做知识卡片的内容留在 draft

- [ ] **Step 1: 拆分 910b draft 文件**

按以下映射执行（每个文件 Read → 拆分 → Write 卡片）：

| 源文件 | 产出卡片（文件名） | patterns |
|--------|-------------------|----------|
| `draft/910b/tiling_pattern_reduction.md` | `tiling_pattern_reduction_910b.md` | `[reduction, tiling]` |
| `draft/910b/tiling_pattern_norm.md` | `tiling_pattern_norm_910b.md` | `[normalization, tiling]` |
| `draft/910b/tiling_pattern_loss.md` | `tiling_pattern_loss_910b.md` | `[reduction, tiling]` |
| `draft/910b/tiling_pattern_interpolation.md` | `tiling_pattern_interpolation_910b.md` | `[data_movement, tiling]` |
| `draft/910b/tiling_pattern_index.md` | `tiling_pattern_index_910b.md` | `[data_movement, tiling]` |
| `draft/910b/tiling_strategies.md` | `tiling_strategies_910b.md` | `[tiling]` |
| `draft/910b/kernel_code_patterns.md` | 按 Category 拆多张 | 各异 |
| `draft/910b/performance_patterns.md` | 按技巧拆多张 | 各异 |
| `draft/910b/reduce_kernel_patterns.md` | `reduce_kernel_patterns_910b.md` | `[reduction]` |
| `draft/910b/reduction_optimization.md` | `reduction_optimization_910b.md` | `[reduction]` |

所有卡片：`type: knowledge_card`, `platform: 910b-membase`, `verified: false`（首批标 false，后续人工验证改 true）。

- [ ] **Step 2: 拆分 950 draft 文件**

与 Step 1 同理，platform 改为 `950-regbase`。额外处理 950 特有的 `regbase/` 子目录文件。

- [ ] **Step 3: 拆分 common draft 文件**

| 源文件 | 处理 |
|--------|------|
| `draft/common/performance_patterns_shared.md` | → 知识卡片，platform: common |
| `draft/common/operator_classification.md` | → 知识卡片，patterns: [tiling]，platform: common |
| `draft/common/ascendc_programming_guide.md` | 留 draft（通用编程指南，不是模式卡片） |
| `draft/common/process_cards.md` | 留 draft（流程文档） |
| `draft/common/hook_interface.md` | 留 draft（接口文档） |
| `draft/common/repo_cmake_conventions.md` | 留 draft（构建规范） |
| `draft/common/requirements_question_checklist.md` | 留 draft（流程文档） |

- [ ] **Step 4: 运行 compile 验证所有卡片**

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/compile_knowledge.py
```

验证：
- 无 `[WARN] Unknown pattern` 输出
- compiled/ 下生成了 knowledge_cards_{pattern}_{platform}.md 文件
- 现有 api/pitfall/hardware 文件不变

- [ ] **Step 5: Commit**

```bash
git add docs/knowledge/notes/knowledge_cards/ docs/knowledge/compiled/knowledge_cards_*.md
git commit -m "feat: batch split draft files into knowledge cards and compile"
```

---

### Task 13: 清理旧路径和验证

**Files:**
- Delete: `docs/knowledge/operator_cards/` (旧根级目录)
- Verify: 全流程

- [ ] **Step 1: 删除旧 operator_cards 根目录**

```bash
rm -rf docs/knowledge/operator_cards/
```

- [ ] **Step 2: 运行路径一致性检查**

```bash
python scripts/fusion_ops/tests/test_knowledge_paths.py
```

Expected: `PASS: All path consistency checks passed.` — Task 5 写的检查脚本覆盖了旧路径残留、PLATFORM_DRAFT_DIR 残留、pattern 词表一致性、CLAUDE.md 引用完整性。如有 FAIL，修复后重新运行直到 PASS。

- [ ] **Step 3: 验证 compile 完整运行**

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/compile_knowledge.py
```

- [ ] **Step 4: 验证 validate_op.py 无影响**

```bash
# validate_op.py 不依赖知识库路径，但确认无报错
python scripts/fusion_ops/validate_op.py --help
```

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "chore: remove old operator_cards dir, verify no stale path references"
```
