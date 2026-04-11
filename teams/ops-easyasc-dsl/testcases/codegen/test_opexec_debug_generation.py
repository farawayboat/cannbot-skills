from pathlib import Path

import torch
import pytest

from easyasc.a5 import *


@kernel()
def _debug_workspace_kernel(inp: GMTensor, out: GMTensor, m: Var):
    return out


@kernel()
def _debug_split_workspace_kernel(inp: GMTensor, out: GMTensor, m: Var):
    split_workspace(DT.half, [m, 16], name="debug_ws")
    return out


@kernel()
def _standard_generation_kernel(inp: GMTensor, out: GMTensor, m: Var):
    return out


def test_opexec_generation_scripts_use_easyasc_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ASCEND_HOME_PATH", "/fake/ascend")
    inp = torch.randn(1, 1).float()
    out = torch.zeros(1, 1).float()
    out_dir = "gen_out"

    result = OpExec(
        _standard_generation_kernel,
        out_dir=out_dir,
        gen_only=True,
        custom_op_path="./custom_opp_root",
    )(inp, out, 1)

    assert isinstance(result, GMTensor)

    b_sh_text = (tmp_path / "b.sh").read_text(encoding="utf-8")
    r_sh_text = (tmp_path / "r.sh").read_text(encoding="utf-8")

    assert b_sh_text.startswith("#!/bin/bash\nset -euo pipefail\n")
    assert r_sh_text.startswith("#!/bin/bash\nset -euo pipefail\n")
    assert 'EASYASC_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"' in b_sh_text
    assert 'EASYASC_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"' in r_sh_text
    assert ': "${ASCEND_HOME_PATH:=/usr/local/Ascend/cann}"' in b_sh_text
    assert ': "${ASCEND_CUSTOM_OPP_PATH:=}"' in r_sh_text
    assert 'cd "${EASYASC_ROOT}/gen_out"' in b_sh_text
    assert '--install-path="${EASYASC_ROOT}/custom_opp_root"' in b_sh_text
    assert 'cd "${EASYASC_ROOT}/gen_out_aclnn_test"' in b_sh_text

    assert 'CUSTOMIZE_BIN="${EASYASC_ROOT}/custom_opp_root/vendors/customize/bin"' in r_sh_text
    assert 'source "${CUSTOMIZE_BIN}/setenv.bash"' in r_sh_text
    assert 'source "${CUSTOMIZE_BIN}/set_env.bash"' in r_sh_text
    assert 'cd "${EASYASC_ROOT}/gen_out_aclnn_test"' in r_sh_text
    assert "./test_aclnnop" in r_sh_text


def test_opexec_debug_generates_debug_workspace(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    inp = torch.randn(1, 1).float()
    out = torch.zeros(1, 1).float()
    out_dir = "debug_out"

    result = OpExec(
        _debug_workspace_kernel,
        out_dir=out_dir,
        gen_only=True,
        debug=True,
    )(inp, out, 1)

    debug_dir = tmp_path / out_dir / "debug_workspace"
    assert isinstance(result, GMTensor)
    assert debug_dir.is_dir()

    for filename in (
        "CMakeLists.txt",
        "build.sh",
        "run.sh",
        "data_utils.h",
        "testmacros.h",
        "tensorutils.h",
    ):
        assert (debug_dir / filename).is_file()
    assert (debug_dir / "cmake" / "npu_lib.cmake").is_file()

    cmake_text = (debug_dir / "CMakeLists.txt").read_text(encoding="utf-8")
    assert f"${{CMAKE_CURRENT_SOURCE_DIR}}/{_debug_workspace_kernel.name}.cpp" in cmake_text
    assert "${CMAKE_CURRENT_SOURCE_DIR}/main.cpp" in cmake_text

    kernel_cpp_text = (debug_dir / f"{_debug_workspace_kernel.name}.cpp").read_text(encoding="utf-8")
    assert (
        f'extern "C" __global__ __aicore__ void {_debug_workspace_kernel.name}'
        "(GM_ADDR inp, GM_ADDR out, GM_ADDR workspace, int m)"
    ) in kernel_cpp_text
    assert "GM_ADDR tiling" not in kernel_cpp_text
    assert "GET_TILING_DATA(" not in kernel_cpp_text
    assert "tiling_data." not in kernel_cpp_text

    main_text = (debug_dir / "main.cpp").read_text(encoding="utf-8")
    assert '#include "testmacros.h"' in main_text
    assert f'#include "aclrtlaunch_{_debug_workspace_kernel.name}.h"' in main_text
    assert f"RUN_KERNEL({_debug_workspace_kernel.name}," in main_text
    assert "DEFINE_VARIABLE(workspace, 16 * 1024 * 1024);" in main_text
    assert "SPEED_TEST(" not in main_text

    b_sh_text = (tmp_path / "b.sh").read_text(encoding="utf-8")
    r_sh_text = (tmp_path / "r.sh").read_text(encoding="utf-8")
    assert b_sh_text == "#!/bin/bash\nset -euo pipefail\nbash debug_out/debug_workspace/build.sh -r npu -v Ascend950\n"
    assert r_sh_text == "#!/bin/bash\nset -euo pipefail\nbash debug_out/debug_workspace/run.sh -r npu -v Ascend950\n"

    kernel_name = _debug_workspace_kernel.name
    for filename in (
        "main.cpp",
        f"{kernel_name}.cpp",
        f"{kernel_name}_cube.h",
        f"{kernel_name}_vec.h",
    ):
        assert (debug_dir / filename).is_file()

    assert (debug_dir / "input").is_dir()
    assert (debug_dir / "output").is_dir()
    assert (debug_dir / "input" / "input_inp.bin").is_file()

    legacy_input_dir = tmp_path / f"{out_dir}_aclnn_test" / "input"
    assert not legacy_input_dir.exists()


def test_opexec_debug_profile_includes_speed_test(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    inp = torch.randn(1, 1).float()
    out = torch.zeros(1, 1).float()

    OpExec(
        _debug_workspace_kernel,
        out_dir="debug_out",
        gen_only=True,
        debug=True,
        profile=True,
    )(inp, out, 1)

    main_text = (tmp_path / "debug_out" / "debug_workspace" / "main.cpp").read_text(encoding="utf-8")
    assert f"SPEED_TEST({_debug_workspace_kernel.name}," in main_text


def test_debug_workspace_uses_dtype_sized_allocation(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    inp = torch.randn(3, 16).half()
    out = torch.zeros(3, 16).half()

    OpExec(
        _debug_split_workspace_kernel,
        out_dir="debug_out",
        gen_only=True,
        debug=True,
    )(inp, out, 3)

    main_text = (tmp_path / "debug_out" / "debug_workspace" / "main.cpp").read_text(encoding="utf-8")
    assert "DEFINE_VARIABLE(workspace, m*16*sizeof(uint16_t));" in main_text


def test_debug_chipset_rejects_unsupported_device_type() -> None:
    with pytest.raises(ValueError, match="Unsupported device_type for debug scripts"):
        _debug_workspace_kernel._resolve_debug_chipset("foo")
