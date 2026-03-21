#!/bin/bash
# ReduceNansum UT runner
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BUILD_DIR="${SCRIPT_DIR}/build"

# Clean and rebuild
rm -rf "${BUILD_DIR}"
mkdir -p "${BUILD_DIR}"
cd "${BUILD_DIR}"

cmake .. -DCMAKE_BUILD_TYPE=Debug
make -j8

# Run UT
echo "================================================================"
echo "[INFO] Running op_host UT..."
echo "================================================================"

export LD_LIBRARY_PATH="${ASCEND_HOME_PATH}/lib64:${ASCEND_HOME_PATH}/aarch64-linux/lib64:${LD_LIBRARY_PATH}"

cd "${BUILD_DIR}/op_host"
./reduce_nansum_op_host_ut --gtest_print_time=0
UT_RESULT=$?

echo "================================================================"
if [ $UT_RESULT -eq 0 ]; then
    echo "[INFO] UT PASSED"
else
    echo "[ERROR] UT FAILED"
fi
echo "================================================================"
exit $UT_RESULT
