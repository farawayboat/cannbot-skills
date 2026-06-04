#!/usr/bin/env bash
# -----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# -----------------------------------------------------------------------------------------------------------
# =============================================================================
# Test: Dependency Graph Integrity
# =============================================================================
# Validates cross-references between marketplace.json, plugin.json, AGENTS.md,
# and agent .md files.
#
# Rules tested:
# - DG-01: marketplace.json skills paths exist
# - DG-02: marketplace.json dependencies valid
# - DG-03: plugin.json agents paths exist
# - DG-04: plugin.json dependencies valid
# - DG-05: AGENTS.md skills references exist
# - DG-06: Agent .md skills references exist
# - DG-07: Orphaned skills detection (warn)
# - DG-08: Orphaned agents detection (warn)
# - DG-09: Circular dependency detection
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../lib/test-helpers.sh"

echo "=== Test: Dependency Graph Integrity ==="
echo ""
echo "Validates cross-references between marketplace.json, plugin.json,"
echo "AGENTS.md, and agent .md files."
echo "Run time: ~5 seconds (no CLI needed)"
echo ""

DEPENDENCY_VALIDATOR="$LIB_DIR/dependency_validator.py"

if [ ! -f "$DEPENDENCY_VALIDATOR" ]; then
    print_error "dependency_validator.py not found: $DEPENDENCY_VALIDATOR"
    exit 1
fi

print_section_header "Dependency Graph Validation (DG-01 to DG-09)"

tmp=$(mktemp)
exit_code=0
python3 "$DEPENDENCY_VALIDATOR" "$SKILLS_DIR" > "$tmp" 2>&1 || exit_code=$?

error_count=0
warn_count=0
summary_skills=0
summary_agents=0

while IFS= read -r line; do
    [ -z "$line" ] && continue

    if echo "$line" | grep -q '"summary"'; then
        summary_skills=$(echo "$line" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('summary',{}).get('total_skills',0))" 2>/dev/null || echo "0")
        summary_agents=$(echo "$line" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('summary',{}).get('total_agents',0))" 2>/dev/null || echo "0")
        continue
    fi

    level=$(echo "$line" | python3 -c "import json,sys; print(json.load(sys.stdin).get('level',''))" 2>/dev/null || echo "")
    rule=$(echo "$line" | python3 -c "import json,sys; print(json.load(sys.stdin).get('rule',''))" 2>/dev/null || echo "")
    msg=$(echo "$line" | python3 -c "import json,sys; print(json.load(sys.stdin).get('msg',''))" 2>/dev/null || echo "")

    case "$level" in
        error)
            ((error_count++)) || true
            print_error "${rule}: ${msg}"
            ;;
        warn)
            ((warn_count++)) || true
            print_warn "${rule}: ${msg}"
            ;;
    esac
done < "$tmp"

rm -f "$tmp"

echo ""
echo "========================================"
echo -e " ${BOLD}Dependency Graph Test Summary${NC}"
echo "========================================"
echo ""
echo "  Total skills:     $summary_skills"
echo "  Total agents:     $summary_agents"
echo -e "  Errors:           ${RED}$error_count${NC}"
echo -e "  Warnings:         ${YELLOW}$warn_count${NC}"
echo ""

if [ $error_count -gt 0 ]; then
    print_status_failed
    echo ""
    echo "Please fix the broken dependency references."
    exit 1
else
    print_status_passed
    exit 0
fi
