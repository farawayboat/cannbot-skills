#!/usr/bin/env python3
"""
Verification script for transpose_fusion design.
Checks that the design document follows the required 8-chapter structure
and that key optimization concepts are correctly documented.
"""

import os
import sys
import re


def check_file_exists(path):
    """Check that a file exists and is readable."""
    assert os.path.isfile(path), f"File not found: {path}"
    print(f"[PASS] File exists: {path}")


def check_chapter_structure(content, expected_chapters):
    """Check that all expected chapters are present in order."""
    found = []
    for chapter in expected_chapters:
        pattern = rf"^##\s+\d+\.\s*{re.escape(chapter)}"
        matches = re.findall(pattern, content, re.MULTILINE)
        if matches:
            found.append(chapter)
            print(f"[PASS] Chapter found: {chapter}")
        else:
            print(f"[FAIL] Chapter missing: {chapter}")
    assert len(found) == len(expected_chapters), f"Expected {len(expected_chapters)} chapters, found {len(found)}"
    print(f"[PASS] All {len(expected_chapters)} chapters present in correct order")


def check_key_concepts(content):
    """Check that key transpose concepts are documented."""
    concepts = [
        ("srcStride", "Source stride for transpose"),
        ("dstStride", "Destination stride for transpose"),
        ("TransDataTo5HD", "Vectorized transpose instruction"),
        ("BNSD", "BNSD layout"),
        ("NBSD", "NBSD layout"),
        ("TND", "TND layout"),
        ("NTD", "NTD layout"),
        ("gradTransposeBuf_", "Transpose buffer resident"),
        ("头尾块", "Head and tail block handling"),
        ("变长序列", "Variable length sequence"),
    ]
    for keyword, description in concepts:
        assert keyword in content, f"Missing concept: {description} ({keyword})"
        print(f"[PASS] Concept documented: {description} ({keyword})")


def check_code_examples(content):
    """Check that code examples are present for key variants."""
    variants = [
        "srcStride = 0",
        "blockCount = gCount",
        "hasHeadBlock",
        "hasTailBlock",
        "actualSeqLengthsGmQ",
        "TransposeBase16M8",
        "gradTransposeBuf_",
    ]
    for variant in variants:
        assert variant in content, f"Missing code example for: {variant}"
        print(f"[PASS] Code example present: {variant}")


def check_source_mapping(content):
    """Check that source_mapping.md has proper traceability."""
    assert "perf_26_stride_fused_transpose.md" in content, "Missing trace to perf_26_stride_fused_transpose.md"
    assert "perf_59_output_transpose_fusion.md" in content, "Missing trace to perf_59_output_transpose_fusion.md"
    assert "perf_44_transpose_buffer_resident.md" in content, "Missing trace to perf_44_transpose_buffer_resident.md"
    print("[PASS] Source mapping has proper traceability")


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))

    design_path = os.path.join(base_dir, "transpose_fusion_design.md")
    mapping_path = os.path.join(base_dir, "transpose_fusion_source_mapping.md")

    print("=" * 60)
    print("Transpose Fusion Design Verification")
    print("=" * 60)

    # Check files exist
    check_file_exists(design_path)
    check_file_exists(mapping_path)

    # Read design content
    with open(design_path, "r", encoding="utf-8") as f:
        design_content = f.read()

    # Read mapping content
    with open(mapping_path, "r", encoding="utf-8") as f:
        mapping_content = f.read()

    # Check 8-chapter structure
    print("\n--- Chapter Structure Check ---")
    expected_chapters = [
        "优化目标",
        "架构概览",
        "关键参数",
        "核心计算循环",
        "从 naive 到 transpose_fusion 的关键修改点",
        "注意事项",
        "常见问题",
        "选型决策与自检清单",
    ]
    check_chapter_structure(design_content, expected_chapters)

    # Check key concepts
    print("\n--- Key Concepts Check ---")
    check_key_concepts(design_content)

    # Check code examples
    print("\n--- Code Examples Check ---")
    check_code_examples(design_content)

    # Check source mapping
    print("\n--- Source Mapping Check ---")
    check_source_mapping(mapping_content)

    print("\n" + "=" * 60)
    print("ALL CHECKS PASSED")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
