#!/bin/bash
# setup_simulator.sh — 从 Docker 镜像提取 CANN 仿真器到宿主机
# 用法: bash setup_simulator.sh [--image IMAGE] [--ascend-home PATH]
set -euo pipefail

DOCKER_IMAGE="swr.cn-north-4.myhuaweicloud.com/ci_cann/ubuntu24.04_arm:Devloper-A5-v1.1"
ASCEND_HOME="${ASCEND_HOME_PATH:-/home/developer/Ascend/cann-9.0.0}"
CONTAINER_CANN="/home/developer/Ascend/cann-9.0.0"
ARCH=$(uname -m)
ARCH_DIR="${ARCH}-linux"

while [[ $# -gt 0 ]]; do
    case $1 in
        --image) DOCKER_IMAGE="$2"; shift 2;;
        --ascend-home) ASCEND_HOME="$2"; shift 2;;
        --help|-h)
            echo "Usage: bash setup_simulator.sh [--image IMAGE] [--ascend-home PATH]"
            echo ""
            echo "Extracts the CANN simulator libraries from a Docker image into the"
            echo "host CANN installation, so TTK can run simulation without Docker."
            echo ""
            echo "Options:"
            echo "  --image IMAGE       Docker image containing CANN simulator"
            echo "                      (default: Devloper-A5-v1.1)"
            echo "  --ascend-home PATH  Host CANN installation path"
            echo "                      (default: \$ASCEND_HOME_PATH)"
            exit 0;;
        *) echo "Unknown option: $1"; exit 1;;
    esac
done

HOST_SIM_DIR="${ASCEND_HOME}/${ARCH_DIR}/simulator"
HOST_LIB_DIR="${ASCEND_HOME}/${ARCH_DIR}/lib64"

echo "=== TTK Simulator Setup ==="
echo "Docker image:  ${DOCKER_IMAGE}"
echo "ASCEND_HOME:   ${ASCEND_HOME}"
echo "Architecture:  ${ARCH_DIR}"
echo "Simulator dir: ${HOST_SIM_DIR}"
echo ""

# --- Step 1: Check ASCEND_HOME ---
if [ ! -d "${ASCEND_HOME}" ]; then
    echo "[ERROR] ASCEND_HOME does not exist: ${ASCEND_HOME}"
    exit 1
fi

# --- Step 2: Check if simulator already installed ---
if [ -f "${HOST_SIM_DIR}/dav_3510/camodel/libruntime_camodel.so" ]; then
    echo "[OK] Simulator already installed at ${HOST_SIM_DIR}/dav_3510/camodel/"
    if [ ! -e "${HOST_SIM_DIR}/Ascend950PR_9599" ]; then
        echo "[FIX] Creating missing Ascend950PR_9599 symlink..."
        sudo ln -sf dav_3510 "${HOST_SIM_DIR}/Ascend950PR_9599"
    fi
    echo "[OK] Setup complete."
    exit 0
fi

# --- Step 3: Check Docker ---
if ! command -v docker &>/dev/null; then
    echo "[ERROR] Docker is not installed. Please install Docker first."
    exit 1
fi

if ! sudo docker info &>/dev/null 2>&1; then
    echo "[WARN] Docker daemon not running. Attempting to start..."
    sudo dockerd &>/tmp/dockerd_setup.log &
    sleep 3
    if ! sudo docker info &>/dev/null 2>&1; then
        echo "[ERROR] Failed to start Docker daemon."
        exit 1
    fi
fi

# --- Step 4: Pull image if not present ---
if ! sudo docker image inspect "${DOCKER_IMAGE}" &>/dev/null; then
    echo "[PULL] Pulling Docker image (this may take a while)..."
    sudo docker pull "${DOCKER_IMAGE}"
fi

# --- Step 5: Extract simulator via tar pipe ---
echo "[EXTRACT] Extracting simulator from Docker image..."
sudo mkdir -p "${HOST_SIM_DIR}"

sudo docker run --rm "${DOCKER_IMAGE}" \
    bash -c "cd ${CONTAINER_CANN}/${ARCH_DIR} && tar cf - simulator/" \
    | sudo tar xf - -C "${ASCEND_HOME}/${ARCH_DIR}/"

echo "[OK] Simulator extracted."

# --- Step 6: Extract base libraries if missing ---
REQUIRED_LIBS=(libplatform.so libmmpa.so libc_sec.so libascend_watchdog.so libunified_dlog.so)
MISSING=0
for lib in "${REQUIRED_LIBS[@]}"; do
    if [ ! -f "${HOST_LIB_DIR}/${lib}" ]; then
        MISSING=1
        break
    fi
done

if [ "${MISSING}" -eq 1 ]; then
    echo "[EXTRACT] Extracting missing base libraries..."
    LIB_TAR_ARGS=""
    for lib in "${REQUIRED_LIBS[@]}"; do
        LIB_TAR_ARGS="${LIB_TAR_ARGS} lib64/${lib}"
    done
    LIB_TAR_ARGS="${LIB_TAR_ARGS} lib64/libascend_protobuf.so.3.13.0.0"

    sudo docker run --rm "${DOCKER_IMAGE}" \
        bash -c "cd ${CONTAINER_CANN}/${ARCH_DIR} && tar cf - ${LIB_TAR_ARGS} 2>/dev/null" \
        | sudo tar xf - -C "${ASCEND_HOME}/${ARCH_DIR}/"

    if [ -f "${HOST_LIB_DIR}/libascend_protobuf.so.3.13.0.0" ] && \
       [ ! -e "${HOST_LIB_DIR}/libascend_protobuf.so" ]; then
        sudo ln -sf libascend_protobuf.so.3.13.0.0 "${HOST_LIB_DIR}/libascend_protobuf.so"
    fi
    echo "[OK] Base libraries extracted."
else
    echo "[OK] Base libraries already present."
fi

# --- Step 7: Create Ascend950PR_9599 symlink for TTK ---
if [ ! -e "${HOST_SIM_DIR}/Ascend950PR_9599" ]; then
    echo "[LINK] Creating Ascend950PR_9599 -> dav_3510 symlink..."
    sudo ln -sf dav_3510 "${HOST_SIM_DIR}/Ascend950PR_9599"
fi

# --- Step 8: Fix permissions ---
echo "[PERM] Fixing file permissions..."
sudo chmod -R a+rX "${HOST_SIM_DIR}/"

# --- Step 9: Verify ---
echo ""
echo "=== Verification ==="
FAIL=0

check_file() {
    if [ -f "$1" ]; then
        echo "[OK]   $1"
    else
        echo "[FAIL] $1"
        FAIL=1
    fi
}

check_file "${HOST_SIM_DIR}/dav_3510/camodel/libruntime_camodel.so"
check_file "${HOST_SIM_DIR}/dav_3510/camodel/libpem_davinci.so"
check_file "${HOST_SIM_DIR}/dav_3510/camodel/libnpu_drv_camodel.so"
check_file "${HOST_SIM_DIR}/dav_3510/lib/libruntime_camodel.so"

if [ -L "${HOST_SIM_DIR}/Ascend950PR_9599" ]; then
    echo "[OK]   Ascend950PR_9599 -> $(readlink "${HOST_SIM_DIR}/Ascend950PR_9599")"
else
    echo "[FAIL] Ascend950PR_9599 symlink missing"
    FAIL=1
fi

echo ""
echo "--- Library dependency check ---"
NOT_FOUND=$(LD_LIBRARY_PATH="${HOST_LIB_DIR}:${HOST_SIM_DIR}/dav_3510/camodel" \
    ldd "${HOST_SIM_DIR}/dav_3510/camodel/libruntime_camodel.so" 2>&1 | grep "not found" || true)

if [ -z "${NOT_FOUND}" ]; then
    echo "[OK] All shared library dependencies resolved."
else
    echo "[WARN] Unresolved dependencies:"
    echo "${NOT_FOUND}"
    FAIL=1
fi

echo ""
if [ "${FAIL}" -eq 0 ]; then
    echo "=== Setup completed successfully ==="
    echo ""
    echo "Usage:"
    echo "  cd {workspace_root}/opstest/tbetoolkits"
    echo "  TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh <csv> --1982model --model-download=false -s"
else
    echo "=== Setup completed with warnings ==="
    echo "Some checks failed. Please review the output above."
    exit 1
fi
