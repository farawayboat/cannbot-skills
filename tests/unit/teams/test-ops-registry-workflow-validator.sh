#!/usr/bin/env bash
# =============================================================================
# Test: ops-registry-invoke workflow validator
# =============================================================================
# Proves CP2/CP3 gates are driven by machine evidence, not Markdown summaries.
# Fixtures deliberately use generic names so the validator cannot depend on a
# specific operator implementation.
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

ROOT_DIR="$(cd "$SCRIPT_DIR/../../.." && pwd)"
VALIDATOR="$ROOT_DIR/plugins-official/ops-registry-invoke/workflow/resources/validate-workflow-state.py"

echo "=== Test: ops-registry-invoke workflow validator ==="
echo ""

fail_count=0

record_fail() {
    print_fail "$1"
    if [ -n "${2:-}" ]; then
        echo "    $2"
    fi
    ((fail_count++)) || true
}

write_status_report() {
    local path="$1"
    local status="$2"
    mkdir -p "$(dirname "$path")"
    cat > "$path" <<EOF
**状态**: $status

**验证摘要**:
| 验证项 | 结果 | 详情 |
|---|---|---|
| generic | 通过 | fixture |
EOF
}

sha256_rel() {
    local op_dir="$1"
    local rel="$2"
    sha256sum "$op_dir/$rel" | awk '{print $1}'
}

create_fixture() {
    local op_dir="$1"
    local mode="${2:-pass}"
    local blackbox_profile="rich"
    local whitebox_profile="rich"
    if [ "$mode" = "weak_blackbox" ]; then
        blackbox_profile="thin"
        mode="pass"
    elif [ "$mode" = "missing_rank_boundary" ]; then
        blackbox_profile="rank_gap"
        mode="pass"
    elif [ "$mode" = "per_param_negative_gap" ]; then
        blackbox_profile="per_param_gap"
        mode="pass"
    elif [ "$mode" = "thin_whitebox" ]; then
        whitebox_profile="thin"
        mode="pass"
    fi

    mkdir -p \
        "$op_dir/op_api" \
        "$op_dir/docs" \
        "$op_dir/tests/st/testcases" \
        "$op_dir/tests/st/design" \
        "$op_dir/tests/st/results" \
        "$op_dir/tests/ut" \
        "$op_dir/tests/whitebox/results" \
        "$op_dir/tests/reports"

    write_status_report "$op_dir/tests/reports/iter3-integration-report.md" "✅通过"
    write_status_report "$op_dir/tests/reports/iter3-acceptance-report.md" "✅通过"
    write_status_report "$op_dir/tests/reports/test-branches-merge-exec-report.md" "✅通过"
    cat > "$op_dir/docs/REQUIREMENTS.md" <<'EOF'
# Generic Requirements

- rank supports 1-8.
- rank greater than 8 is not supported.
EOF

    if [ "$blackbox_profile" = "thin" ]; then
        cat > "$op_dir/tests/st/testcases/L0.csv" <<'EOF'
case_id,level,input,expected
generic_l0,L0,"shape=[8]","ok"
EOF
        cat > "$op_dir/tests/st/testcases/L1.csv" <<'EOF'
case_id,level,input,expected
generic_l1,L1,"shape=[1024]","ok"
EOF
        cat > "$op_dir/tests/st/testcases/L2.csv" <<'EOF'
case_id,level,input,expected
generic_l2,L2,"invalid dtype","raises"
EOF
    elif [ "$blackbox_profile" = "rank_gap" ]; then
        cat > "$op_dir/tests/st/testcases/L0.csv" <<'EOF'
case_id,level,shape,dtype,scenario,expected
generic_l0_rank1,L0,"[8]",float32,"basic rank1 finite values","ok"
generic_l0_rank2,L0,"[4,8]",float32,"basic rank2 small values","ok"
generic_l0_rank4,L0,"[1,2,3,4]",float32,"boundary rank4 tensor","ok"
generic_l0_nan,L0,"[2,2]",float32,"nan value range propagation","ok"
generic_l0_inf,L0,"[2,2]",float32,"inf and -inf value range propagation","ok"
EOF
        cat > "$op_dir/tests/st/testcases/L1.csv" <<'EOF'
case_id,level,shape,dtype,scenario,expected
generic_l1_pairwise_01,L1,"[16]",float32,"pairwise finite last_dim 16","ok"
generic_l1_pairwise_02,L1,"[1,16]",float32,"pairwise rank2 small range","ok"
generic_l1_pairwise_03,L1,"[2,3,16]",float32,"pairwise rank3 reduction","ok"
generic_l1_pairwise_04,L1,"[1,2,3,4]",float32,"pairwise rank4 tile","ok"
generic_l1_pairwise_05,L1,"[1,2,3,4,5]",float32,"pairwise rank5 unaligned","ok"
generic_l1_pairwise_06,L1,"[4096]",float32,"large contiguous tensor","ok"
generic_l1_pairwise_07,L1,"[4097]",float32,"unaligned tail tensor","ok"
generic_l1_pairwise_08,L1,"[2,64]",float32,"last_dim tile aligned","ok"
generic_l1_pairwise_09,L1,"[2,65]",float32,"last_dim tile tail","ok"
generic_l1_pairwise_10,L1,"[0]",float32,"empty tensor route","ok"
generic_l1_pairwise_11,L1,"[1]",float32,"single element route","ok"
generic_l1_pairwise_12,L1,"[2,2]",float32,"zero value range","ok"
generic_l1_pairwise_13,L1,"[2,2]",float32,"negative value range","ok"
generic_l1_pairwise_14,L1,"[2,2]",float32,"small epsilon range","ok"
generic_l1_pairwise_15,L1,"[2,2]",float32,"nan value range","ok"
generic_l1_pairwise_16,L1,"[2,2]",float32,"inf value range","ok"
generic_l1_pairwise_17,L1,"[2,2]",float32,"-inf value range","ok"
generic_l1_pairwise_18,L1,"[3,5]",float32,"mixed signs","ok"
generic_l1_pairwise_19,L1,"[9,4]",float32,"outer rows","ok"
generic_l1_pairwise_20,L1,"[2,6]",float32,"gamma varied","ok"
EOF
        cat > "$op_dir/tests/st/testcases/L2.csv" <<'EOF'
case_id,level,shape,dtype,scenario,expected
generic_l2_dtype,L2,"[8]",float16,"dtype unsupported","raises"
generic_l2_format,L2,"[8]",float32,"format/layout NCHW unsupported","raises"
generic_l2_rank_dim,L2,"[]",float32,"rank/dim zero rank unsupported","raises"
generic_l2_shape_broadcast,L2,"x=[2,2]; residual=[2,2]; gamma=[2]",float32,"shape mismatch and broadcast rejected","raises"
EOF
    elif [ "$blackbox_profile" = "per_param_gap" ]; then
        cat > "$op_dir/tests/st/testcases/L0.csv" <<'EOF'
case_id,level,shape,dtype,scenario,expected
generic_l0_rank1,L0,"[8]",float32,"basic rank1 finite values","ok"
generic_l0_rank2,L0,"[4,8]",float32,"basic rank2 small values","ok"
generic_l0_rank4,L0,"[1,2,3,4]",float32,"boundary rank4 tensor","ok"
generic_l0_rank8,L0,"[1,1,1,1,1,1,1,8]",float32,"boundary rank8 tensor","ok"
generic_l0_nan_inf,L0,"[2,2]",float32,"nan inf and -inf value range propagation","ok"
EOF
        cat > "$op_dir/tests/st/testcases/L1.csv" <<'EOF'
case_id,level,shape,dtype,scenario,expected
generic_l1_pairwise_01,L1,"[16]",float32,"pairwise finite last_dim 16","ok"
generic_l1_pairwise_02,L1,"[1,16]",float32,"pairwise rank2 small range","ok"
generic_l1_pairwise_03,L1,"[2,3,16]",float32,"pairwise rank3 reduction","ok"
generic_l1_pairwise_04,L1,"[1,2,3,4]",float32,"pairwise rank4 tile","ok"
generic_l1_pairwise_05,L1,"[1,2,3,4,5]",float32,"pairwise rank5 unaligned","ok"
generic_l1_pairwise_06,L1,"[1,2,3,4,5,6]",float32,"pairwise rank6 split row","ok"
generic_l1_pairwise_07,L1,"[1,2,3,4,5,6,7]",float32,"pairwise rank7 boundary","ok"
generic_l1_pairwise_08,L1,"[1,1,1,1,1,1,1,8]",float32,"pairwise rank8 tile boundary","ok"
generic_l1_pairwise_09,L1,"[4096]",float32,"large contiguous tensor","ok"
generic_l1_pairwise_10,L1,"[4097]",float32,"unaligned tail tensor","ok"
generic_l1_pairwise_11,L1,"[2,64]",float32,"last_dim tile aligned","ok"
generic_l1_pairwise_12,L1,"[2,65]",float32,"last_dim tile tail","ok"
generic_l1_pairwise_13,L1,"[0]",float32,"empty tensor route","ok"
generic_l1_pairwise_14,L1,"[1]",float32,"single element route","ok"
generic_l1_pairwise_15,L1,"[2,2]",float32,"zero value range","ok"
generic_l1_pairwise_16,L1,"[2,2]",float32,"negative value range","ok"
generic_l1_pairwise_17,L1,"[2,2]",float32,"small epsilon range","ok"
generic_l1_pairwise_18,L1,"[2,2]",float32,"nan value range","ok"
generic_l1_pairwise_19,L1,"[2,2]",float32,"inf value range","ok"
generic_l1_pairwise_20,L1,"[2,2]",float32,"-inf value range","ok"
EOF
        cat > "$op_dir/tests/st/testcases/L2.csv" <<'EOF'
case_id,level,shape,dtype,scenario,expected
generic_l2_dtype_input,L2,"[8]",float16,"input dtype unsupported","raises"
generic_l2_format_input,L2,"[8]",float32,"input format/layout NCHW unsupported","raises"
generic_l2_rank_dim_over,L2,"[1,2,3,4,5,6,7,8,9]",float32,"rank/dim greater than supported range","raises"
generic_l2_shape_broadcast,L2,"input=[2,2]; scale=[2]; output=[2,2]",float32,"shape mismatch and broadcast rejected","raises"
EOF
    else
        cat > "$op_dir/tests/st/testcases/L0.csv" <<'EOF'
case_id,level,shape,dtype,scenario,expected
generic_l0_rank1,L0,"[8]",float32,"basic rank1 finite values","ok"
generic_l0_rank2,L0,"[4,8]",float32,"basic rank2 small values","ok"
generic_l0_rank4,L0,"[1,2,3,4]",float32,"boundary rank4 tensor","ok"
generic_l0_nan,L0,"[2,2]",float32,"nan value range propagation","ok"
generic_l0_inf,L0,"[2,2]",float32,"inf and -inf value range propagation","ok"
EOF
        cat > "$op_dir/tests/st/testcases/L1.csv" <<'EOF'
case_id,level,shape,dtype,scenario,expected
generic_l1_pairwise_01,L1,"[16]",float32,"pairwise finite last_dim 16","ok"
generic_l1_pairwise_02,L1,"[1,16]",float32,"pairwise rank2 small range","ok"
generic_l1_pairwise_03,L1,"[2,3,16]",float32,"pairwise rank3 reduction","ok"
generic_l1_pairwise_04,L1,"[1,2,3,4]",float32,"pairwise rank4 tile","ok"
generic_l1_pairwise_05,L1,"[1,2,3,4,5]",float32,"pairwise rank5 unaligned","ok"
generic_l1_pairwise_06,L1,"[1,2,3,4,5,6]",float32,"pairwise rank6 split row","ok"
generic_l1_pairwise_07,L1,"[1,2,3,4,5,6,7]",float32,"pairwise rank7 boundary","ok"
generic_l1_pairwise_08,L1,"[1,1,1,1,1,1,1,8]",float32,"pairwise rank8 tile boundary","ok"
generic_l1_pairwise_09,L1,"[4096]",float32,"large contiguous tensor","ok"
generic_l1_pairwise_10,L1,"[4097]",float32,"unaligned tail tensor","ok"
generic_l1_pairwise_11,L1,"[2,64]",float32,"last_dim tile aligned","ok"
generic_l1_pairwise_12,L1,"[2,65]",float32,"last_dim tile tail","ok"
generic_l1_pairwise_13,L1,"[0]",float32,"empty tensor route","ok"
generic_l1_pairwise_14,L1,"[1]",float32,"single element route","ok"
generic_l1_pairwise_15,L1,"[2,2]",float32,"zero value range","ok"
generic_l1_pairwise_16,L1,"[2,2]",float32,"negative value range","ok"
generic_l1_pairwise_17,L1,"[2,2]",float32,"small epsilon range","ok"
generic_l1_pairwise_18,L1,"[2,2]",float32,"nan value range","ok"
generic_l1_pairwise_19,L1,"[2,2]",float32,"inf value range","ok"
generic_l1_pairwise_20,L1,"[2,2]",float32,"-inf value range","ok"
EOF
        cat > "$op_dir/tests/st/testcases/L2.csv" <<'EOF'
case_id,level,shape,dtype,scenario,expected
generic_l2_input_dtype,L2,"[8]",float16,"input dtype unsupported","raises"
generic_l2_scale_dtype,L2,"[8]",float32,"scale dtype unsupported","raises"
generic_l2_output_dtype,L2,"[8]",float32,"output dtype unsupported","raises"
generic_l2_input_format,L2,"[8]",float32,"input format/layout NCHW unsupported","raises"
generic_l2_scale_format,L2,"[8]",float32,"scale format/layout NHWC unsupported","raises"
generic_l2_output_format,L2,"[8]",float32,"output format/layout NCHW unsupported","raises"
generic_l2_input_nullptr,L2,"[8]",float32,"input nullptr rejected","raises"
generic_l2_scale_nullptr,L2,"[8]",float32,"scale nullptr rejected","raises"
generic_l2_output_nullptr,L2,"[8]",float32,"output nullptr rejected","raises"
generic_l2_rank_dim_zero,L2,"[]",float32,"rank/dim zero rank unsupported","raises"
generic_l2_rank_dim_over,L2,"[1,2,3,4,5,6,7,8,9]",float32,"rank/dim greater than supported range","raises"
generic_l2_shape_broadcast,L2,"x=[2,2]; residual=[2,2]; gamma=[2]",float32,"shape mismatch and broadcast rejected","raises"
EOF
    fi

    python3 - "$op_dir" "$mode" <<'PY'
import csv
import json
import re
import sys
from pathlib import Path

op_dir = Path(sys.argv[1])
mode = sys.argv[2]
cases = []
for csv_path in sorted((op_dir / "tests/st/testcases").glob("*.csv")):
    level_from_name = re.search(r"(L[0-2])", csv_path.name, re.I)
    with csv_path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            case_id = (row.get("case_id") or row.get("testcase_name") or "").strip()
            if not case_id:
                continue
            level = (row.get("level") or (level_from_name.group(1) if level_from_name else "")).upper()
            cases.append(
                {
                    "case_id": case_id,
                    "level": level,
                    "required": True,
                    "accepted_routes": ["st_cpp", "st_real", "ut_host"],
                }
            )

(op_dir / "tests/st/case_manifest.json").write_text(
    json.dumps({"schema_version": 1, "cases": cases}, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8",
)

dev_results = []
real_results = []
for item in cases:
    route = "ut_host" if item["level"] == "L2" else "st_cpp"
    dev_results.append(
        {
            "case_id": item["case_id"],
            "status": "passed",
            "route": route,
            "smoke_only": False,
        }
    )
    real_status = "passed"
    message = None
    if mode == "implementation_bug" and item["case_id"] == "generic_l1_pairwise_01":
        real_status = "failed"
        message = "expected output mismatch"
    real_entry = {
        "case_id": item["case_id"],
        "status": real_status,
        "route": "ut_host" if item["level"] == "L2" else "st_real",
        "smoke_only": False,
    }
    if message:
        real_entry["message"] = message
    real_results.append(real_entry)

def write_result(path: Path, results: list[dict]) -> None:
    passed = sum(1 for result in results if result["status"] == "passed")
    failed = len(results) - passed
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "status": "passed" if failed == 0 else "failed",
                "summary": {"total": len(results), "passed": passed, "failed": failed},
                "results": results,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

write_result(op_dir / "tests/st/results/st_dev_result.json", dev_results)
write_result(op_dir / "tests/st/results/st_real_result.json", real_results)

if mode != "mechanical_blackbox":
    st_case_ids = [item["case_id"] for item in cases if item["level"] != "L2"]
    ut_case_ids = [item["case_id"] for item in cases if item["level"] == "L2"]
    (op_dir / "tests/st/test_generic_blackbox.cpp").write_text(
        "// executable blackbox case-id evidence\n"
        "// IMPLEMENTATION_UNDER_TEST: aclnnGenericGetWorkspaceSize / aclnnGeneric via custom_opp package\n"
        + "\n".join(f"// RUN_CASE {case_id}" for case_id in st_case_ids)
        + "\n",
        encoding="utf-8",
    )
    (op_dir / "tests/st/run.sh").write_text(
        "#!/usr/bin/env bash\nset -euo pipefail\n"
        + "\n".join(f"echo RUN_CASE {case_id}" for case_id in st_case_ids)
        + "\n",
        encoding="utf-8",
    )
    (op_dir / "tests/ut/test_host_route_cases.py").write_text(
        "# executable UT/Host routed case-id evidence\n"
        + "\n".join(f"# HOST_CASE {case_id}" for case_id in ut_case_ids)
        + "\n",
        encoding="utf-8",
    )
PY

    cat > "$op_dir/TEST.md" <<'EOF'
# Generic Blackbox Test Design
EOF
    cat > "$op_dir/tests/st/case_coverage.md" <<'EOF'
**状态**: ✅通过
EOF

    cat > "$op_dir/op_api/aclnn_generic.h" <<'EOF'
ACLNN_API aclnnStatus aclnnGenericGetWorkspaceSize(
    const aclTensor* input,
    const aclTensor* scale,
    const aclTensor* output,
    uint64_t* workspaceSize,
    aclOpExecutor** executor);
EOF
    cat > "$op_dir/tests/ut/test_generic.cpp" <<'EOF'
void TestGenericUt() {
    auto input = MakeTensor();
    auto scale = MakeTensor();
    auto output = MakeTensor();
    RunGeneric(input, scale, output);
}
EOF
    cat > "$op_dir/tests/ut/test-report.json" <<'EOF'
{
  "schema_version": 1,
  "status": "passed",
  "summary": {"total": 3, "passed": 3, "failed": 0},
  "results": [
    {"case_id": "ut_core", "status": "passed"},
    {"case_id": "ut_tiling", "status": "passed"},
    {"case_id": "ut_param_check", "status": "passed"}
  ]
}
EOF

    python3 - "$op_dir" "$whitebox_profile" <<'PY'
import json
import sys
from pathlib import Path

op_dir = Path(sys.argv[1])
profile = sys.argv[2]
count = 2 if profile == "thin" else 50
case_ids = [f"WB_GENERIC_{index:03d}" for index in range(1, count + 1)]
cases = []
for index, case_id in enumerate(case_ids, 1):
    cases.append(
        {
            "case_id": case_id,
            "enabled": True,
            "path_id": [
                "API_DTYPE_REJECT",
                "API_FORMAT_REJECT",
                "API_RANK_REJECT",
                "API_SHAPE_REJECT",
                "TILING_FULL_ROW",
                "TILING_COL_SPLIT",
                "TILING_PLATFORM_REJECT",
                "TILING_COL_SPLIT_UB_FAIL",
                "KERNEL_FULL_ROW_NUMERIC",
                "KERNEL_COL_SPLIT_TWO_PASS",
            ][index % 10],
        }
    )

(op_dir / "tests/whitebox/cases.json").write_text(
    json.dumps({"schema_version": 1, "coverage": "medium", "cases": cases}, indent=2) + "\n",
    encoding="utf-8",
)
(op_dir / "tests/whitebox/results/pytest_collect.json").write_text(
    json.dumps({"schema_version": 1, "collected_case_ids": case_ids}, indent=2) + "\n",
    encoding="utf-8",
)
(op_dir / "tests/whitebox/results/pytest_result.json").write_text(
    json.dumps(
        {
            "schema_version": 1,
            "results": [{"case_id": case_id, "status": "passed"} for case_id in case_ids],
        },
        indent=2,
    )
    + "\n",
    encoding="utf-8",
)
(op_dir / "tests/whitebox/coverage_report.json").write_text(
    json.dumps(
        {
            "schema_version": 1,
            "status": "passed",
            "summary": {"total_cases": count, "avg_pairwise_coverage_pct": 100},
        },
        indent=2,
    )
    + "\n",
    encoding="utf-8",
)
(op_dir / "tests/whitebox/review_report.json").write_text(
    json.dumps(
        {
            "schema_version": 1,
            "status": "passed",
            "summary": {"cases": count, "failed_checks": 0, "blocking_issues": 0},
            "blocking_issues": 0,
        },
        indent=2,
    )
    + "\n",
    encoding="utf-8",
)
(op_dir / "tests/whitebox/verification_report.json").write_text(
    json.dumps({"schema_version": 1, "status": "passed", "checks": []}, indent=2) + "\n",
    encoding="utf-8",
)
PY
    touch \
        "$op_dir/tests/whitebox/path_list.json" \
        "$op_dir/tests/whitebox/param_def.json" \
        "$op_dir/tests/whitebox/test_design.md" \
        "$op_dir/tests/whitebox/test_generic.py"

    local st_manifest_sha st_dev_sha wb_cases_sha wb_collect_sha wb_result_sha
    st_manifest_sha=$(sha256_rel "$op_dir" "tests/st/case_manifest.json")
    st_dev_sha=$(sha256_rel "$op_dir" "tests/st/results/st_dev_result.json")
    wb_cases_sha=$(sha256_rel "$op_dir" "tests/whitebox/cases.json")
    wb_collect_sha=$(sha256_rel "$op_dir" "tests/whitebox/results/pytest_collect.json")
    wb_result_sha=$(sha256_rel "$op_dir" "tests/whitebox/results/pytest_result.json")

    cat > "$op_dir/tests/st/design/provenance.json" <<EOF
{
  "schema_version": 1,
  "status": "passed",
  "skill_name": "ascendc-st-design",
  "skill_source": "ops/ascendc-st-design/SKILL.md",
  "skill_sha256": "fixture",
  "invoked_by": "ascendc-ops-tester",
  "scene": "blackbox-design",
  "required_steps": [
    {"name": "requirements_read", "status": "passed"},
    {"name": "case_generation", "status": "passed"},
    {"name": "coverage_review", "status": "passed"}
  ],
  "output_paths": [
    {"path": "tests/st/case_manifest.json", "sha256": "$st_manifest_sha"},
    {"path": "tests/st/results/st_dev_result.json", "sha256": "$st_dev_sha"}
  ]
}
EOF

    cat > "$op_dir/tests/whitebox/provenance.json" <<EOF
{
  "schema_version": 1,
  "status": "passed",
  "skill_name": "ascendc-whitebox-design",
  "skill_source": "ops/ascendc-whitebox-design/SKILL.md",
  "skill_sha256": "fixture",
  "invoked_by": "main_agent",
  "scene": "whitebox-design",
  "required_steps": [
    {"name": "path_analysis", "status": "passed"},
    {"name": "param_definition", "status": "passed"},
    {"name": "test_design", "status": "passed"},
    {"name": "case_generation", "status": "passed"},
    {"name": "pytest_generation", "status": "passed"},
    {"name": "pytest_execution", "status": "passed"}
  ],
  "output_paths": [
    {"path": "tests/whitebox/cases.json", "sha256": "$wb_cases_sha"},
    {"path": "tests/whitebox/results/pytest_collect.json", "sha256": "$wb_collect_sha"},
    {"path": "tests/whitebox/results/pytest_result.json", "sha256": "$wb_result_sha"}
  ]
}
EOF

    local st_prov_sha wb_prov_sha
    st_prov_sha=$(sha256_rel "$op_dir" "tests/st/design/provenance.json")
    wb_prov_sha=$(sha256_rel "$op_dir" "tests/whitebox/provenance.json")
    cat > "$op_dir/tests/reports/process_provenance.json" <<EOF
{
  "schema_version": 1,
  "provenance": [
    {"path": "tests/st/design/provenance.json", "sha256": "$st_prov_sha"},
    {"path": "tests/whitebox/provenance.json", "sha256": "$wb_prov_sha"}
  ]
}
EOF

    local process_sha blackbox_required
    process_sha=$(sha256_rel "$op_dir" "tests/reports/process_provenance.json")
    blackbox_required=$(python3 - "$op_dir/tests/st/case_manifest.json" <<'PY'
import json
import sys
print(len(json.load(open(sys.argv[1], encoding="utf-8"))["cases"]))
PY
)
    local whitebox_count
    whitebox_count=$(python3 - "$op_dir/tests/whitebox/cases.json" <<'PY'
import json
import sys
print(len(json.load(open(sys.argv[1], encoding="utf-8"))["cases"]))
PY
)
    cat > "$op_dir/tests/reports/evidence_index.json" <<EOF
{
  "schema_version": 1,
  "status": "passed",
  "evidence_paths": [
    {"path": "tests/st/case_manifest.json"},
    {"path": "tests/st/results/st_real_result.json"},
    {"path": "tests/whitebox/results/pytest_collect.json"},
    {"path": "tests/whitebox/results/pytest_result.json"},
    {"path": "tests/reports/process_provenance.json", "sha256": "$process_sha"}
  ],
  "summary": {
    "blackbox": {"required": $blackbox_required, "passed": $blackbox_required, "failed": 0, "missing": 0},
    "whitebox": {"enabled": $whitebox_count, "collected": $whitebox_count, "passed": $whitebox_count, "failed": 0, "missing": 0}
  }
}
EOF
}

run_expect_pass() {
    local name="$1"
    shift
    local output
    if output=$("$@" 2>&1); then
        if echo "$output" | rg -q 'STATUS: PASSED'; then
            print_pass "$name"
        else
            record_fail "$name" "missing STATUS: PASSED"
            echo "$output"
        fi
    else
        record_fail "$name" "command failed unexpectedly"
        echo "$output"
    fi
}

run_expect_fail() {
    local name="$1"
    local expected="$2"
    shift 2
    local output
    if output=$("$@" 2>&1); then
        record_fail "$name" "command passed unexpectedly"
        echo "$output"
    else
        if echo "$output" | rg -q 'STATUS: FAILED' && echo "$output" | rg -q "$expected"; then
            print_pass "$name"
        else
            record_fail "$name" "failure did not mention: $expected"
            echo "$output"
        fi
    fi
}

TMP_DIR="$(mktemp -d -t ops-registry-validator.XXXXXX)"
trap 'rm -rf "$TMP_DIR"' EXIT

print_section_header "Validator presence"
if [ -f "$VALIDATOR" ]; then
    print_pass "validate-workflow-state.py exists"
else
    record_fail "validate-workflow-state.py exists" "$VALIDATOR"
fi

print_section_header "Evidence-driven gates"
GOOD_OP="$TMP_DIR/generic_good"
BUG_OP="$TMP_DIR/generic_bug"
STALE_UT_OP="$TMP_DIR/generic_stale_ut"
COLLECT_MISMATCH_OP="$TMP_DIR/generic_collect_mismatch"
BAD_PROVENANCE_OP="$TMP_DIR/generic_bad_provenance"
WORKER_ROLE_PROVENANCE_OP="$TMP_DIR/generic_worker_role_provenance"
THIN_BLACKBOX_OP="$TMP_DIR/generic_thin_blackbox"
THIN_WHITEBOX_OP="$TMP_DIR/generic_thin_whitebox"
MECHANICAL_BLACKBOX_OP="$TMP_DIR/generic_mechanical_blackbox"
GOLDEN_ONLY_BLACKBOX_OP="$TMP_DIR/generic_golden_only_blackbox"
RANK_BOUNDARY_GAP_OP="$TMP_DIR/generic_rank_boundary_gap"
BAD_DESIGN_CONSTRAINT_OP="$TMP_DIR/generic_bad_design_constraint"
PER_PARAM_NEGATIVE_GAP_OP="$TMP_DIR/generic_per_param_negative_gap"
SCOPE_VIOLATION_OP="$TMP_DIR/generic_scope_violation"

create_fixture "$GOOD_OP" pass
create_fixture "$BUG_OP" implementation_bug
create_fixture "$STALE_UT_OP" pass
create_fixture "$COLLECT_MISMATCH_OP" pass
create_fixture "$BAD_PROVENANCE_OP" pass
create_fixture "$WORKER_ROLE_PROVENANCE_OP" pass
create_fixture "$THIN_BLACKBOX_OP" weak_blackbox
create_fixture "$THIN_WHITEBOX_OP" thin_whitebox
create_fixture "$MECHANICAL_BLACKBOX_OP" mechanical_blackbox
create_fixture "$GOLDEN_ONLY_BLACKBOX_OP" pass
create_fixture "$RANK_BOUNDARY_GAP_OP" missing_rank_boundary
create_fixture "$BAD_DESIGN_CONSTRAINT_OP" pass
create_fixture "$PER_PARAM_NEGATIVE_GAP_OP" per_param_negative_gap
create_fixture "$SCOPE_VIOLATION_OP" pass

mkdir -p "$SCOPE_VIOLATION_OP/issues"
cat > "$SCOPE_VIOLATION_OP/issues/issue_20260516_scope_violation_01.md" <<'EOF'
# Issue: Subagent Search Scope Violation

## Status

- Severity: process
- State: mitigated, follow-up required

## Summary

A subagent broad SDK search produced output containing an external same-name custom OPP path.
EOF

cat > "$BAD_DESIGN_CONSTRAINT_OP/tests/st/design/05_约束定义.yaml" <<'EOF'
metadata:
  operator: generic
factors:
  x.shape: {type: shape, param: x}
  y.shape: {type: shape, param: y}
constraints:
  - id: MATCH-SHAPE
    type: match
    sources: [x.shape]
    targets: [y.shape]
    rule:
      relation: equal_shape
EOF

cat > "$BAD_DESIGN_CONSTRAINT_OP/tests/st/design/07_因子值.csv" <<'EOF'
x.shape,y.shape
"[2, 2]","[2]"
EOF

python3 - "$GOLDEN_ONLY_BLACKBOX_OP" <<'PY'
import json
import sys
from pathlib import Path

op_dir = Path(sys.argv[1])
case_ids = [
    item["case_id"]
    for item in json.loads((op_dir / "tests/st/case_manifest.json").read_text(encoding="utf-8"))["cases"]
    if item["level"] != "L2"
]
(op_dir / "tests/st/test_generic_blackbox.cpp").write_text(
    '#include <iostream>\n'
    'bool RunGoldenFormula(const char* case_id) { (void)case_id; return true; }\n'
    'int main() {\n'
    + "".join(
        f'  std::cout << "CASE_ID {case_id} " << (RunGoldenFormula("{case_id}") ? "PASS" : "FAIL") << "\\n";\n'
        for case_id in case_ids
    )
    + '  return 0;\n'
    '}\n',
    encoding="utf-8",
)
(op_dir / "tests/st/run.sh").write_text(
    "#!/usr/bin/env bash\nset -euo pipefail\n"
    "g++ -std=c++17 tests/st/test_generic_blackbox.cpp -o /tmp/generic_golden_only\n"
    "/tmp/generic_golden_only\n",
    encoding="utf-8",
)
PY

cat > "$STALE_UT_OP/tests/ut/test_generic.cpp" <<'EOF'
void TestGenericUt() {
    auto x1 = MakeTensor();
    auto x2 = MakeTensor();
    auto output = MakeTensor();
    RunGeneric(x1, x2, output);
}
EOF

cat > "$COLLECT_MISMATCH_OP/tests/whitebox/results/pytest_collect.json" <<'EOF'
{"schema_version": 1, "collected_case_ids": ["WB_GENERIC_001"]}
EOF

python3 - "$BAD_PROVENANCE_OP/tests/st/design/provenance.json" <<'PY'
import json
import sys
path = sys.argv[1]
data = json.loads(open(path, encoding="utf-8").read())
data["invoked_by"] = "main_agent"
open(path, "w", encoding="utf-8").write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
PY

python3 - "$WORKER_ROLE_PROVENANCE_OP/tests/st/design/provenance.json" <<'PY'
import json
import sys
path = sys.argv[1]
data = json.loads(open(path, encoding="utf-8").read())
data["invoked_by"] = "current_tmux_worker"
data["workflow_role"] = "ascendc-ops-tester"
data["actual_execution"] = {
    "agent_process_spawned": False,
    "subagent_invoked": False,
    "codex_exec_used": False,
}
open(path, "w", encoding="utf-8").write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
PY

if [ -f "$VALIDATOR" ]; then
    run_expect_pass "CP2 passes complete blackbox evidence" \
        python3 "$VALIDATOR" --stage cp2 --operator-dir "$GOOD_OP"
    run_expect_pass "CP3 passes complete blackbox and whitebox evidence" \
        python3 "$VALIDATOR" --stage cp3 --operator-dir "$GOOD_OP"
    run_expect_fail "CP2 catches stale UT source residue" "x1" \
        python3 "$VALIDATOR" --stage cp2 --operator-dir "$STALE_UT_OP"
    run_expect_fail "CP3 catches implementation result mismatch" "generic_l1" \
        python3 "$VALIDATOR" --stage cp3 --operator-dir "$BUG_OP"
    run_expect_fail "CP3 catches whitebox collect mismatch" "missing_in_collect" \
        python3 "$VALIDATOR" --stage cp3 --operator-dir "$COLLECT_MISMATCH_OP"
    run_expect_fail "CP2 catches forged blackbox provenance" "invoked_by" \
        python3 "$VALIDATOR" --stage cp2 --operator-dir "$BAD_PROVENANCE_OP"
    run_expect_fail "CP2 rejects current-worker blackbox role override" "current_tmux_worker" \
        python3 "$VALIDATOR" --stage cp2 --operator-dir "$WORKER_ROLE_PROVENANCE_OP"
    run_expect_fail "CP2 rejects semantically thin blackbox coverage" "blackbox semantic coverage" \
        python3 "$VALIDATOR" --stage cp2 --operator-dir "$THIN_BLACKBOX_OP"
    run_expect_fail "CP3 rejects semantically thin whitebox coverage" "whitebox semantic coverage" \
        python3 "$VALIDATOR" --stage cp3 --operator-dir "$THIN_WHITEBOX_OP"
    run_expect_fail "CP2 rejects missing max-rank boundary coverage" "max-rank" \
        python3 "$VALIDATOR" --stage cp2 --operator-dir "$RANK_BOUNDARY_GAP_OP"
    run_expect_fail "CP2 rejects blackbox design factor constraint mismatch" "MATCH-SHAPE" \
        python3 "$VALIDATOR" --stage cp2 --operator-dir "$BAD_DESIGN_CONSTRAINT_OP"
    run_expect_fail "CP2 rejects blackbox per-parameter negative coverage gaps" "per-parameter" \
        python3 "$VALIDATOR" --stage cp2 --operator-dir "$PER_PARAM_NEGATIVE_GAP_OP"
    run_expect_fail "CP2 rejects external same-name scope violation issue" "scope safety violation" \
        python3 "$VALIDATOR" --stage cp2 --operator-dir "$SCOPE_VIOLATION_OP"
    run_expect_fail "CP2 rejects blackbox results without executable case-id evidence" "blackbox execution evidence" \
        python3 "$VALIDATOR" --stage cp2 --operator-dir "$MECHANICAL_BLACKBOX_OP"
    run_expect_fail "CP2 rejects golden-only ST marked as non-smoke" "implementation invocation" \
        python3 "$VALIDATOR" --stage cp2 --operator-dir "$GOLDEN_ONLY_BLACKBOX_OP"
fi

echo ""
echo "========================================"
echo -e " ${BOLD}ops-registry validator summary${NC}"
echo "========================================"
echo ""
echo -e "  ${RED}Failed:${NC} $fail_count"
echo ""

if [ "$fail_count" -gt 0 ]; then
    print_status_failed
    exit 1
fi

print_status_passed
