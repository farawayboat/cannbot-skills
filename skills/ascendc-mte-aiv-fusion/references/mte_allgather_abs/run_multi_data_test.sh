#!/bin/bash
set -e

# ============================================================================
# Ascend C MTE+AIV 融合算子多数据量测试脚本（AllGather + Abs）
#
# 用法：bash run_multi_data_test.sh
#
# 流程：编译 → 按数据量遍历 → 多 rank 并行执行 → 精度验证 → 汇总报告
#
# 前置条件：
#   - ASCEND_HOME_PATH 已配置
#   - HCCL 集群资源已就绪（rank_table / topo 文件）
# ============================================================================

# 定位脚本目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 检查并加载 CANN 环境
[ -n "${ASCEND_HOME_PATH:-}" ] || { echo "ERROR: ASCEND_HOME_PATH 未设置，请先配置 CANN 环境" >&2; exit 1; }
source "${ASCEND_HOME_PATH}/set_env.sh" || { echo "ERROR: set_env.sh 执行失败" >&2; exit 1; }

# ---------- 可调参数 ----------
RANK_SIZE=4                                    # [MODIFY] 参与集合通信的 rank 数
BLOCK_NUM=64                                   # [MODIFY] 每个 rank 使用的 AI Core block 数
DATA_BASE_DIR="${SCRIPT_DIR}/test_data"        # 测试数据归档根目录

# 测试数据量列表（总元素数，会被 RANK_SIZE 均分到每个 rank）
TEST_DATA_LENS=(64 512 4096 16384 65536 262144 1048576)
# ---------- 可调参数结束 ----------

# 将编译产物 lib 目录加入动态库搜索路径
BUILD_DIR="${SCRIPT_DIR}/build"
export LD_LIBRARY_PATH=${BUILD_DIR}/lib:$LD_LIBRARY_PATH

# ============================================================================
# run_single_test: 单个数据量的完整测试
#   1. RANK_SIZE 个 rank 并行启动
#   2. 等待所有 rank 完成
#   3. 检查每个 rank 的输出文件
#   4. 调用 verify_precision.py 做 NPU vs CPU 对比
# ============================================================================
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

    # 并行启动所有 rank 进程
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

    # 等待所有 rank 进程结束，收集退出码
    local all_ok=1
    for pid in "${pids[@]}"; do
        wait $pid 2>/dev/null
        local exit_code=$?
        if [ $exit_code -ne 0 ]; then
            echo "  FAIL: rank process exited with code ${exit_code}"
            all_ok=0
        fi
    done

    # 如果有 rank 异常退出，打印各 rank 日志尾部辅助定位
    if [ $all_ok -ne 1 ]; then
        echo "  FAIL: Some ranks failed"
        for rank in $(seq 0 $((RANK_SIZE - 1))); do
            echo "  --- Rank ${rank} log ---"
            tail -5 /tmp/all_gather_abs_rank${rank}_dl${data_len}.log 2>/dev/null || echo "  (no log)"
        done
        return 1
    fi

    # 检查每个 rank 是否产出了 output_rank{N}.bin
    for rank in $(seq 0 $((RANK_SIZE - 1))); do
        if [ ! -f "${out_dir}/output_rank${rank}.bin" ]; then
            echo "  FAIL: ${out_dir}/output_rank${rank}.bin not found"
            return 1
        fi
    done

    # 精度验证：NPU 输出 vs CPU 参考实现（FP16 atol=1e-3, rtol=5e-4）
    python3 ${SCRIPT_DIR}/scripts/verify_precision.py --data_dir "$out_dir" 2>&1 || {
        echo "  FAIL: Precision verification failed"
        return 1
    }

    echo "  PASS (data archived in ${out_dir}/)"
    return 0
}

# ---------- 主流程 ----------

# Step 1: 编译
echo "=== Building ==="
bash build.sh

# Step 2: 多数据量遍历测试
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
    # 跳过不满足对齐要求的数据量：
    #   - 总量必须能被 RANK_SIZE 整除
    #   - 每 rank 数据量必须 16 对齐（FP16 一 block 8元素 × 2副本 = 16）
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

# Step 3: 汇总报告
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
