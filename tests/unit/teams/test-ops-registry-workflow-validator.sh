#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/../../.." && pwd)"
VALIDATOR="$ROOT_DIR/plugins-official/ops-registry-invoke/workflow/resources/validate-workflow-state.py"

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

operator_dir="$tmpdir/operators/demo"
mkdir -p "$operator_dir/docs" \
    "$operator_dir/tests/st/testcases" \
    "$operator_dir/tests/st" \
    "$operator_dir/tests/whitebox" \
    "$operator_dir/tests/reports"

cat > "$operator_dir/tests/st/testcases/demo_L0_test_cases.csv" <<'CSV'
case_id,level,expected_status
L0_DEMO_001,L0,PASS
CSV

cat > "$operator_dir/tests/st/testcases/demo_L1_test_cases.csv" <<'CSV'
case_id,level,expected_status
L1_DEMO_001,L1,PASS
CSV

cat > "$operator_dir/tests/st/testcases/demo_L2_test_cases.csv" <<'CSV'
case_id,level,expected_status
L2_DEMO_001,L2,FAIL_PARAM_INVALID
CSV

cat > "$operator_dir/tests/reports/iter3-integration-report.md" <<'MD'
**状态**: ✅通过
MD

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
    "$@" >/tmp/ops-registry-validator-pass.log 2>&1 || {
        cat /tmp/ops-registry-validator-pass.log >&2
        exit 1
    }
}

assert_fails "case_coverage.md" python3 "$VALIDATOR" "$operator_dir" --stage cp2

cat > "$operator_dir/tests/st/case_coverage.md" <<'MD'
# demo case coverage

- CSV case_id 总数: 3
- 已执行 case_id 数: 2
- 路由验证 case_id 数: 1
- 未覆盖: 0

| case_id | level | route | evidence | status |
|---------|-------|-------|----------|--------|
| L0_DEMO_001 | L0 | st_cpp | ST log | covered |
| L1_DEMO_001 | L1 | st_cpp | ST log | covered |
| L2_DEMO_001 | L2 | ut_host | UT report | covered |
MD

assert_passes python3 "$VALIDATOR" "$operator_dir" --stage cp2

cat > "$operator_dir/tests/reports/basic-acceptance-report.md" <<'MD'
**状态**: ✅通过
MD
cat > "$operator_dir/tests/reports/test-branch-merge-report.md" <<'MD'
**状态**: ✅通过
MD

assert_fails "iter3-acceptance-report.md" python3 "$VALIDATOR" "$operator_dir" --stage cp3

cat > "$operator_dir/tests/reports/iter3-acceptance-report.md" <<'MD'
**状态**: ✅通过
MD
cat > "$operator_dir/tests/reports/test-branches-merge-exec-report.md" <<'MD'
**状态**: ✅通过
MD
cat > "$operator_dir/tests/whitebox/path_list.json" <<'JSON'
{"paths": []}
JSON
cat > "$operator_dir/tests/whitebox/param_def.json" <<'JSON'
{"coverage": "medium"}
JSON
cat > "$operator_dir/tests/whitebox/test_design.md" <<'MD'
# whitebox design
MD
cat > "$operator_dir/tests/whitebox/verification_report.json" <<'JSON'
{"status": "passed"}
JSON
cat > "$operator_dir/tests/whitebox/cases.json" <<'JSON'
[{"id": 1}]
JSON
cat > "$operator_dir/tests/whitebox/coverage_report.json" <<'JSON'
{"summary": {"avg_pairwise_coverage_pct": 100.0}}
JSON
cat > "$operator_dir/tests/whitebox/review_report.json" <<'JSON'
{"status": "passed", "summary": {"case_count": 1, "blocking_issues": 0}}
JSON
cat > "$operator_dir/tests/whitebox/test_demo.py" <<'PY'
def test_demo():
    assert True
PY

assert_fails "whitebox cases count" python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 2
assert_passes python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 1

operator_dir_from_names="$tmpdir/operators/filename_levels"
mkdir -p "$operator_dir_from_names/tests/st/testcases" \
    "$operator_dir_from_names/tests/st" \
    "$operator_dir_from_names/tests/reports"

cat > "$operator_dir_from_names/tests/st/testcases/L0_test_cases.csv" <<'CSV'
case_id,expected_status
L0_NAME_001,PASS
CSV
cat > "$operator_dir_from_names/tests/st/testcases/L1_test_cases.csv" <<'CSV'
case_id,expected_status
L1_NAME_001,PASS
CSV
cat > "$operator_dir_from_names/tests/st/testcases/L2_test_cases.csv" <<'CSV'
case_id,expected_status
L2_NAME_001,FAIL_PARAM_INVALID
CSV
cat > "$operator_dir_from_names/tests/reports/iter3-integration-report.md" <<'MD'
**状态**: ✅通过
MD
cat > "$operator_dir_from_names/tests/st/case_coverage.md" <<'MD'
# filename level coverage

- CSV case_id 总数: 3
- 未覆盖: 0

| case_id | route | evidence | status |
|---------|-------|----------|--------|
| L0_NAME_001 | st_cpp | ST log | covered |
| L1_NAME_001 | st_cpp | ST log | covered |
| L2_NAME_001 | ut_host | UT report | covered |
MD

assert_passes python3 "$VALIDATOR" "$operator_dir_from_names" --stage cp2

echo "STATUS: PASSED"
