#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/../../.." && pwd)"
VALIDATOR="$ROOT_DIR/plugins-official/ops-registry-invoke/workflow/resources/validate-workflow-state.py"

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
    "$@" >/tmp/ops-registry-validator-pass.log 2>&1 || {
        cat /tmp/ops-registry-validator-pass.log >&2
        exit 1
    }
}

operator_dir="$tmpdir/operators/generic_case"
mkdir -p "$operator_dir/docs" \
    "$operator_dir/tests/st/testcases" \
    "$operator_dir/tests/st/results" \
    "$operator_dir/tests/whitebox/results" \
    "$operator_dir/tests/reports"

cat > "$operator_dir/tests/st/testcases/generic_L0_test_cases.csv" <<'CSV'
case_id,level,expected_status
L0_GENERIC_001,L0,PASS
CSV

cat > "$operator_dir/tests/st/testcases/generic_L1_test_cases.csv" <<'CSV'
case_id,level,expected_status
L1_GENERIC_001,L1,PASS
CSV

cat > "$operator_dir/tests/st/testcases/generic_L2_test_cases.csv" <<'CSV'
case_id,level,expected_status
L2_GENERIC_001,L2,FAIL_PARAM_INVALID
CSV

cat > "$operator_dir/tests/reports/iter3-integration-report.md" <<'MD'
**状态**: ✅通过
MD

cat > "$operator_dir/tests/st/case_coverage.md" <<'MD'
# generic case coverage

- CSV case_id 总数: 3
- 已执行 case_id 数: 3
- 未覆盖: 0

| case_id | level | route | evidence | status |
|---------|-------|-------|----------|--------|
| L0_GENERIC_001 | L0 | st_real | ST result | covered |
| L1_GENERIC_001 | L1 | st_real | ST result | covered |
| L2_GENERIC_001 | L2 | ut_host | UT report | covered |
MD

assert_fails "case_manifest.json" python3 "$VALIDATOR" "$operator_dir" --stage cp2

cat > "$operator_dir/tests/st/case_manifest.json" <<'JSON'
{
  "schema_version": 1,
  "cases": [
    {"case_id": "L0_GENERIC_001", "level": "L0", "required": true, "accepted_routes": ["st_real"]},
    {"case_id": "L1_GENERIC_001", "level": "L1", "required": true, "accepted_routes": ["st_real"]},
    {"case_id": "L2_GENERIC_001", "level": "L2", "required": true, "accepted_routes": ["ut_host"]}
  ]
}
JSON

assert_fails "st_dev_result.json" python3 "$VALIDATOR" "$operator_dir" --stage cp2

cat > "$operator_dir/tests/st/results/st_dev_result.json" <<'JSON'
{
  "schema_version": 1,
  "status": "passed",
  "results": [
    {"case_id": "L0_GENERIC_001", "status": "passed", "route": "st_real"},
    {"case_id": "L1_GENERIC_001", "status": "passed", "route": "st_real"}
  ]
}
JSON

assert_fails "missing required case IDs" python3 "$VALIDATOR" "$operator_dir" --stage cp2

cat > "$operator_dir/tests/st/results/st_dev_result.json" <<'JSON'
{
  "schema_version": 1,
  "status": "passed",
  "results": [
    {"case_id": "L0_GENERIC_001", "status": "passed", "route": "st_real"},
    {"case_id": "L1_GENERIC_001", "status": "passed", "route": "st_real"},
    {"case_id": "L2_GENERIC_001", "status": "passed", "route": "ut_host"}
  ]
}
JSON

assert_passes python3 "$VALIDATOR" "$operator_dir" --stage cp2

cat > "$operator_dir/tests/reports/basic-acceptance-report.md" <<'MD'
**状态**: ✅通过
MD
cat > "$operator_dir/tests/reports/test-branch-merge-report.md" <<'MD'
**状态**: ✅通过
MD

assert_fails "iter3-acceptance-report.md" python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 2

cat > "$operator_dir/tests/reports/iter3-acceptance-report.md" <<'MD'
**状态**: ✅通过
MD
cat > "$operator_dir/tests/reports/test-branches-merge-exec-report.md" <<'MD'
**状态**: ✅通过
MD
cat > "$operator_dir/tests/st/results/st_real_result.json" <<'JSON'
{
  "schema_version": 1,
  "status": "passed",
  "results": [
    {"case_id": "L0_GENERIC_001", "status": "passed", "route": "st_real", "smoke_only": false},
    {"case_id": "L1_GENERIC_001", "status": "passed", "route": "st_real", "smoke_only": false},
    {"case_id": "L2_GENERIC_001", "status": "passed", "route": "ut_host", "smoke_only": false}
  ]
}
JSON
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
[
  {"case_id": "WB_GENERIC_001"},
  {"case_id": "WB_GENERIC_002"}
]
JSON
cat > "$operator_dir/tests/whitebox/coverage_report.json" <<'JSON'
{"summary": {"case_count": 2, "avg_pairwise_coverage_pct": 100.0}}
JSON
cat > "$operator_dir/tests/whitebox/review_report.json" <<'JSON'
{"status": "passed", "summary": {"case_count": 2, "blocking_issues": 0}}
JSON
cat > "$operator_dir/tests/whitebox/test_generic.py" <<'PY'
def test_generic():
    assert True
PY
cat > "$operator_dir/tests/whitebox/results/pytest_collect.json" <<'JSON'
{
  "status": "passed",
  "items": [
    {"case_id": "WB_GENERIC_001", "nodeid": "test_generic.py::test_generic[WB_GENERIC_001]"}
  ]
}
JSON

assert_fails "whitebox collect count mismatch" python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 2

cat > "$operator_dir/tests/whitebox/results/pytest_collect.json" <<'JSON'
{
  "status": "passed",
  "items": [
    {"case_id": "WB_GENERIC_001", "nodeid": "test_generic.py::test_generic[WB_GENERIC_001]"},
    {"case_id": "WB_GENERIC_002", "nodeid": "test_generic.py::test_generic[WB_GENERIC_002]"}
  ]
}
JSON
cat > "$operator_dir/tests/whitebox/results/pytest_result.json" <<'JSON'
{
  "status": "passed",
  "results": [
    {"case_id": "WB_GENERIC_001", "status": "passed"}
  ]
}
JSON

assert_fails "whitebox pytest result missing case IDs" python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 2

cat > "$operator_dir/tests/whitebox/results/pytest_result.json" <<'JSON'
{
  "status": "passed",
  "results": [
    {"case_id": "WB_GENERIC_001", "status": "passed"},
    {"case_id": "WB_GENERIC_002", "status": "passed"}
  ]
}
JSON

assert_fails "evidence_index.json" python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 2

cat > "$operator_dir/tests/reports/evidence_index.json" <<'JSON'
{
  "schema_version": 1,
  "status": "passed",
  "evidence": [
    {"path": "tests/st/case_manifest.json", "kind": "blackbox_manifest"},
    {"path": "tests/st/results/st_real_result.json", "kind": "blackbox_result"},
    {"path": "tests/whitebox/results/pytest_collect.json", "kind": "whitebox_collect"},
    {"path": "tests/whitebox/results/pytest_result.json", "kind": "whitebox_result"}
  ],
  "summary": {
    "blackbox": {"required_count": 3, "executed_count": 3, "passed_count": 3},
    "whitebox": {"defined_count": 2, "collected_count": 2, "passed_count": 1}
  }
}
JSON

assert_fails "whitebox.passed_count mismatch" python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 2

cat > "$operator_dir/tests/reports/evidence_index.json" <<'JSON'
{
  "schema_version": 1,
  "status": "passed",
  "evidence": [
    {"path": "tests/st/case_manifest.json", "kind": "blackbox_manifest"},
    {"path": "tests/st/results/st_real_result.json", "kind": "blackbox_result"},
    {"path": "tests/whitebox/results/pytest_collect.json", "kind": "whitebox_collect"},
    {"path": "tests/whitebox/results/pytest_result.json", "kind": "whitebox_result"}
  ],
  "summary": {
    "blackbox": {"required_count": 3, "executed_count": 3, "passed_count": 3},
    "whitebox": {"defined_count": 2, "collected_count": 2, "passed_count": 2}
  }
}
JSON

assert_passes python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 2

operator_dir_from_names="$tmpdir/operators/filename_levels"
mkdir -p "$operator_dir_from_names/tests/st/testcases" \
    "$operator_dir_from_names/tests/st/results" \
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
cat > "$operator_dir_from_names/tests/st/case_manifest.json" <<'JSON'
{
  "schema_version": 1,
  "cases": [
    {"case_id": "L0_NAME_001", "level": "L0", "required": true},
    {"case_id": "L1_NAME_001", "level": "L1", "required": true},
    {"case_id": "L2_NAME_001", "level": "L2", "required": true}
  ]
}
JSON
cat > "$operator_dir_from_names/tests/st/results/st_dev_result.json" <<'JSON'
{
  "schema_version": 1,
  "status": "passed",
  "results": [
    {"case_id": "L0_NAME_001", "status": "passed", "route": "st_real"},
    {"case_id": "L1_NAME_001", "status": "passed", "route": "st_real"},
    {"case_id": "L2_NAME_001", "status": "passed", "route": "ut_host"}
  ]
}
JSON
cat > "$operator_dir_from_names/tests/reports/iter3-integration-report.md" <<'MD'
**状态**: ✅通过
MD
cat > "$operator_dir_from_names/tests/st/case_coverage.md" <<'MD'
# filename level coverage

- CSV case_id 总数: 3
- 未覆盖: 0

| case_id | route | evidence | status |
|---------|-------|----------|--------|
| L0_NAME_001 | st_real | ST result | covered |
| L1_NAME_001 | st_real | ST result | covered |
| L2_NAME_001 | ut_host | UT report | covered |
MD

assert_passes python3 "$VALIDATOR" "$operator_dir_from_names" --stage cp2

echo "STATUS: PASSED"
