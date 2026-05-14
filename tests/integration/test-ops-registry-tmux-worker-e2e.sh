#!/usr/bin/env bash
# =============================================================================
# Integration Test: ops-registry-invoke tmux worker E2E
# =============================================================================
# Starts a real tmux worker that generates blackbox/whitebox branch evidence,
# runs the workflow validator, and proves a bad implementation result is blocked.
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../lib/test-helpers.sh"

ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
WORKER="$ROOT_DIR/tests/tools/run-ops-registry-e2e-worker.sh"
VALIDATOR="$ROOT_DIR/plugins-official/ops-registry-invoke/workflow/resources/validate-workflow-state.py"

echo "========================================"
echo -e " ${BOLD}Integration Test: ops-registry tmux worker E2E${NC}"
echo "========================================"
echo ""

fail_count=0

record_fail() {
    print_fail "$1"
    if [ -n "${2:-}" ]; then
        echo "    $2"
    fi
    ((fail_count++)) || true
}

if ! command -v tmux >/dev/null 2>&1; then
    print_skip "tmux is not installed"
    print_status_passed
    exit 0
fi

if [ ! -x "$WORKER" ]; then
    record_fail "worker script exists and is executable" "$WORKER"
fi
if [ ! -x "$VALIDATOR" ]; then
    record_fail "validator exists and is executable" "$VALIDATOR"
fi

RUN_DIR="$(mktemp -d -t ops-registry-tmux-worker.XXXXXX)"
SESSION="ops_registry_e2e_$$"
trap 'tmux kill-session -t "$SESSION" 2>/dev/null || true; rm -rf "$RUN_DIR"' EXIT

if [ "$fail_count" -eq 0 ]; then
    print_section_header "Start tmux worker"
    tmux new-session -d -s "$SESSION" \
        "bash '$WORKER' --run-dir '$RUN_DIR' --validator '$VALIDATOR' > '$RUN_DIR/worker.log' 2>&1; echo \$? > '$RUN_DIR/exit_code'"

    deadline=$((SECONDS + 90))
    while tmux has-session -t "$SESSION" 2>/dev/null; do
        if [ "$SECONDS" -gt "$deadline" ]; then
            tmux capture-pane -p -t "$SESSION" > "$RUN_DIR/tmux-pane.log" 2>/dev/null || true
            tmux kill-session -t "$SESSION" 2>/dev/null || true
            record_fail "tmux worker completed" "timeout after 90s"
            break
        fi
        sleep 1
    done

    if [ ! -f "$RUN_DIR/exit_code" ]; then
        record_fail "tmux worker wrote exit code" "$RUN_DIR/exit_code"
    elif [ "$(cat "$RUN_DIR/exit_code")" != "0" ]; then
        record_fail "tmux worker exited successfully" "exit_code=$(cat "$RUN_DIR/exit_code")"
        sed -n '1,160p' "$RUN_DIR/worker.log" || true
    else
        print_pass "tmux worker exited successfully"
    fi

    print_section_header "Verify tmux worker evidence"
    if [ ! -f "$RUN_DIR/summary.json" ]; then
        record_fail "tmux worker wrote summary.json" "$RUN_DIR/summary.json"
    else
        if python3 - "$RUN_DIR/summary.json" <<'PY'
import json
import sys

summary = json.loads(open(sys.argv[1], encoding="utf-8").read())
required = {
    "status": "passed",
    "blackbox_generated": True,
    "whitebox_generated": True,
    "good_cp2": "passed",
    "good_cp3": "passed",
    "bug_cp3": "failed",
    "bug_detected_case": "generic_l1",
}
errors = []
for key, expected in required.items():
    if summary.get(key) != expected:
        errors.append(f"{key}: expected {expected!r}, got {summary.get(key)!r}")
for rel in [
    "good/tests/st/case_manifest.json",
    "good/tests/st/results/st_real_result.json",
    "good/tests/whitebox/cases.json",
    "good/tests/whitebox/results/pytest_collect.json",
    "good/tests/whitebox/results/pytest_result.json",
    "good/tests/reports/evidence_index.json",
    "bug/tests/st/results/st_real_result.json",
]:
    if rel not in summary.get("artifacts", []):
        errors.append(f"missing artifact in summary: {rel}")
if errors:
    print("\n".join(errors))
    raise SystemExit(1)
PY
        then
            print_pass "tmux worker summary proves branch generation, execution, and bug interception"
        else
            record_fail "tmux worker summary proves expected evidence"
            cat "$RUN_DIR/summary.json"
        fi
    fi
fi

echo ""
echo "========================================"
echo -e " ${BOLD}ops-registry tmux worker summary${NC}"
echo "========================================"
echo ""
echo "  Run dir: $RUN_DIR"
echo -e "  ${RED}Failed:${NC} $fail_count"
echo ""

if [ "$fail_count" -gt 0 ]; then
    print_status_failed
    exit 1
fi

print_status_passed
