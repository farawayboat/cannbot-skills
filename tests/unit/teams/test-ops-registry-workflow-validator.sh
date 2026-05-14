#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/../../.." && pwd)"
VALIDATOR="$ROOT_DIR/plugins-official/ops-registry-invoke/workflow/resources/validate-workflow-state.py"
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
    "$@" >/tmp/ops-registry-validator-pass.log 2>&1 || {
        cat /tmp/ops-registry-validator-pass.log >&2
        exit 1
    }
}

sha256_of() {
    sha256sum "$1" | awk '{print $1}'
}

write_blackbox_provenance() {
    local op_dir="$1"
    local coverage_status="${2:-passed}"
    local skill_source="skills/ascendc-st-design/SKILL.md"
    mkdir -p "$op_dir/skills/ascendc-st-design" "$op_dir/tests/st/design"
    printf '# ascendc-st-design\n' > "$op_dir/$skill_source"

    local skill_hash manifest_hash dev_hash
    skill_hash="$(sha256_of "$op_dir/$skill_source")"
    manifest_hash="$(sha256_of "$op_dir/tests/st/case_manifest.json")"
    dev_hash="$(sha256_of "$op_dir/tests/st/results/st_dev_result.json")"

    cat > "$op_dir/tests/st/design/provenance.json" <<JSON
{
  "schema_version": 1,
  "status": "passed",
  "skill_name": "ascendc-st-design",
  "skill_source": "$skill_source",
  "skill_sha256": "$skill_hash",
  "invoked_by": "ascendc-ops-tester",
  "scene": "blackbox-design",
  "required_steps": [
    {"name": "requirements_read", "status": "passed"},
    {"name": "case_generation", "status": "passed"},
    {"name": "coverage_review", "status": "$coverage_status"}
  ],
  "output_paths": [
    {"path": "tests/st/case_manifest.json", "sha256": "$manifest_hash"},
    {"path": "tests/st/results/st_dev_result.json", "sha256": "$dev_hash"}
  ]
}
JSON
}

write_whitebox_provenance() {
    local op_dir="$1"
    local invoked_by="${2:-main_agent}"
    local pytest_status="${3:-passed}"
    local skill_source="skills/ascendc-whitebox-design/SKILL.md"
    mkdir -p "$op_dir/skills/ascendc-whitebox-design" "$op_dir/tests/whitebox"
    printf '# ascendc-whitebox-design\n' > "$op_dir/$skill_source"

    local skill_hash cases_hash collect_hash result_hash
    skill_hash="$(sha256_of "$op_dir/$skill_source")"
    cases_hash="$(sha256_of "$op_dir/tests/whitebox/cases.json")"
    collect_hash="$(sha256_of "$op_dir/tests/whitebox/results/pytest_collect.json")"
    result_hash="$(sha256_of "$op_dir/tests/whitebox/results/pytest_result.json")"

    cat > "$op_dir/tests/whitebox/provenance.json" <<JSON
{
  "schema_version": 1,
  "status": "passed",
  "skill_name": "ascendc-whitebox-design",
  "skill_source": "$skill_source",
  "skill_sha256": "$skill_hash",
  "invoked_by": "$invoked_by",
  "scene": "whitebox-design",
  "required_steps": [
    {"name": "path_analysis", "status": "passed"},
    {"name": "param_definition", "status": "passed"},
    {"name": "test_design", "status": "passed"},
    {"name": "case_generation", "status": "passed"},
    {"name": "pytest_generation", "status": "passed"},
    {"name": "pytest_execution", "status": "$pytest_status"}
  ],
  "output_paths": [
    {"path": "tests/whitebox/cases.json", "sha256": "$cases_hash"},
    {"path": "tests/whitebox/results/pytest_collect.json", "sha256": "$collect_hash"},
    {"path": "tests/whitebox/results/pytest_result.json", "sha256": "$result_hash"}
  ]
}
JSON
}

write_process_provenance() {
    local op_dir="$1"
    local blackbox_hash whitebox_hash
    blackbox_hash="$(sha256_of "$op_dir/tests/st/design/provenance.json")"
    whitebox_hash="$(sha256_of "$op_dir/tests/whitebox/provenance.json")"

    cat > "$op_dir/tests/reports/process_provenance.json" <<JSON
{
  "schema_version": 1,
  "status": "passed",
  "provenance": [
    {
      "kind": "blackbox_design",
      "skill_name": "ascendc-st-design",
      "path": "tests/st/design/provenance.json",
      "sha256": "$blackbox_hash"
    },
    {
      "kind": "whitebox_design",
      "skill_name": "ascendc-whitebox-design",
      "path": "tests/whitebox/provenance.json",
      "sha256": "$whitebox_hash"
    }
  ]
}
JSON
}

emit_trace() {
    local op_dir="$1"
    shift
    python3 "$OBSERVER" emit "$op_dir" "$@" >/dev/null
}

audit_snapshot() {
    local op_dir="$1"
    local audit_log="$2"
    local stage="${3:-cp3}"
    python3 "$OBSERVER" watch "$op_dir" --stage "$stage" --audit-log "$audit_log" >/dev/null || true
}

write_cp2_trace() {
    local op_dir="$1"
    emit_trace "$op_dir" workflow.start --actor main_agent --status passed
    emit_trace "$op_dir" cp1.approved --actor user --status passed
    emit_trace "$op_dir" blackbox_design.start --actor ascendc-ops-tester --skill-name ascendc-st-design --status started
    emit_trace "$op_dir" blackbox_design.pass --actor ascendc-ops-tester --skill-name ascendc-st-design --status passed
    emit_trace "$op_dir" code_dev.iter3.pass --actor main_agent --status passed
}

write_cp2_trace_with_audit() {
    local op_dir="$1"
    local audit_log="$2"
    emit_trace "$op_dir" workflow.start --actor main_agent --status passed
    audit_snapshot "$op_dir" "$audit_log" cp3
    emit_trace "$op_dir" cp1.approved --actor user --status passed
    audit_snapshot "$op_dir" "$audit_log" cp3
    emit_trace "$op_dir" blackbox_design.start --actor ascendc-ops-tester --skill-name ascendc-st-design --status started
    audit_snapshot "$op_dir" "$audit_log" cp3
    emit_trace "$op_dir" blackbox_design.pass --actor ascendc-ops-tester --skill-name ascendc-st-design --status passed
    audit_snapshot "$op_dir" "$audit_log" cp3
    emit_trace "$op_dir" code_dev.iter3.pass --actor main_agent --status passed
    audit_snapshot "$op_dir" "$audit_log" cp3
}

write_cp3_trace_tail() {
    local op_dir="$1"
    emit_trace "$op_dir" cp2.approved --actor user --status passed
    emit_trace "$op_dir" whitebox_design.start --actor main_agent --skill-name ascendc-whitebox-design --status started
    emit_trace "$op_dir" whitebox_design.pass --actor main_agent --skill-name ascendc-whitebox-design --status passed
    emit_trace "$op_dir" basic_acceptance.pass --actor ascendc-ops-tester --status passed
    emit_trace "$op_dir" test_branch_merge.start --actor ascendc-ops-tester --status started
    emit_trace "$op_dir" test_branch_merge.pass --actor ascendc-ops-tester --status passed
}

write_cp3_trace_tail_with_audit() {
    local op_dir="$1"
    local audit_log="$2"
    emit_trace "$op_dir" cp2.approved --actor user --status passed
    audit_snapshot "$op_dir" "$audit_log" cp3
    emit_trace "$op_dir" whitebox_design.start --actor main_agent --skill-name ascendc-whitebox-design --status started
    audit_snapshot "$op_dir" "$audit_log" cp3
    emit_trace "$op_dir" whitebox_design.pass --actor main_agent --skill-name ascendc-whitebox-design --status passed
    audit_snapshot "$op_dir" "$audit_log" cp3
    emit_trace "$op_dir" basic_acceptance.pass --actor ascendc-ops-tester --status passed
    audit_snapshot "$op_dir" "$audit_log" cp3
    emit_trace "$op_dir" test_branch_merge.start --actor ascendc-ops-tester --status started
    audit_snapshot "$op_dir" "$audit_log" cp3
    emit_trace "$op_dir" test_branch_merge.pass --actor ascendc-ops-tester --status passed
    audit_snapshot "$op_dir" "$audit_log" cp3
}

operator_dir="$tmpdir/operators/generic_case"
audit_log="$tmpdir/audits/generic_case.audit.jsonl"
mkdir -p "$operator_dir/docs" \
    "$operator_dir/tests/st/testcases" \
    "$operator_dir/tests/st/results" \
    "$operator_dir/tests/whitebox/results" \
    "$operator_dir/tests/reports" \
    "$(dirname "$audit_log")"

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

assert_fails "tests/st/design/provenance.json" python3 "$VALIDATOR" "$operator_dir" --stage cp2

write_blackbox_provenance "$operator_dir" "failed"

assert_fails "required provenance step coverage_review is not passed" \
    python3 "$VALIDATOR" "$operator_dir" --stage cp2

write_blackbox_provenance "$operator_dir"

assert_passes python3 "$VALIDATOR" "$operator_dir" --stage cp2
assert_fails "workflow_trace.jsonl" python3 "$VALIDATOR" "$operator_dir" --stage cp2 --require-trace
write_cp2_trace_with_audit "$operator_dir" "$audit_log"
assert_fails "observer audit log required" python3 "$VALIDATOR" "$operator_dir" --stage cp2 --require-trace
assert_passes python3 "$VALIDATOR" "$operator_dir" --stage cp2 --require-trace --observer-audit-log "$audit_log"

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

assert_fails "tests/whitebox/provenance.json" python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 2

write_whitebox_provenance "$operator_dir" "ascendc-ops-tester"

assert_fails "expected invoked_by main_agent" python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 2

write_whitebox_provenance "$operator_dir"

assert_fails "process_provenance.json" python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 2

write_process_provenance "$operator_dir"

assert_fails "evidence_index.json" python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 2

cat > "$operator_dir/tests/reports/evidence_index.json" <<'JSON'
{
  "schema_version": 1,
  "status": "passed",
  "evidence": [
    {"path": "tests/st/case_manifest.json", "kind": "blackbox_manifest"},
    {"path": "tests/st/results/st_real_result.json", "kind": "blackbox_result"},
    {"path": "tests/whitebox/results/pytest_collect.json", "kind": "whitebox_collect"},
    {"path": "tests/whitebox/results/pytest_result.json", "kind": "whitebox_result"},
    {"path": "tests/reports/process_provenance.json", "kind": "process_provenance"}
  ],
  "summary": {
    "blackbox": {"required_count": 3, "executed_count": 3, "passed_count": 3},
    "whitebox": {"defined_count": 2, "collected_count": 2, "passed_count": 1}
  }
}
JSON

assert_fails "whitebox.passed_count mismatch" python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 2
assert_fails "missing required event cp2.approved" \
    python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 2 --require-trace --observer-audit-log "$audit_log"

cat > "$operator_dir/tests/reports/evidence_index.json" <<'JSON'
{
  "schema_version": 1,
  "status": "passed",
  "evidence": [
    {"path": "tests/st/case_manifest.json", "kind": "blackbox_manifest"},
    {"path": "tests/st/results/st_real_result.json", "kind": "blackbox_result"},
    {"path": "tests/whitebox/results/pytest_collect.json", "kind": "whitebox_collect"},
    {"path": "tests/whitebox/results/pytest_result.json", "kind": "whitebox_result"},
    {"path": "tests/reports/process_provenance.json", "kind": "process_provenance"}
  ],
  "summary": {
    "blackbox": {"required_count": 3, "executed_count": 3, "passed_count": 3},
    "whitebox": {"defined_count": 2, "collected_count": 2, "passed_count": 2}
  }
}
JSON

assert_passes python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 2
write_cp3_trace_tail_with_audit "$operator_dir" "$audit_log"
assert_passes python3 "$VALIDATOR" "$operator_dir" --stage cp3 --min-whitebox-cases 2 --require-trace --observer-audit-log "$audit_log"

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

write_blackbox_provenance "$operator_dir_from_names"

assert_passes python3 "$VALIDATOR" "$operator_dir_from_names" --stage cp2

workflow_skill="$ROOT_DIR/plugins-official/ops-registry-invoke/workflow/SKILL.md"
task_prompts="$ROOT_DIR/plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md"
agent_file="$ROOT_DIR/plugins-official/ops-registry-invoke/agents/ascendc-ops-tester.md"

require_contract_text() {
    local path="$1"
    local expected="$2"
    if ! grep -Fq "$expected" "$path"; then
        echo "Missing workflow remediation contract text in $path:" >&2
        echo "$expected" >&2
        exit 1
    fi
}

require_contract_text "$workflow_skill" 'workflow.start 必须是 `workflow_trace.jsonl` 的第 1 条事件'
require_contract_text "$workflow_skill" 'CP1 通过后，主 Agent 禁止直接调用 `ascendc-st-design`'
require_contract_text "$workflow_skill" 'CP2 通过后，主 Agent 必须直接编排 `ascendc-whitebox-design`'
require_contract_text "$workflow_skill" 'basic_acceptance.pass 之后、CP3 之前必须执行 `test_branch_merge.start/pass`'
require_contract_text "$task_prompts" '黑盒 `provenance.json` 必须使用结构化 schema'
require_contract_text "$task_prompts" '白盒 `provenance.json` 必须使用结构化 schema'
require_contract_text "$agent_file" '黑盒设计场景必须由 `ascendc-ops-tester` 调用 `ascendc-st-design`'

echo "STATUS: PASSED"
