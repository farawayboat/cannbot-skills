#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

[ -n "${ASCEND_HOME_PATH:-}" ] || { echo "ERROR: ASCEND_HOME_PATH 未设置，请先配置 CANN 环境" >&2; exit 1; }
source "${ASCEND_HOME_PATH}/set_env.sh" || { echo "ERROR: set_env.sh 执行失败" >&2; exit 1; }

BUILD_DIR="${SCRIPT_DIR}/build"
export LD_LIBRARY_PATH=${BUILD_DIR}/lib:$LD_LIBRARY_PATH

RANK_SIZE=4
BLOCK_NUM=64
DATA_BASE_DIR="${SCRIPT_DIR}/test_data"

TEST_DATA_LENS=(64 512 4096 16384 65536 262144 1048576)

run_single_test() {
    local data_len=$1
    local per_rank_len=$((data_len / RANK_SIZE))
    local out_dir="${DATA_BASE_DIR}/len_${data_len}"

    echo ""
    echo "=============================================="
    echo "  Testing data_len=${data_len} (per_rank=${per_rank_len})"
    echo "  Output dir: ${out_dir}"
    echo "=============================================="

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
        wait $pid 2>/dev/null
        local exit_code=$?
        if [ $exit_code -ne 0 ]; then
            echo "  FAIL: rank process exited with code ${exit_code}"
            all_ok=0
        fi
    done

    if [ $all_ok -ne 1 ]; then
        echo "  FAIL: Some ranks failed"
        for rank in $(seq 0 $((RANK_SIZE - 1))); do
            echo "  --- Rank ${rank} log ---"
            tail -5 /tmp/all_gather_abs_rank${rank}_dl${data_len}.log 2>/dev/null || echo "  (no log)"
        done
        return 1
    fi

    for rank in $(seq 0 $((RANK_SIZE - 1))); do
        if [ ! -f "${out_dir}/output_rank${rank}.bin" ]; then
            echo "  FAIL: ${out_dir}/output_rank${rank}.bin not found"
            return 1
        fi
    done

    python3 ${SCRIPT_DIR}/scripts/verify_precision.py --data_dir "$out_dir" 2>&1 || {
        echo "  FAIL: Precision verification failed"
        return 1
    }

    echo "  PASS (data archived in ${out_dir}/)"
    return 0
}

echo "=== Building ==="
bash build.sh

echo ""
echo "=== Multi-data verification ==="
echo "  Rank size:  ${RANK_SIZE}"
echo "  Block num:  ${BLOCK_NUM}"
echo "  Data lens:  ${TEST_DATA_LENS[*]}"
echo "  Archive to: ${DATA_BASE_DIR}/"
echo ""

PASSED=0
FAILED=0
FAILED_TESTS=()

for data_len in "${TEST_DATA_LENS[@]}"; do
    if [ $((data_len % RANK_SIZE)) -ne 0 ]; then
        echo "SKIP data_len=${data_len}: not divisible by ${RANK_SIZE}"
        continue
    fi
    per_rank_len=$((data_len / RANK_SIZE))
    if [ $((per_rank_len % 16)) -ne 0 ]; then
        echo "SKIP data_len=${data_len}: perRankLen=${per_rank_len} not aligned to 16"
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
echo "=============================================="
echo "  Test Summary"
echo "=============================================="
echo "  Passed: ${PASSED}"
echo "  Failed: ${FAILED}"
if [ ${#FAILED_TESTS[@]} -gt 0 ]; then
    echo "  Failed data_lens: ${FAILED_TESTS[*]}"
fi
echo "  Data archived in: ${DATA_BASE_DIR}/"
echo "=============================================="

[ $FAILED -eq 0 ] && echo "ALL PASSED" || echo "SOME FAILED"