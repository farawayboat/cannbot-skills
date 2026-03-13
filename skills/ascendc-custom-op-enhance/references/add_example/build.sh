#!/bin/bash
# Copyright (c) 2025 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ============================================================================

set -e

SUPPORT_COMPUTE_UNITS=("ascend910b" "ascend910_93" "ascend950")

export BASE_PATH=$(
  cd "$(dirname $0)"
  pwd
)
export BUILD_PATH="${BASE_PATH}/build"
export BUILD_OUT_PATH="${BASE_PATH}/build_out"

CORE_NUMS=$(cat /proc/cpuinfo | grep "processor" | wc -l)
if [ ${CORE_NUMS} -gt 8 ]; then
  CORE_NUMS=8
fi

usage() {
  echo "Build script for add_example operator"
  echo "Usage: bash build.sh [OPTIONS]"
  echo ""
  echo "Options:"
  echo "  -h, --help              Print this help message"
  echo "  -j[n]                   Compile thread nums, default is ${CORE_NUMS}, eg: -j8"
  echo "  --soc=soc_version       Compile for specified Ascend SoC (ascend910b, ascend910_93, ascend950)"
  echo "  --pkg                   Build run package with kernel bin (requires NPU environment)"
  echo "  --make_clean            Clean build artifacts"
  echo "  -u, --ut                Run UT (Unit Tests)"
  echo "  -s, --st                Run ST (System Tests)"
  echo "  -a, --all               Run all tests (UT + ST)"
  echo ""
  echo "Examples:"
  echo "  bash build.sh --pkg --soc=ascend910b -j8"
  echo "  bash build.sh --make_clean"
  echo "  bash build.sh -u                # Run UT tests"
  echo "  bash build.sh -s                # Run ST tests (Mock mode)"
  echo "  bash build.sh -a                # Run all tests (UT + ST)"
}

check_compute_unit() {
  local unit="$1"
  for support_unit in "${SUPPORT_COMPUTE_UNITS[@]}"; do
    if [[ "$unit" == "$support_unit" ]]; then
      return 0
    fi
  done
  return 1
}

clean_build() {
  if [ -d "${BUILD_PATH}" ]; then
    echo "Cleaning build directory..."
    rm -rf ${BUILD_PATH}/*
  fi
}

clean_build_out() {
  if [ -d "${BUILD_OUT_PATH}" ]; then
    echo "Cleaning build_out directory..."
    rm -rf ${BUILD_OUT_PATH}/*
  fi
}

# Default values
THREAD_NUM=${CORE_NUMS}
COMPUTE_UNIT=""
ENABLE_PACKAGE=FALSE
ENABLE_CLEAN=FALSE
RUN_UT=FALSE
RUN_ST=FALSE

# Parse arguments
while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    -j*)
      THREAD_NUM="${1:2}"
      if [ -z "$THREAD_NUM" ]; then
        THREAD_NUM=${CORE_NUMS}
      fi
      shift
      ;;
    -u|--ut)
      RUN_UT=true
      shift
      ;;
    -s|--st)
      RUN_ST=true
      shift
      ;;
    -a|--all)
      RUN_UT=true
      RUN_ST=true
      shift
      ;;
    --pkg)
      ENABLE_PACKAGE=TRUE
      shift
      ;;
    --make_clean)
      ENABLE_CLEAN=TRUE
      shift
      ;;
    --soc=*)
      COMPUTE_UNIT="${1#*=}"
      shift
      ;;
    -*)
      echo "[ERROR] Invalid option: $1"
      usage
      exit 1
      ;;
    *)
      echo "[ERROR] Unexpected argument: $1"
      usage
      exit 1
      ;;
  esac
done

# Handle clean
if [ "$ENABLE_CLEAN" = "TRUE" ]; then
  clean_build
  clean_build_out
  exit 0
fi

# Check required parameters
if [ -z "$COMPUTE_UNIT" ]; then
  echo "[ERROR] --soc parameter is required"
  usage
  exit 1
fi

# Validate compute unit
if [ -n "$COMPUTE_UNIT" ]; then
  COMPUTE_UNIT=$(echo "$COMPUTE_UNIT" | tr '[:upper:]' '[:lower:]')
  if ! check_compute_unit "$COMPUTE_UNIT"; then
    echo "[ERROR] Invalid SoC version: $COMPUTE_UNIT"
    echo "[INFO] Supported SoC versions: ${SUPPORT_COMPUTE_UNITS[@]}"
    exit 1
  fi
  echo "[INFO] Compile for SoC: ${COMPUTE_UNIT}"
fi

# Prepare cmake arguments
CMAKE_ARGS=""
if [ -n "$COMPUTE_UNIT" ]; then
  CMAKE_ARGS="$CMAKE_ARGS -DASCEND_COMPUTE_UNIT=$COMPUTE_UNIT"
fi

if [ "$ENABLE_PACKAGE" = "TRUE" ]; then
  CMAKE_ARGS="$CMAKE_ARGS -DENABLE_PACKAGE=TRUE"
fi

# Create build directory
if [ ! -d "${BUILD_PATH}" ]; then
  mkdir -p "${BUILD_PATH}"
fi

# Clean CMakeCache
[ -f "${BUILD_PATH}/CMakeCache.txt" ] && rm -f ${BUILD_PATH}/CMakeCache.txt

# Configure
echo "----------------------------------------------------------------"
echo "[INFO] Configuring project..."
echo "[INFO] CMAKE_ARGS: ${CMAKE_ARGS}"
cd "${BUILD_PATH}" && cmake ${CMAKE_ARGS} ..

# Build
echo "----------------------------------------------------------------"
echo "[INFO] Building project with ${THREAD_NUM} threads..."
cmake --build . -- -j ${THREAD_NUM}

# Package (requires NPU for kernel compilation)
if [ "$ENABLE_PACKAGE" = "TRUE" ]; then
  echo "----------------------------------------------------------------"
  echo "[INFO] Building kernel binaries (requires NPU for kernel compilation)..."
  cmake --build . --target binary -- -j ${THREAD_NUM}
  echo "----------------------------------------------------------------"
  echo "[INFO] Building package..."
  cmake --build . --target package -- -j ${THREAD_NUM}
  echo "[INFO] Package built successfully: ${BUILD_PATH}/custom_opp_ubuntu_aarch64.run"
fi

echo "----------------------------------------------------------------"
echo "[INFO] Build completed successfully!"

# Run UT tests
if [ "$RUN_UT" = true ]; then
  echo "----------------------------------------------------------------"
  echo "[INFO] Running UT tests..."
  cd "${BASE_PATH}/tests/ut"
  ./run.sh
  UT_RESULT=$?
  cd - > /dev/null
  if [ $UT_RESULT -ne 0 ]; then
    echo "[ERROR] UT tests failed"
    exit 1
  fi
  echo "[INFO] UT tests completed successfully!"
fi

# Run ST tests
if [ "$RUN_ST" = true ]; then
  echo "----------------------------------------------------------------"
  echo "[INFO] Running ST tests (Real mode)..."
  cd "${BASE_PATH}/tests/st"
  ./run.sh
  ST_RESULT=$?
  cd - > /dev/null
  if [ $ST_RESULT -ne 0 ]; then
    echo "[ERROR] ST tests failed"
    exit 1
  fi
  echo "[INFO] ST tests completed successfully!"
fi
  echo "[INFO] ST tests completed successfully!"
fi

if [ "$RUN_UT" = true ] || [ "$RUN_ST" = true ]; then
  echo "----------------------------------------------------------------"
  echo "[INFO] All tests completed successfully!"
fi
