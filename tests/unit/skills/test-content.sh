#!/usr/bin/env bash
# =============================================================================
# Test: Skill Content (Unified)
# =============================================================================
# Tests specific content for all skills in one place.
# Structure tests are in test-structure.sh
#
# Exit codes:
#   0 - All checks passed
#   1 - At least one check failed
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

echo "=== Test: Skill Content (Unified) ==="
echo ""
echo "This test verifies specific content for all skills."
echo "Run time: ~30 seconds (no CLI needed)"
echo ""

# Counters for tracking results
pass_count=0
fail_count=0

# ============================================
# Knowledge Skills Content Tests
# ============================================
echo "--- Knowledge Skills ---"
echo ""

# ascendc-custom-op-enhance
skill_file="$SKILLS_DIR/skills/ascendc-custom-op-enhance/SKILL.md"
if [ -f "$skill_file" ]; then
    echo "Testing: ascendc-custom-op-enhance"
    if grep -qE "核心能力|Core Capabilities|示例|example" "$skill_file"; then
        echo "  [PASS] Has core capabilities/examples"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing core capabilities/examples section"
        ((fail_count++)) || true
    fi
fi

# ascendc-npu-arch
skill_file="$SKILLS_DIR/skills/ascendc-npu-arch/SKILL.md"
if [ -f "$skill_file" ]; then
    echo "Testing: ascendc-npu-arch"
    if grep -qE "Ascend910B|Ascend910_93|Ascend950|arch32|arch35" "$skill_file"; then
        echo "  [PASS] Contains chip architecture references"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing chip architecture references"
        ((fail_count++)) || true
    fi
fi

# ascendc-api-best-practices
skill_file="$SKILLS_DIR/skills/ascendc-api-best-practices/SKILL.md"
if [ -f "$skill_file" ]; then
    echo "Testing: ascendc-api-best-practices"
    if grep -qE "DataCopy|Reduce|Pipeline|Buffer|搬运" "$skill_file"; then
        echo "  [PASS] Contains API references"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing API references"
        ((fail_count++)) || true
    fi
fi

# ascendc-operator-kernel-design
skill_file="$SKILLS_DIR/skills/ascendc-operator-kernel-design/SKILL.md"
if [ -f "$skill_file" ]; then
    echo "Testing: ascendc-operator-kernel-design"
    if grep -qE "Tiling|切分|核函数|Kernel|设计" "$skill_file"; then
        echo "  [PASS] Contains kernel design references"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing kernel design references"
        ((fail_count++)) || true
    fi
fi

# ascendc-coding-standards
skill_file="$SKILLS_DIR/skills/ascendc-coding-standards/SKILL.md"
if [ -f "$skill_file" ]; then
    echo "Testing: ascendc-coding-standards"
    if grep -qE "安全|safety|memory|pointer|规范|validation" "$skill_file"; then
        echo "  [PASS] Contains safety/coding guidelines"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing safety guidelines"
        ((fail_count++)) || true
    fi
fi

# ascendc-docs-search
skill_file="$SKILLS_DIR/skills/ascendc-docs-search/SKILL.md"
if [ -f "$skill_file" ]; then
    echo "Testing: ascendc-docs-search"
    if grep -qE "文档|document|搜索|search|索引|index" "$skill_file"; then
        echo "  [PASS] Contains docs search guidance"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing docs search guidance"
        ((fail_count++)) || true
    fi
fi

# ascendc-stc-design
skill_file="$SKILLS_DIR/skills/ascendc-stc-design/SKILL.md"
if [ -f "$skill_file" ]; then
    echo "Testing: ascendc-stc-design"
    if grep -qE "测试|test|用例|case|ST" "$skill_file"; then
        echo "  [PASS] Contains test design guidance"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing test design guidance"
        ((fail_count++)) || true
    fi
fi

echo ""

# ============================================
# Debug Skills Content Tests
# ============================================
echo "--- Debug Skills ---"
echo ""

# ascendc-runtime-debug
skill_file="$SKILLS_DIR/skills/ascendc-runtime-debug/SKILL.md"
if [ -f "$skill_file" ]; then
    echo "Testing: ascendc-runtime-debug"
    if grep -qE "运行时|runtime|错误|error|调试|debug|plog|161|361|561" "$skill_file"; then
        echo "  [PASS] Contains runtime debug guidance"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing runtime debug guidance"
        ((fail_count++)) || true
    fi
fi

# ascendc-precision-debug
skill_file="$SKILLS_DIR/skills/ascendc-precision-debug/SKILL.md"
if [ -f "$skill_file" ]; then
    echo "Testing: ascendc-precision-debug"
    if grep -qE "精度|precision|误差|error|对比|compare|FP16|FP32" "$skill_file"; then
        echo "  [PASS] Contains precision debug guidance"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing precision debug guidance"
        ((fail_count++)) || true
    fi
fi

# ascendc-perf-analysis
skill_file="$SKILLS_DIR/skills/ascendc-perf-analysis/SKILL.md"
if [ -f "$skill_file" ]; then
    echo "Testing: ascendc-perf-analysis"
    if grep -qE "性能|performance|优化|optimize|瓶颈|bottleneck|msprof|cannsim" "$skill_file"; then
        echo "  [PASS] Contains performance analysis guidance"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing performance guidance"
        ((fail_count++)) || true
    fi
fi

# ascendc-env-check
skill_file="$SKILLS_DIR/skills/ascendc-env-check/SKILL.md"
if [ -f "$skill_file" ]; then
    echo "Testing: ascendc-env-check"
    if grep -qE "环境|env|检查|check|npu-smi|CANN" "$skill_file"; then
        echo "  [PASS] Contains env check guidance"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing env check guidance"
        ((fail_count++)) || true
    fi
fi

echo ""

# ============================================
# Tool Skills Content Tests
# ============================================
echo "--- Tool Skills ---"
echo ""

# ascendc-kernel-develop-workflow
skill_file="$SKILLS_DIR/skills/ascendc-kernel-develop-workflow/SKILL.md"
if [ -f "$skill_file" ]; then
    echo "Testing: ascendc-kernel-develop-workflow"
    if grep -qE "阶段|phase|工作流|workflow|环境|设计|实现|测试" "$skill_file"; then
        echo "  [PASS] Contains workflow phases"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing workflow phases"
        ((fail_count++)) || true
    fi
fi

# ascendc-ut-develop
skill_file="$SKILLS_DIR/skills/ascendc-ut-develop/SKILL.md"
if [ -f "$skill_file" ]; then
    echo "Testing: ascendc-ut-develop"
    if grep -qE "UT|单元测试|unit.*test|测试|test" "$skill_file"; then
        echo "  [PASS] Contains UT development guidance"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing UT guidance"
        ((fail_count++)) || true
    fi
fi

# ascendc-task-focus
skill_file="$SKILLS_DIR/skills/ascendc-task-focus/SKILL.md"
if [ -f "$skill_file" ]; then
    echo "Testing: ascendc-task-focus"
    if grep -qE "任务|task|专注|focus|检查|check" "$skill_file"; then
        echo "  [PASS] Contains task focus guidance"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing task focus guidance"
        ((fail_count++)) || true
    fi
fi

# cann-simulator
skill_file="$SKILLS_DIR/skills/cann-simulator/SKILL.md"
if [ -f "$skill_file" ]; then
    echo "Testing: cann-simulator"
    if grep -qE "cannsim|simulator|模拟|仿真" "$skill_file"; then
        echo "  [PASS] Contains simulator guidance"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing simulator guidance"
        ((fail_count++)) || true
    fi
fi

echo ""

# ============================================
# Summary
# ============================================
echo "========================================"
echo " Skill Content Test Summary"
echo "========================================"
echo ""
echo "  Passed: $pass_count"
echo "  Failed: $fail_count"
echo ""

if [ $fail_count -gt 0 ]; then
    echo "STATUS: FAILED"
    echo ""
    echo "Please fix the failed content checks above."
    exit 1
else
    echo "STATUS: PASSED"
    exit 0
fi