#!/bin/bash
set -e

BASE_PATH=$(cd "$(dirname "$0")" && pwd)
BUILD_PATH="${BASE_PATH}/build"

CORE_NUMS=$(cat /proc/cpuinfo | grep "processor" | wc -l)
if [ ${CORE_NUMS} -gt 8 ]; then
  CORE_NUMS=8
fi

usage() {
  echo "Build script for {{op_name}}"
  echo "Usage: bash build.sh [OPTIONS]"
  echo ""
  echo "Options:"
  echo "  -h, --help    Print this help message"
  echo "  --run         Build and run the binary"
  echo "  --clean       Remove build directory"
  echo "  -j[n]         Parallel build threads (default: ${CORE_NUMS})"
}

# Default values
THREAD_NUM=${CORE_NUMS}
DO_RUN=false
DO_CLEAN=false

# Parse arguments
while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    --run)
      DO_RUN=true
      shift
      ;;
    --clean)
      if [ -d "${BUILD_PATH}" ]; then
        echo "[INFO] Removing build directory..."
        rm -rf "${BUILD_PATH}"
      fi
      DO_CLEAN=true
      shift
      ;;
    -j*)
      THREAD_NUM="${1:2}"
      if [ -z "$THREAD_NUM" ]; then
        THREAD_NUM=${CORE_NUMS}
      fi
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

if [ "$DO_CLEAN" = true ]; then
  echo "[INFO] Clean complete."
  exit 0
fi

# Create build directory
if [ ! -d "${BUILD_PATH}" ]; then
  mkdir -p "${BUILD_PATH}"
fi

# Configure
echo "----------------------------------------------------------------"
echo "[INFO] Configuring project..."
cd "${BUILD_PATH}" && cmake ..

# Build
echo "----------------------------------------------------------------"
echo "[INFO] Building with ${THREAD_NUM} threads..."
cmake --build . -- -j "${THREAD_NUM}"

# Check binary
BINARY="${BUILD_PATH}/{{op_name}}"
if [ ! -f "${BINARY}" ]; then
  echo "[ERROR] Binary not found: ${BINARY}"
  exit 1
fi
echo "[INFO] Build succeeded: ${BINARY}"

# Run if requested
if [ "$DO_RUN" = true ]; then
  echo "----------------------------------------------------------------"
  echo "[INFO] Running ${BINARY}..."
  cd "${BASE_PATH}"
  "${BINARY}"
fi
