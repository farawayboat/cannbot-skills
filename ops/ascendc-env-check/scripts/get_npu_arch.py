#!/usr/bin/env python3
"""Query the NPU architecture (dav-*) of the current environment via libascend_hal.so.

Usage:
    python3 get_npu_arch.py          # prints e.g. "dav-3510"
    python3 get_npu_arch.py --raw    # prints raw NpuArch number e.g. "3510"

Requires:
    - Ascend driver installed (libascend_hal.so)
    - CANN toolkit installed (for platform_config/*.ini)
"""

import ctypes
import os
import platform
import sys

MAX_CHIP_NAME = 32


class HalChipInfo(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_char * MAX_CHIP_NAME),
        ("name", ctypes.c_char * MAX_CHIP_NAME),
        ("version", ctypes.c_char * MAX_CHIP_NAME),
    ]


def get_cann_home():
    """Locate CANN installation directory."""
    for var in (
        "ASCEND_TOOLKIT_HOME",
        "ASCEND_HOME_PATH",
        "ASCEND_HOME",
        "ASCEND_CANN_HOME",
    ):
        path = os.environ.get(var, "")
        if path and os.path.isdir(path):
            return path
    raise RuntimeError(
        "Cannot locate CANN installation. Set one of: "
        "ASCEND_TOOLKIT_HOME, ASCEND_HOME_PATH, ASCEND_HOME, ASCEND_CANN_HOME"
    )


def get_arch_dir():
    arch = platform.machine()
    return f"{arch}-linux"


def load_hal(cann_home):
    """Load libascend_hal.so from driver or CANN paths."""
    arch_dir = get_arch_dir()
    lib_candidates = [
        "/usr/local/Ascend/driver/lib64/driver/libascend_hal.so",
        os.path.join(cann_home, arch_dir, "devlib", "libascend_hal.so"),
        "libascend_hal.so",
    ]
    for lib_path in lib_candidates:
        try:
            return ctypes.cdll.LoadLibrary(lib_path)
        except OSError:
            continue
    raise RuntimeError(
        "Cannot load libascend_hal.so. Is the Ascend driver installed?"
    )


def get_chip_name(hal):
    """Query chip type+name via halGetChipInfo to build SocVersion string."""
    info = HalChipInfo()
    ret = hal.halGetChipInfo(0, ctypes.byref(info))
    if ret != 0:
        raise RuntimeError(f"halGetChipInfo failed with error code {ret}")
    chip_type = info.type.decode().strip()
    chip_name = info.name.decode().strip()
    return chip_type + chip_name


def read_npu_arch(cann_home, soc_version):
    """Read NpuArch from the platform_config .ini file."""
    config_dir = os.path.join(
        cann_home, get_arch_dir(), "data", "platform_config"
    )
    if not os.path.isdir(config_dir):
        raise RuntimeError(f"Platform config directory not found: {config_dir}")

    ini_path = os.path.join(config_dir, f"{soc_version}.ini")
    if not os.path.isfile(ini_path):
        raise RuntimeError(
            f"Platform config not found for SoC {soc_version} at {ini_path}"
        )

    fields = {}
    with open(ini_path, "r") as f:
        in_version_section = False
        for line in f:
            line = line.strip()
            if line == "[version]":
                in_version_section = True
                continue
            if in_version_section and line.startswith("["):
                break
            if in_version_section and "=" in line:
                key, val = line.split("=", 1)
                fields[key] = val

    npu_arch = fields.get("NpuArch", "")
    if not npu_arch:
        raise RuntimeError(f"NpuArch not found in {ini_path}")
    return npu_arch


def main():
    raw_mode = "--raw" in sys.argv

    try:
        cann_home = get_cann_home()
        hal = load_hal(cann_home)
        soc_version = get_chip_name(hal)
        npu_arch = read_npu_arch(cann_home, soc_version)

        if raw_mode:
            print(npu_arch)
        else:
            print(f"dav-{npu_arch}")
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
