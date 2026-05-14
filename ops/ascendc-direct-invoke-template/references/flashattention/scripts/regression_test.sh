#!/bin/bash
# FA 类算子全量回归测试模板
#
# 用法：
#   bash scripts/regression_test.sh                    # 默认前缀 fa_
#   BIN_PREFIX=gqa_ bash scripts/regression_test.sh    # 自定义前缀
#   BIN_PREFIX=mha_ bash scripts/regression_test.sh
#
# 假设算子按以下命名编译 4 个 target（K23 编译宏分离）：
#   ${BIN_PREFIX}fp16_noncausal
#   ${BIN_PREFIX}fp16_causal
#   ${BIN_PREFIX}bf16_noncausal
#   ${BIN_PREFIX}bf16_causal
#
# 旧版 gqa_custom* 命名兼容：通过 export BIN_PREFIX_LEGACY=1 启用旧命名兼容。
#
# 设计：
#   1. 每个用例前清理 build/input/、build/output/、build/test/
#   2. 编译产物保留，避免每用例重新 cmake/make
#   3. 末尾输出通过率、失败用例及 max_diff

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GQA_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
BUILD_DIR="${GQA_DIR}/build"

# 二进制命名前缀（可通过环境变量覆盖）
BIN_PREFIX="${BIN_PREFIX:-fa_}"

# 兼容旧版 gqa_custom / gqa_custom_bf16 命名
if [ "${BIN_PREFIX_LEGACY:-0}" = "1" ]; then
    KERNEL_BIN_FP16="${BUILD_DIR}/gqa_custom"
    KERNEL_BIN_BF16="${BUILD_DIR}/gqa_custom_bf16"
    KERNEL_BIN_FP16_CAUSAL="${BUILD_DIR}/gqa_custom_causal"
    KERNEL_BIN_BF16_CAUSAL="${BUILD_DIR}/gqa_custom_bf16_causal"
else
    KERNEL_BIN_FP16="${BUILD_DIR}/${BIN_PREFIX}fp16_noncausal"
    KERNEL_BIN_BF16="${BUILD_DIR}/${BIN_PREFIX}bf16_noncausal"
    KERNEL_BIN_FP16_CAUSAL="${BUILD_DIR}/${BIN_PREFIX}fp16_causal"
    KERNEL_BIN_BF16_CAUSAL="${BUILD_DIR}/${BIN_PREFIX}bf16_causal"
fi

cd "${GQA_DIR}"

# CANN 环境
if [ -z "${ASCEND_HOME_PATH:-}" ]; then
    if [ -f /home/developer/Ascend/cann-9.0.0/set_env.sh ]; then
        source /home/developer/Ascend/cann-9.0.0/set_env.sh > /dev/null 2>&1
    fi
fi

if [ ! -x "${KERNEL_BIN_FP16}" ]; then
    echo "ERROR: ${KERNEL_BIN_FP16} 不存在或不可执行，请先 bash run.sh 完成一次编译" >&2
    exit 2
fi
if [ ! -x "${KERNEL_BIN_BF16}" ]; then
    echo "WARN: ${KERNEL_BIN_BF16} 不存在，bf16 用例将被跳过 (cd build && make ${BIN_PREFIX}bf16_noncausal)" >&2
fi
if [ ! -x "${KERNEL_BIN_FP16_CAUSAL}" ]; then
    echo "WARN: ${KERNEL_BIN_FP16_CAUSAL} 不存在，fp16 causal 用例将被跳过" >&2
fi
if [ ! -x "${KERNEL_BIN_BF16_CAUSAL}" ]; then
    echo "WARN: ${KERNEL_BIN_BF16_CAUSAL} 不存在，bf16 causal 用例将被跳过" >&2
fi

PASS_CNT=0
FAIL_CNT=0
declare -a RESULTS

run_case() {
    local id="$1" desc="$2" B="$3" Sq="$4" Sk="$5" Nq="$6" Nkv="$7" D="$8" causal="$9" dtype="${10}" atol="${11}"

    # 选择 kernel 二进制（K23 编译宏分离：fp16/bf16 × causal/non-causal 四路独立编译）
    local kernel_bin
    if [ "${dtype}" = "bf16" ]; then
        if [ "${causal}" -eq 1 ]; then
            kernel_bin="${KERNEL_BIN_BF16_CAUSAL}"
            if [ ! -x "${kernel_bin}" ]; then
                printf "[%-3s] %-30s -> SKIP (no bf16 causal binary)\n" "${id}" "${desc}"
                FAIL_CNT=$((FAIL_CNT+1))
                RESULTS+=("${id}|${desc}|缺少 bf16 causal 二进制|")
                return 1
            fi
        else
            kernel_bin="${KERNEL_BIN_BF16}"
            if [ ! -x "${kernel_bin}" ]; then
                printf "[%-3s] %-30s -> SKIP (no bf16 binary)\n" "${id}" "${desc}"
                FAIL_CNT=$((FAIL_CNT+1))
                RESULTS+=("${id}|${desc}|缺少 bf16 二进制|")
                return 1
            fi
        fi
    else
        if [ "${causal}" -eq 1 ]; then
            kernel_bin="${KERNEL_BIN_FP16_CAUSAL}"
            if [ ! -x "${kernel_bin}" ]; then
                printf "[%-3s] %-30s -> SKIP (no fp16 causal binary)\n" "${id}" "${desc}"
                FAIL_CNT=$((FAIL_CNT+1))
                RESULTS+=("${id}|${desc}|缺少 fp16 causal 二进制|")
                return 1
            fi
        else
            kernel_bin="${KERNEL_BIN_FP16}"
            if [ ! -x "${kernel_bin}" ]; then
                printf "[%-3s] %-30s -> SKIP (no fp16 binary)\n" "${id}" "${desc}"
                FAIL_CNT=$((FAIL_CNT+1))
                RESULTS+=("${id}|${desc}|缺少 fp16 二进制|")
                return 1
            fi
        fi
    fi

    # ---- 关键：每用例前清理 input/output/test，保留 build 目录与 kernel 二进制 ----
    rm -rf "${BUILD_DIR}/input" "${BUILD_DIR}/output" "${BUILD_DIR}/test"
    mkdir -p "${BUILD_DIR}/input" "${BUILD_DIR}/output"

    # ---- 生成测试数据 ----
    local gen_args="--B ${B} --Sq ${Sq} --Sk ${Sk} --Nq ${Nq} --Nkv ${Nkv} --D ${D} --dtype ${dtype}"
    if [ "${causal}" -eq 1 ]; then gen_args="${gen_args} --causal"; fi

    local gen_log
    if ! gen_log=$(cd "${BUILD_DIR}" && python3 "${GQA_DIR}/scripts/gen_data.py" ${gen_args} 2>&1); then
        printf "[%-3s] %-30s -> ERROR (gen_data) | %s\n" "${id}" "${desc}" "$(echo "${gen_log}" | tail -1)"
        FAIL_CNT=$((FAIL_CNT+1))
        RESULTS+=("${id}|${desc}|gen_data 失败|${gen_log}")
        return 1
    fi

    # ---- 运行 Kernel ----
    local run_log
    if ! run_log=$(cd "${BUILD_DIR}" && "${kernel_bin}" "${B}" "${Sq}" "${Sk}" "${Nq}" "${Nkv}" "${D}" "${causal}" 2>&1); then
        printf "[%-3s] %-30s -> ERROR (kernel run) | %s\n" "${id}" "${desc}" "$(echo "${run_log}" | tail -1)"
        FAIL_CNT=$((FAIL_CNT+1))
        RESULTS+=("${id}|${desc}|kernel 运行失败|${run_log}")
        return 1
    fi

    if [ ! -f "${BUILD_DIR}/output/output.bin" ]; then
        printf "[%-3s] %-30s -> ERROR (no output.bin)\n" "${id}" "${desc}"
        FAIL_CNT=$((FAIL_CNT+1))
        RESULTS+=("${id}|${desc}|output.bin 缺失|")
        return 1
    fi

    # ---- 精度验证 ----
    local verify_log
    verify_log=$(cd "${BUILD_DIR}" && python3 "${GQA_DIR}/scripts/verify_result.py" \
        output/output.bin output/golden.bin --dtype "${dtype}" --atol "${atol}" 2>&1)
    local verify_rc=$?

    local max_diff
    max_diff=$(echo "${verify_log}" | grep "max abs diff" | awk '{print $NF}' | head -1)
    [ -z "${max_diff}" ] && max_diff="N/A"

    if [ ${verify_rc} -eq 0 ]; then
        printf "[%-3s] %-30s -> PASS  max_diff=%-12s atol=%s  (B=%s Sq=%s Sk=%s Nq=%s Nkv=%s D=%s causal=%s dtype=%s)\n" \
            "${id}" "${desc}" "${max_diff}" "${atol}" "${B}" "${Sq}" "${Sk}" "${Nq}" "${Nkv}" "${D}" "${causal}" "${dtype}"
        PASS_CNT=$((PASS_CNT+1))
        return 0
    else
        printf "[%-3s] %-30s -> FAIL  max_diff=%-12s atol=%s  (B=%s Sq=%s Sk=%s Nq=%s Nkv=%s D=%s causal=%s dtype=%s)\n" \
            "${id}" "${desc}" "${max_diff}" "${atol}" "${B}" "${Sq}" "${Sk}" "${Nq}" "${Nkv}" "${D}" "${causal}" "${dtype}"
        FAIL_CNT=$((FAIL_CNT+1))
        RESULTS+=("${id}|${desc}|max_diff=${max_diff} atol=${atol}|")
        return 1
    fi
}

echo "========== Round 5 全量回归 (30 用例：25 基线 + 5 D≤512) =========="
echo

#       ID    desc                          B  Sq   Sk   Nq  Nkv D    causal dtype atol
# C1-C2 基线
run_case C1   "Nq=1 基线"                    1  16   64   1   1   128  0      fp16  2e-3
run_case C2   "Nq=4 GQA 基线"                1  16   64   4   2   128  0      fp16  2e-3

# C3-C6 多 S2 块（Sk=128/192/256/512）
run_case C3   "Sk=128 多S2 (2块)"            1  16   128  1   1   128  0      fp16  2e-3
run_case C4   "Sk=192 多S2 (3块)"            1  16   192  1   1   128  0      fp16  2e-3
run_case C5   "Sk=256 多S2 (4块)"            1  16   256  1   1   128  0      fp16  2e-3
run_case C6   "Sk=512 多S2 (8块)"            1  16   512  1   1   128  0      fp16  2e-3

# C7-C9 非对齐 Sk (33/47/65)
run_case C7   "Sk=33 非对齐"                 1  16   33   1   1   128  0      fp16  2e-3
run_case C8   "Sk=47 非对齐"                 1  16   47   1   1   128  0      fp16  2e-3
run_case C9   "Sk=65 非对齐"                 1  16   65   1   1   128  0      fp16  2e-3

# C10-C11 16 倍非 s2Base (48/80)
run_case C10  "Sk=48 (16x)"                  1  16   48   1   1   128  0      fp16  2e-3
run_case C11  "Sk=80 (16x)"                  1  16   80   1   1   128  0      fp16  2e-3

# C12 Causal Sq=Sk=16
run_case C12  "Causal Sq=Sk=16"              1  16   16   1   1   128  1      fp16  6e-3

# C13-C14 大 Sq
run_case C13  "Sq=128"                       1  128  64   1   1   128  0      fp16  2e-3
run_case C14  "Sq=256"                       1  256  64   1   1   128  0      fp16  2e-3

# C15-C17 B>1
run_case C15  "B=2"                          2  16   64   1   1   128  0      fp16  2e-3
run_case C16  "B=2 Sq=128"                   2  128  64   1   1   128  0      fp16  2e-3
run_case C17  "B=2 Sk=192"                   2  16   192  1   1   128  0      fp16  2e-3

# C18-C19 GQA 分组
run_case C18  "GQA gSize=4 (Nq=8/Nkv=2)"     1  16   64   8   2   128  0      fp16  2e-3
run_case C19  "GQA gSize=8 (Nq=16/Nkv=2)"    1  16   64   16  2   128  0      fp16  2e-3

# C20 D=64
run_case C20  "D=64"                         1  16   64   1   1   64   0      fp16  2e-3

# C21 D=128 大配置综合 (B=2 + GQA + 多S2 + 大Sq)
run_case C21  "综合 B=2 GQA Sq=128 Sk=192"   2  128  192  4   2   128  0      fp16  2e-3

# C22 bf16 基线
run_case C22  "bf16 基线"                    1  16   64   1   1   128  0      bf16  3e-3

# C23 bf16 多 S2 块
run_case C23  "bf16 多S2 (Sk=192)"           1  16   192  1   1   128  0      bf16  3e-3

# C24 bf16 + Causal
run_case C24  "bf16 Causal"                  1  16   16   1   1   128  1      bf16  6e-3

# C25 bf16 + GQA
run_case C25  "bf16 GQA (Nq=4/Nkv=2)"        1  16   64   4   2   128  0      bf16  3e-3

# ---------------- Post-Phase 6: D≤512 适配 ----------------
# C26-C30 D=256/512 新增用例（覆盖 fp16 / bf16 / causal / 用户原始报错场景）
# D=512 场景 atol 放宽至 5e-3：headDim 增大 3x/7x，PV 累加链路长，
#   fp16 累加误差相应增长；实测 D=512 max_diff ≈ 1-3e-3，留 5e-3 余量。
# D=256 atol=3e-3（介于 D=128 2e-3 与 D=512 5e-3 之间）。
run_case C26  "D=256 fp16 基线"              1  16   64   1   1   256  0      fp16  3e-3
run_case C27  "D=512 fp16 典型"              1  16   64   1   1   512  0      fp16  5e-3
run_case C28  "D=512 fp16 用户原始报错"       16 1    1024 32  1   512  0      fp16  5e-3
run_case C29  "D=512 fp16 causal"            1  16   16   1   1   512  1      fp16  8e-3
run_case C30  "D=512 bf16"                   1  16   64   1   1   512  0      bf16  8e-3

TOTAL=$((PASS_CNT+FAIL_CNT))
echo
echo "========== 汇总 =========="
echo "通过: ${PASS_CNT} / ${TOTAL}"
echo "失败: ${FAIL_CNT} / ${TOTAL}"
if [ ${TOTAL} -gt 0 ]; then
    PCT=$(python3 -c "print(f'{${PASS_CNT}/${TOTAL}*100:.1f}')")
    echo "通过率: ${PCT}%"
fi

if [ ${FAIL_CNT} -gt 0 ]; then
    echo
    echo "失败用例详情:"
    for r in "${RESULTS[@]}"; do
        IFS='|' read -r id desc reason _ <<<"$r"
        printf "  %-4s %-30s | %s\n" "${id}" "${desc}" "${reason}"
    done
fi

# 退出码：0=全通过；1=有失败但通过率>=95%；2=通过率<95%
if [ ${FAIL_CNT} -eq 0 ]; then
    exit 0
elif [ ${TOTAL} -gt 0 ] && [ $((PASS_CNT*100/TOTAL)) -ge 95 ]; then
    exit 1
else
    exit 2
fi
