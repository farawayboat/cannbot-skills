#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

[ -n "${ASCEND_HOME_PATH:-}" ] || { echo "ERROR: ASCEND_HOME_PATH 未设置，请先配置 CANN 环境" >&2; exit 1; }
source "${ASCEND_HOME_PATH}/set_env.sh" || { echo "ERROR: set_env.sh 执行失败" >&2; exit 1; }

# ---------- 可调参数 ----------
RANK_SIZE=4
BLOCK_NUM=64
DATA_BASE_DIR="${SCRIPT_DIR}/test_data"
TEST_DATA_LENS=(64 4096 1048576 8 20 100 500 10000)
# ---------- 可调参数结束 ----------

BUILD_DIR="${SCRIPT_DIR}/build"
export LD_LIBRARY_PATH=${BUILD_DIR}/lib:$LD_LIBRARY_PATH

run_single_test() {
    local data_len=$1
    local per_rank_len=$((data_len / RANK_SIZE))
    local out_dir="${DATA_BASE_DIR}/len_${data_len}"

    echo "Testing data_len=${data_len} (per_rank=${per_rank_len}, aligned=$([ $((per_rank_len * 2 % 32)) -eq 0 ] && echo YES || echo NO))"

    mkdir -p "$out_dir"

    local pids=()
    for rank in $(seq 0 $((RANK_SIZE - 1))); do
        ${BUILD_DIR}/test_all_gather_abs \
            --rank_id ${rank} \
            --rank_size ${RANK_SIZE} \
            --data_len ${data_len} \
            --output_dir "$out_dir" \
            > /tmp/all_gather_abs_rank${rank}_dl${data_len}.log 2>&1 &
        pids+=($!)
    done

    local all_ok=1
    for pid in "${pids[@]}"; do
        wait $pid 2>/dev/null || all_ok=0
    done

    if [ $all_ok -ne 1 ]; then
        echo "  FAIL: Some ranks failed"
        tail -n5 /tmp/all_gather_abs_rank*_dl${data_len}.log 2>/dev/null
        return 1
    fi

    ls ${out_dir}/output_rank*.bin >/dev/null 2>&1 || { echo "  FAIL: missing output files"; return 1; }

    python3 ${SCRIPT_DIR}/scripts/verify_precision.py --data_dir "$out_dir" 2>&1 || {
        echo "  FAIL: Precision verification failed"
        return 1
    }

    echo "  PASS (${out_dir}/)"
    return 0
}

# ---------- 主流程 ----------
echo "=== Building ==="
bash build.sh

echo "Tests: ${#TEST_DATA_LENS[@]} cases, lens=[${TEST_DATA_LENS[*]}], archive=${DATA_BASE_DIR}/"

PASSED=0
FAILED=0
FAILED_TESTS=()

for data_len in "${TEST_DATA_LENS[@]}"; do
    if [ $((data_len % RANK_SIZE)) -ne 0 ]; then
        echo "SKIP data_len=${data_len}: not divisible by ${RANK_SIZE}"
        continue
    fi

    if run_single_test $data_len; then
        PASSED=$((PASSED + 1))
    else
        FAILED=$((FAILED + 1))
        FAILED_TESTS+=("$data_len")
    fi
done

echo ""
echo "Summary: Passed=${PASSED}, Failed=${FAILED}${FAILED_TESTS:+ (lens: ${FAILED_TESTS[*]})}"
[ $FAILED -eq 0 ] && echo "ALL PASSED" || echo "SOME FAILED"
