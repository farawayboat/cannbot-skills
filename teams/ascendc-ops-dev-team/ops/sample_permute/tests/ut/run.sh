#!/bin/bash
# SamplePermute UT test execution script

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="${SCRIPT_DIR}/build"
CLEAN_BUILD=true
VERBOSE=""

show_help() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  -c, --clean      Clean build directory (default: true)"
    echo "  -c false          Incremental build"
    echo "  -v, --verbose    Verbose output"
    echo "  -h, --help       Show help"
}

while [[ $# -gt 0 ]]; do
    case $1 in
        -c|--clean)
            if [ "$2" = "false" ]; then
                CLEAN_BUILD=false
                shift 2
            else
                CLEAN_BUILD=true
                shift
            fi
            ;;
        -v|--verbose)
            VERBOSE="VERBOSE=1"
            shift
            ;;
        -h|--help)
            show_help
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            show_help
            exit 1
            ;;
    esac
done

echo "========================================"
echo "SamplePermute UT Test"
echo "========================================"
echo "Clean build: ${CLEAN_BUILD}"
echo "Work dir: ${SCRIPT_DIR}"
echo "========================================"
echo ""

# Check CANN environment
if [ -z "$ASCEND_HOME_PATH" ]; then
    echo "Warning: ASCEND_HOME_PATH not set"
    echo "Using default: /home/developer/Ascend/cann"
    export ASCEND_HOME_PATH=/home/developer/Ascend/cann
fi

# Detect actual CANN root (handles nested cann-x.y.z/cann-x.y.z/ layout)
CANN_ROOT="${ASCEND_HOME_PATH}"
if [ ! -f "${CANN_ROOT}/lib64/libplatform.so" ]; then
    for d in "${CANN_ROOT}"/cann-*/; do
        if [ -f "${d}lib64/libplatform.so" ]; then
            CANN_ROOT="${d%/}"
            break
        fi
    done
fi
echo "CANN_ROOT (resolved): ${CANN_ROOT}"

export LD_LIBRARY_PATH=${CANN_ROOT}/lib64:${LD_LIBRARY_PATH}

# Clean build
if [ "$CLEAN_BUILD" = true ]; then
    echo "Cleaning build directory..."
    rm -rf "${BUILD_DIR}"
fi

mkdir -p "${BUILD_DIR}"

# CMake configure
echo ""
echo "CMake configure..."
cd "${BUILD_DIR}"
cmake .. ${VERBOSE}

if [ $? -ne 0 ]; then
    echo "Error: CMake configure failed"
    exit 1
fi

# Build
echo ""
echo "Building UT..."
make -j$(nproc) ${VERBOSE}

if [ $? -ne 0 ]; then
    echo "Error: Build failed"
    exit 1
fi

echo "Build succeeded"
echo ""

# Run tests
echo "========================================"
echo "Running UT Tests"
echo "========================================"

FAILED_TESTS=()
PASSED_TESTS=()

echo ""
echo ">>> Running op_host tests <<<"
echo ""
cd "${BUILD_DIR}/op_host"

if [ ! -f "./sample_permute_op_host_ut" ]; then
    echo "Error: op_host UT executable not found"
    FAILED_TESTS+=("op_host")
else
    if ./sample_permute_op_host_ut; then
        PASSED_TESTS+=("op_host")
        echo "[PASS] op_host tests passed"
    else
        FAILED_TESTS+=("op_host")
        echo "[FAIL] op_host tests failed"
    fi
fi

# Results
echo ""
echo "========================================"
echo "Test Results"
echo "========================================"
echo ""

if [ ${#PASSED_TESTS[@]} -gt 0 ]; then
    echo "Passed:"
    for test in "${PASSED_TESTS[@]}"; do
        echo "  - ${test}"
    done
fi

if [ ${#FAILED_TESTS[@]} -gt 0 ]; then
    echo ""
    echo "Failed:"
    for test in "${FAILED_TESTS[@]}"; do
        echo "  - ${test}"
    done
    echo ""
    echo "========================================"
    echo "Result: FAIL"
    echo "========================================"
    exit 1
else
    echo ""
    echo "========================================"
    echo "Result: PASS"
    echo "========================================"
    exit 0
fi
