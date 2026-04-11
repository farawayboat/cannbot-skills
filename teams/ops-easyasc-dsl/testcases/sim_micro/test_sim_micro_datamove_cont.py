from typing import Callable, List, Optional, Tuple

import pytest
import torch

from easyasc import globvars
from easyasc.a5 import DT, MaskType, Position
from easyasc.simulator.micro import VecMicroRuntime
from easyasc.utils.Tensor import Tensor
from easyasc.utils.datatype import DataTypeValue
from easyasc.utils.instruction import Instruction
from easyasc.utils.reg import MaskReg, Reg


class _GlobalContextGuard:
    def __enter__(self) -> None:
        self._saved_active_micro = globvars.active_micro
        self._saved_active_kernel = globvars.active_kernel
        globvars.active_micro = None
        globvars.active_kernel = None

    def __exit__(self, exc_type, exc, tb) -> None:
        globvars.active_micro = self._saved_active_micro
        globvars.active_kernel = self._saved_active_kernel


class _DummyVec:
    def __init__(self) -> None:
        self.buffer_views = {}
        self.var_values = {}

    @staticmethod
    def _dtype_size(dtype: DataTypeValue) -> int:
        try:
            return int(dtype.size)
        except Exception:
            if str(dtype) == "bfloat16_t":
                return 2
            raise

    @staticmethod
    def _to_torch_dtype(dtype: DataTypeValue) -> torch.dtype:
        name = str(dtype)
        mapping = {
            "half": torch.float16,
            "float": torch.float32,
            "int": torch.int32,
            "int8_t": torch.int8,
            "uint8_t": torch.uint8,
            "int16_t": torch.int16,
            "int64_t": torch.int64,
            "bfloat16_t": torch.bfloat16,
            "bfloat16": torch.bfloat16,
        }
        if hasattr(torch, "uint16"):
            mapping["uint16_t"] = torch.uint16  # type: ignore[attr-defined]
        if hasattr(torch, "uint32"):
            mapping["uint32_t"] = torch.uint32  # type: ignore[attr-defined]
        if hasattr(torch, "uint64"):
            mapping["uint64_t"] = torch.uint64  # type: ignore[attr-defined]
        if name not in mapping:
            raise ValueError(f"Unsupported dtype for test vec: {dtype}")
        return mapping[name]

    def _get_tensor_view(self, tensor: Tensor) -> torch.Tensor:
        view = self.buffer_views.get(tensor.name)
        if view is None:
            raise KeyError(f"Tensor view not found: {tensor.name}")
        return view

    def get_tensor_view(self, tensor: Tensor) -> torch.Tensor:
        return self._get_tensor_view(tensor)

    @staticmethod
    def dtype_size(dtype: DataTypeValue) -> int:
        return _DummyVec._dtype_size(dtype)

    @staticmethod
    def as_torch_dtype(dtype: DataTypeValue) -> torch.dtype:
        return _DummyVec._to_torch_dtype(dtype)


def _dtype_size(dtype: DataTypeValue) -> int:
    return int(_DummyVec._dtype_size(dtype))


def _lane_count(dtype: DataTypeValue) -> int:
    return 256 // _dtype_size(dtype)


def _c0(dtype: DataTypeValue) -> int:
    return 32 // _dtype_size(dtype)


def _make_source_row(dtype: DataTypeValue, length: int) -> torch.Tensor:
    if dtype == DT.int8:
        base = torch.arange(length, dtype=torch.int16)
        return ((base * 3) - 57).to(torch.int8)
    if dtype == DT.half:
        base = torch.arange(length, dtype=torch.float32)
        return ((base * 0.5) - 11.0).to(torch.float16)
    if dtype == DT.float:
        base = torch.arange(length, dtype=torch.float32)
        return (base * 1.25) - 23.0
    raise ValueError(f"Unsupported dtype in test: {dtype}")


def _assert_equal(actual: torch.Tensor, expected: torch.Tensor, label: str) -> None:
    if torch.equal(actual, expected):
        return
    mismatch = actual != expected
    if bool(mismatch.any().item()):
        idx = int(mismatch.nonzero(as_tuple=False)[0].item())
        raise AssertionError(
            f"{label} mismatch at lane {idx}: actual={actual[idx].item()} expected={expected[idx].item()}"
        )
    raise AssertionError(f"{label} mismatch without explicit mismatch index")


def _run_micro_ub2regcont(mode: str, dtype: DataTypeValue, src_row: torch.Tensor) -> torch.Tensor:
    with _GlobalContextGuard():
        vec = _DummyVec()
        runtime = VecMicroRuntime(vec)
        runtime.reset()

        src = Tensor(dtype, [1, int(src_row.numel())], Position.UB, name="src")
        dst = Reg(dtype, name="dst")
        vec.buffer_views[src.name] = src_row.view(1, -1).clone().contiguous()

        inst = Instruction("micro_ub2regcont", dst=dst, src=src, mode=mode)
        handled = runtime.handle_inst(inst)
        if not handled:
            raise AssertionError("micro_ub2regcont instruction was not handled")
        out = runtime.reg_values.get(dst.name)
        if out is None:
            raise AssertionError("micro_ub2regcont did not produce destination register value")
        return out.clone()


def _run_micro_reg2ubcont(
    mode: str,
    dtype: DataTypeValue,
    reg_row: torch.Tensor,
    dst_len: int,
    mask_mode=MaskType.ALL,
    dst_base: Optional[torch.Tensor] = None,
) -> torch.Tensor:
    with _GlobalContextGuard():
        vec = _DummyVec()
        runtime = VecMicroRuntime(vec)
        runtime.reset()

        src = Reg(dtype, name="src")
        dst = Tensor(dtype, [1, int(dst_len)], Position.UB, name="dst")
        mask = MaskReg(dtype, init_mode=mask_mode, name="mask")
        if dst_base is None:
            dst_row = torch.zeros((int(dst_len),), dtype=reg_row.dtype)
        else:
            if int(dst_base.numel()) != int(dst_len):
                raise ValueError(f"dst_base length must equal dst_len, got: {int(dst_base.numel())} vs {int(dst_len)}")
            dst_row = dst_base.view(-1)
        vec.buffer_views[dst.name] = dst_row.view(1, -1).clone().contiguous()
        runtime.reg_values[src.name] = reg_row.view(-1).clone().contiguous()

        inst = Instruction("micro_reg2ubcont", dst=dst, src=src, mask=mask, mode=mode)
        handled = runtime.handle_inst(inst)
        if not handled:
            raise AssertionError("micro_reg2ubcont instruction was not handled")
        out = vec.buffer_views.get(dst.name)
        if not isinstance(out, torch.Tensor):
            raise AssertionError("micro_reg2ubcont did not produce destination tensor value")
        return out.view(-1).clone()


def _expected_unpack(src_row: torch.Tensor, lanes: int, step: int) -> torch.Tensor:
    out = torch.zeros((lanes,), dtype=src_row.dtype)
    out[0::step] = src_row[: lanes // step]
    return out


def test_micro_ub2regcont_supported_modes() -> None:
    cases: List[
        Tuple[
            str,
            DataTypeValue,
            Callable[[int, int], int],
            Callable[[torch.Tensor, int, int], torch.Tensor],
        ]
    ] = [
        (
            "DIST_BRC_B8",
            DT.int8,
            lambda lanes, c0: 1,
            lambda src, lanes, c0: src[:1].repeat(lanes),
        ),
        (
            "DIST_BRC_B16",
            DT.half,
            lambda lanes, c0: 1,
            lambda src, lanes, c0: src[:1].repeat(lanes),
        ),
        (
            "DIST_BRC_B32",
            DT.float,
            lambda lanes, c0: 1,
            lambda src, lanes, c0: src[:1].repeat(lanes),
        ),
        (
            "DIST_DS_B8",
            DT.int8,
            lambda lanes, c0: lanes * 2,
            lambda src, lanes, c0: src[0 : lanes * 2 : 2],
        ),
        (
            "DIST_DS_B16",
            DT.half,
            lambda lanes, c0: lanes * 2,
            lambda src, lanes, c0: src[0 : lanes * 2 : 2],
        ),
        (
            "DIST_US_B8",
            DT.int8,
            lambda lanes, c0: lanes // 2,
            lambda src, lanes, c0: src[: lanes // 2].repeat_interleave(2),
        ),
        (
            "DIST_US_B16",
            DT.half,
            lambda lanes, c0: lanes // 2,
            lambda src, lanes, c0: src[: lanes // 2].repeat_interleave(2),
        ),
        (
            "DIST_UNPACK_B8",
            DT.int8,
            lambda lanes, c0: lanes // 2,
            lambda src, lanes, c0: _expected_unpack(src, lanes, 2),
        ),
        (
            "DIST_UNPACK_B16",
            DT.half,
            lambda lanes, c0: lanes // 2,
            lambda src, lanes, c0: _expected_unpack(src, lanes, 2),
        ),
        (
            "DIST_UNPACK_B32",
            DT.float,
            lambda lanes, c0: lanes // 2,
            lambda src, lanes, c0: _expected_unpack(src, lanes, 2),
        ),
        (
            "DIST_UNPACK4_B8",
            DT.int8,
            lambda lanes, c0: lanes // 4,
            lambda src, lanes, c0: _expected_unpack(src, lanes, 4),
        ),
        (
            "DIST_E2B_B16",
            DT.half,
            lambda lanes, c0: lanes // c0,
            lambda src, lanes, c0: src[: lanes // c0].repeat_interleave(c0),
        ),
        (
            "DIST_E2B_B32",
            DT.float,
            lambda lanes, c0: lanes // c0,
            lambda src, lanes, c0: src[: lanes // c0].repeat_interleave(c0),
        ),
    ]

    for mode, dtype, src_len_fn, expected_fn in cases:
        lanes = _lane_count(dtype)
        c0 = _c0(dtype)
        src_len = int(src_len_fn(lanes, c0))
        src_row = _make_source_row(dtype, src_len)
        actual = _run_micro_ub2regcont(mode, dtype, src_row)
        expected = expected_fn(src_row, lanes, c0)
        _assert_equal(actual, expected, mode)


def test_micro_ub2regcont_source_too_small_raises() -> None:
    dtype = DT.int8
    lanes = _lane_count(dtype)
    src_row = _make_source_row(dtype, lanes * 2 - 1)
    with pytest.raises(ValueError, match="source view too small"):
        _run_micro_ub2regcont("DIST_DS_B8", dtype, src_row)


def test_micro_ub2regcont_mode_dtype_mismatch_raises() -> None:
    dtype = DT.int8
    src_row = _make_source_row(dtype, 8)
    with pytest.raises(ValueError, match="mode/dtype mismatch"):
        _run_micro_ub2regcont("DIST_DS_B16", dtype, src_row)


def test_micro_ub2regcont_unknown_mode_raises() -> None:
    dtype = DT.half
    src_row = _make_source_row(dtype, 8)
    with pytest.raises(NotImplementedError, match="mode is not supported yet"):
        _run_micro_ub2regcont("DIST_NOT_EXIST", dtype, src_row)


def test_micro_reg2ubcont_supported_modes() -> None:
    cases: List[
        Tuple[
            str,
            DataTypeValue,
            Callable[[int], int],
            Callable[[torch.Tensor], torch.Tensor],
        ]
    ] = [
        ("DIST_NORM_B8", DT.int8, lambda lanes: lanes, lambda src: src.clone()),
        ("DIST_NORM_B16", DT.half, lambda lanes: lanes, lambda src: src.clone()),
        ("DIST_NORM_B32", DT.float, lambda lanes: lanes, lambda src: src.clone()),
        (
            "DIST_PACK_B16",
            DT.int8,
            lambda lanes: lanes // 2,
            lambda src: src[0::2].clone(),
        ),
        (
            "DIST_PACK_B32",
            DT.half,
            lambda lanes: lanes // 2,
            lambda src: src[0::2].clone(),
        ),
        (
            "DIST_PACK_B64",
            DT.float,
            lambda lanes: lanes // 2,
            lambda src: src[0::2].clone(),
        ),
        (
            "DIST_PACK4_B32",
            DT.int8,
            lambda lanes: lanes // 4,
            lambda src: src[0::4].clone(),
        ),
        (
            "DIST_FIRST_ELEMENT_B8",
            DT.int8,
            lambda lanes: 1,
            lambda src: src[:1].clone(),
        ),
        (
            "DIST_FIRST_ELEMENT_B16",
            DT.half,
            lambda lanes: 1,
            lambda src: src[:1].clone(),
        ),
        (
            "DIST_FIRST_ELEMENT_B32",
            DT.float,
            lambda lanes: 1,
            lambda src: src[:1].clone(),
        ),
    ]

    for mode, dtype, dst_len_fn, expected_fn in cases:
        lanes = _lane_count(dtype)
        src_row = _make_source_row(dtype, lanes)
        dst_len = int(dst_len_fn(lanes))
        actual = _run_micro_reg2ubcont(mode, dtype, src_row, dst_len)
        expected = expected_fn(src_row)
        _assert_equal(actual, expected, mode)


def test_micro_reg2ubcont_destination_too_small_raises() -> None:
    dtype = DT.half
    lanes = _lane_count(dtype)
    src_row = _make_source_row(dtype, lanes)
    with pytest.raises(ValueError, match="destination view too small"):
        _run_micro_reg2ubcont("DIST_NORM_B16", dtype, src_row, lanes - 1)


def test_micro_reg2ubcont_mode_dtype_mismatch_raises() -> None:
    dtype = DT.int8
    lanes = _lane_count(dtype)
    src_row = _make_source_row(dtype, lanes)
    with pytest.raises(ValueError, match="mode/dtype mismatch"):
        _run_micro_reg2ubcont("DIST_PACK_B32", dtype, src_row, lanes // 2)


def test_micro_reg2ubcont_unknown_mode_raises() -> None:
    dtype = DT.half
    lanes = _lane_count(dtype)
    src_row = _make_source_row(dtype, lanes)
    with pytest.raises(NotImplementedError, match="mode is not supported yet"):
        _run_micro_reg2ubcont("DIST_NOT_EXIST", dtype, src_row, lanes)


def test_micro_reg2ubcont_pack_mask_preserves_unselected_dst() -> None:
    dtype = DT.half
    lanes = _lane_count(dtype)
    src_row = _make_source_row(dtype, lanes)
    dst_len = lanes // 2
    dst_base = _make_source_row(dtype, dst_len) + 37.0
    actual = _run_micro_reg2ubcont(
        "DIST_PACK_B32",
        dtype,
        src_row,
        dst_len,
        mask_mode=MaskType.LOWEST1,
        dst_base=dst_base,
    )
    expected = dst_base.clone()
    # LOWEST1 expands to the full first C0 group, so packed writes cover the first C0/2 outputs.
    expected[: _c0(dtype) // 2] = src_row[: _c0(dtype) : 2]
    _assert_equal(actual, expected, "DIST_PACK_B32 mask")
