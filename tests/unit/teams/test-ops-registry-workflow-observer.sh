#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/../../.." && pwd)"
OBSERVER="$ROOT_DIR/plugins-official/ops-registry-invoke/workflow/resources/observe-workflow.py"

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

assert_fails() {
    local expected="$1"
    shift
    local output
    set +e
    output="$("$@" 2>&1)"
    local rc=$?
    set -e
    if [[ "$rc" -eq 0 ]]; then
        echo "Expected failure but command passed: $*" >&2
        exit 1
    fi
    if [[ "$output" != *"$expected"* ]]; then
        echo "Expected output to contain: $expected" >&2
        echo "Actual output:" >&2
        echo "$output" >&2
        exit 1
    fi
}

assert_passes() {
    "$@" >/tmp/ops-registry-observer-pass.log 2>&1 || {
        cat /tmp/ops-registry-observer-pass.log >&2
        exit 1
    }
}

emit() {
    local op_dir="$1"
    shift
    python3 "$OBSERVER" emit "$op_dir" "$@" >/dev/null
}

operator_dir="$tmpdir/operators/generic_trace"
mkdir -p "$operator_dir/tests/reports"

assert_fails "workflow_trace.jsonl" python3 "$OBSERVER" validate "$operator_dir" --stage cp2

emit "$operator_dir" workflow.start --actor main_agent --status passed
emit "$operator_dir" blackbox_design.start --actor ascendc-ops-tester --skill-name ascendc-st-design --status started
emit "$operator_dir" cp1.approved --actor user --status passed
emit "$operator_dir" blackbox_design.pass --actor ascendc-ops-tester --skill-name ascendc-st-design --status passed
emit "$operator_dir" code_dev.iter3.pass --actor main_agent --status passed

assert_fails "event order violation" python3 "$OBSERVER" validate "$operator_dir" --stage cp2

operator_dir="$tmpdir/operators/generic_trace_valid"
mkdir -p "$operator_dir/tests/reports"

emit "$operator_dir" workflow.start --actor main_agent --status passed
emit "$operator_dir" cp1.approved --actor user --status passed
emit "$operator_dir" blackbox_design.start --actor ascendc-ops-tester --skill-name ascendc-st-design --status started
emit "$operator_dir" blackbox_design.pass --actor ascendc-ops-tester --skill-name ascendc-st-design --status passed
emit "$operator_dir" code_dev.iter3.pass --actor main_agent --status passed

assert_passes python3 "$OBSERVER" validate "$operator_dir" --stage cp2

emit "$operator_dir" cp2.approved --actor user --status passed
emit "$operator_dir" whitebox_design.start --actor ascendc-ops-tester --skill-name ascendc-whitebox-design --status started
emit "$operator_dir" whitebox_design.pass --actor ascendc-ops-tester --skill-name ascendc-whitebox-design --status passed
emit "$operator_dir" basic_acceptance.pass --actor ascendc-ops-tester --status passed
emit "$operator_dir" test_branch_merge.start --actor ascendc-ops-tester --status started
emit "$operator_dir" test_branch_merge.pass --actor ascendc-ops-tester --status passed

assert_fails "whitebox_design.start: expected actor main_agent" \
    python3 "$OBSERVER" validate "$operator_dir" --stage cp3

operator_dir="$tmpdir/operators/generic_trace_cp3"
mkdir -p "$operator_dir/tests/reports"

emit "$operator_dir" workflow.start --actor main_agent --status passed
emit "$operator_dir" cp1.approved --actor user --status passed
emit "$operator_dir" blackbox_design.start --actor ascendc-ops-tester --skill-name ascendc-st-design --status started
emit "$operator_dir" blackbox_design.pass --actor ascendc-ops-tester --skill-name ascendc-st-design --status passed
emit "$operator_dir" code_dev.iter3.pass --actor main_agent --status passed
emit "$operator_dir" cp2.approved --actor user --status passed
emit "$operator_dir" whitebox_design.start --actor main_agent --skill-name ascendc-whitebox-design --status started
emit "$operator_dir" whitebox_design.pass --actor main_agent --skill-name ascendc-whitebox-design --status passed
emit "$operator_dir" basic_acceptance.pass --actor ascendc-ops-tester --status passed
emit "$operator_dir" test_branch_merge.start --actor ascendc-ops-tester --status started
emit "$operator_dir" test_branch_merge.pass --actor ascendc-ops-tester --status passed

assert_passes python3 "$OBSERVER" validate "$operator_dir" --stage cp3

trace_file="$operator_dir/tests/reports/workflow_trace.jsonl"
sed -i '1s/workflow.start/workflow.skip/' "$trace_file"

assert_fails "event_hash mismatch" python3 "$OBSERVER" validate "$operator_dir" --stage cp3

echo "STATUS: PASSED"
