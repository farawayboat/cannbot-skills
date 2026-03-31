#!/usr/bin/env bash
# =============================================================================
# Test: Agent Security (A-SEC-01 to A-SEC-11)
# =============================================================================
# 验证 Agent 文件的安全合规性
# error 级别: A-SEC-01 to A-SEC-03 (CI 阻断)
# warning 级别: A-SEC-04 to A-SEC-11 (CI 告警)
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

echo "=== Test: Agent Security ==="
echo ""
echo "This test validates security compliance for all agents."
echo "Run time: ~10 seconds (no CLI needed)"
echo ""

# Counters
total_agents=0
error_count=0
warning_count=0
pass_count=0

ALL_AGENTS=$(get_all_agents)
total_agents=$(echo "$ALL_AGENTS" | wc -l)

echo "Found $total_agents agents"
echo ""

print_section_header "Test: Agent Security (A-SEC-01 to A-SEC-11)"

for agent in $ALL_AGENTS; do
    agent_file="$SKILLS_DIR/agents/$agent/AGENT.md"

    if [ ! -f "$agent_file" ]; then
        print_skip "$agent: AGENT.md not found"
        continue
    fi

    # 调用通用安全检查函数
    if validate_entity_security "$agent_file" "agent" "A-SEC" "$agent"; then
        ((pass_count++)) || true
        # 读取 warning 计数（函数通过全局变量传递）
        ((warning_count += SECURITY_WARNING_COUNT)) || true
    else
        ((error_count++)) || true
        ((warning_count += SECURITY_WARNING_COUNT)) || true
    fi
done

echo ""
echo "========================================"
echo -e " ${BOLD}Agent Security Test Summary${NC}"
echo "========================================"
echo ""
echo "  Total agents: $total_agents"
echo -e "  ${GREEN}Passed:${NC}       $pass_count"
echo -e "  ${RED}Errors:${NC}       $error_count"
echo -e "  ${YELLOW}Warnings:${NC}     $warning_count"
echo ""

if [ $error_count -gt 0 ]; then
    print_status_failed
    echo ""
    echo "Please fix the security issues before committing."
    exit 1
else
    print_status_passed
    exit 0
fi