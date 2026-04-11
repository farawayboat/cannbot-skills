import contextlib
import os
from pathlib import Path

import pytest

from easyasc import globvars
from easyasc.a5 import *


@kernel()
def _host_blockdim_kernel(inp: GMTensor, out: GMTensor, m: Var):
    return out


@kernel()
def _host_tiling_int_kernel(inp: GMTensor, out: GMTensor, m: Var):
    return out


@kernel()
def _host_tiling_float_kernel(inp: GMTensor, out: GMTensor, scale: Var):
    return out


@contextlib.contextmanager
def _pushd(path: Path):
    prev = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(prev)


def _render_op_host(tmp_path: Path, device_type: str) -> str:
    saved_device_type = globvars.device_type
    globvars.device_type = device_type
    try:
        inp = GMTensor(DT.float, [1, 1])
        out = GMTensor(DT.float, [1, 1])
        m = Var(1)
        _host_blockdim_kernel(inp, out, m)
        with _pushd(tmp_path):
            _host_blockdim_kernel.generate_op_host()
            return (tmp_path / "_host_blockdim_kernel.cpp").read_text(encoding="utf-8")
    finally:
        globvars.device_type = saved_device_type


def _render_kernel_op_host(tmp_path: Path, kernel_obj, scalar: Var, device_type: str = "950") -> str:
    saved_device_type = globvars.device_type
    globvars.device_type = device_type
    try:
        inp = GMTensor(DT.float, [1, 1])
        out = GMTensor(DT.float, [1, 1])
        kernel_obj(inp, out, scalar)
        with _pushd(tmp_path):
            kernel_obj.generate_op_host()
            tiling_h = (tmp_path / f"{kernel_obj.name}_tiling.h").read_text(encoding="utf-8")
            cpp = (tmp_path / f"{kernel_obj.name}.cpp").read_text(encoding="utf-8")
            return tiling_h + "\n===CPP===\n" + cpp
    finally:
        globvars.device_type = saved_device_type


@pytest.mark.parametrize(
    "device_type, expected_block_dim",
    [
        ("950", 32),
        ("b4", 20),
        ("b3", 20),
        ("b2", 24),
        ("b1", 24),
    ],
)
def test_generate_op_host_uses_device_specific_block_dim(
    tmp_path: Path,
    device_type: str,
    expected_block_dim: int,
) -> None:
    cpp = _render_op_host(tmp_path, device_type)
    assert f"context->SetBlockDim({expected_block_dim});" in cpp
    assert "core_num/2" not in cpp


def test_generate_op_host_output_has_no_init_value_zero(tmp_path: Path) -> None:
    cpp = _render_op_host(tmp_path, "950")
    assert ".InitValue(0);" not in cpp


def test_generate_op_host_rejects_unsupported_device_type(tmp_path: Path) -> None:
    saved_device_type = globvars.device_type
    globvars.device_type = "910"
    try:
        inp = GMTensor(DT.float, [1, 1])
        out = GMTensor(DT.float, [1, 1])
        m = Var(1)
        _host_blockdim_kernel(inp, out, m)
        with _pushd(tmp_path):
            with pytest.raises(ValueError, match="Unsupported device_type for op_host block dim"):
                _host_blockdim_kernel.generate_op_host()
    finally:
        globvars.device_type = saved_device_type


def test_generate_op_host_uses_int32_t_tiling_for_int_var(tmp_path: Path) -> None:
    content = _render_kernel_op_host(tmp_path, _host_tiling_int_kernel, Var(1, DT.int))
    assert "TILING_DATA_FIELD_DEF(int32_t, m);" in content
    assert "SET_ATTR_TO_TILING(m, int32_t, 0);" in content
    assert 'this->Attr("m")' in content
    assert ".Int(0);" in content
    assert "uint32_t, m" not in content


def test_generate_op_host_uses_float_tiling_for_non_int_var(tmp_path: Path) -> None:
    content = _render_kernel_op_host(tmp_path, _host_tiling_float_kernel, Var(1.5, DT.float))
    assert "TILING_DATA_FIELD_DEF(float, scale);" in content
    assert "SET_ATTR_TO_TILING(scale, float, 0);" in content
    assert 'this->Attr("scale")' in content
    assert ".Float(0);" in content
    assert "uint32_t, scale" not in content
