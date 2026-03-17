#!/usr/bin/env bash
# =============================================================================
# Test: Agent Content (Unified)
# =============================================================================
# Tests specific content for all agents in one place.
# Structure tests are in test-structure.sh
#
# Exit codes:
#   0 - All checks passed
#   1 - At least one check failed
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

echo "=== Test: Agent Content (Unified) ==="
echo ""
echo "This test verifies specific content for all agents."
echo "Run time: ~30 seconds (no CLI needed)"
echo ""

# Counters for tracking results
pass_count=0
fail_count=0

# ============================================
# ascendc-ops-architect
# ============================================
echo "--- ascendc-ops-architect ---"

agent_file="$SKILLS_DIR/agents/ascendc-ops-architect/AGENT.md"
if [ -f "$agent_file" ]; then
    # Check for requirement analysis scene
    if grep -qE "场景.*需求|requirement.*analysis|需求分析" "$agent_file"; then
        echo "  [PASS] Has requirement analysis scene"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing requirement analysis scene"
        ((fail_count++)) || true
    fi

    # Check for design scene
    if grep -qE "场景.*设计|design.*scene|方案设计" "$agent_file"; then
        echo "  [PASS] Has design scene"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing design scene"
        ((fail_count++)) || true
    fi

    # Check for core principles
    if grep -qE "核心原则|Core Principles" "$agent_file"; then
        echo "  [PASS] Has core principles section"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing core principles section"
        ((fail_count++)) || true
    fi

    # Check for output definitions
    if grep -qE "REQUIREMENT_ANALYSIS|需求分析.*文档|DETAILED_DESIGN|详细设计" "$agent_file"; then
        echo "  [PASS] Has output definitions"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing output definitions"
        ((fail_count++)) || true
    fi

    # Check for interview mode
    if grep -qE "Interview|AskUserQuestion|提问|ask" "$agent_file"; then
        echo "  [PASS] Has interview mode guidance"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing interview mode guidance"
        ((fail_count++)) || true
    fi
else
    echo "  [SKIP] Agent file not found"
fi

echo ""

# ============================================
# ascendc-ops-developer
# ============================================
echo "--- ascendc-ops-developer ---"

agent_file="$SKILLS_DIR/agents/ascendc-ops-developer/AGENT.md"
if [ -f "$agent_file" ]; then
    # Check for implementation scene
    if grep -qE "场景.*实现|implementation.*scene|编码|开发" "$agent_file"; then
        echo "  [PASS] Has implementation scene"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing implementation scene"
        ((fail_count++)) || true
    fi

    # Check for workflow steps
    if grep -qE "步骤|step|流程|workflow" "$agent_file"; then
        echo "  [PASS] Has workflow steps"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing workflow steps"
        ((fail_count++)) || true
    fi

    # Check for testing guidance
    if grep -qE "测试|test|验证|verify" "$agent_file"; then
        echo "  [PASS] Has testing guidance"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing testing guidance"
        ((fail_count++)) || true
    fi
else
    echo "  [SKIP] Agent file not found"
fi

echo ""

# ============================================
# ascendc-ops-tester
# ============================================
echo "--- ascendc-ops-tester ---"

agent_file="$SKILLS_DIR/agents/ascendc-ops-tester/AGENT.md"
if [ -f "$agent_file" ]; then
    # Check for test design scene
    if grep -qE "场景.*测试|test.*scene|用例|case" "$agent_file"; then
        echo "  [PASS] Has test design scene"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing test design scene"
        ((fail_count++)) || true
    fi

    # Check for test types
    if grep -qE "UT|ST|单元测试|集成测试|功能测试" "$agent_file"; then
        echo "  [PASS] Covers multiple test types"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing test types coverage"
        ((fail_count++)) || true
    fi

    # Check for coverage guidance
    if grep -qE "覆盖|coverage|边界|boundary" "$agent_file"; then
        echo "  [PASS] Has coverage guidance"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing coverage guidance"
        ((fail_count++)) || true
    fi

    # Check for test report output
    if grep -qE "报告|report|结果|result" "$agent_file"; then
        echo "  [PASS] Has test report output"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing test report output"
        ((fail_count++)) || true
    fi
else
    echo "  [SKIP] Agent file not found"
fi

echo ""

# ============================================
# ascendc-ops-reviewer
# ============================================
echo "--- ascendc-ops-reviewer ---"

agent_file="$SKILLS_DIR/agents/ascendc-ops-reviewer/AGENT.md"
if [ -f "$agent_file" ]; then
    # Check for review criteria
    if grep -qE "标准|criteria|检查|check|规范" "$agent_file"; then
        echo "  [PASS] Has review criteria"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing review criteria"
        ((fail_count++)) || true
    fi

    # Check for security review
    if grep -qE "安全|security|漏洞|vulnerability" "$agent_file"; then
        echo "  [PASS] Has security review guidance"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing security review guidance"
        ((fail_count++)) || true
    fi

    # Check for review output format
    if grep -qE "报告|report|输出|output|建议|suggestion" "$agent_file"; then
        echo "  [PASS] Has review output format"
        ((pass_count++)) || true
    else
        echo "  [FAIL] Missing review output format"
        ((fail_count++)) || true
    fi
else
    echo "  [SKIP] Agent file not found"
fi

echo ""

# ============================================
# Summary
# ============================================
echo "========================================"
echo " Agent Content Test Summary"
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