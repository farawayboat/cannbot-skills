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


def _lane_count(dtype: DataTypeValue) -> int:
    return 256 // int(_DummyVec._dtype_size(dtype))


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


def _require_dtype_supported(dtype: DataTypeValue) -> None:
    try:
        _DummyVec._to_torch_dtype(dtype)
    except ValueError as exc:
        pytest.skip(str(exc))


def _mask_mode_bits(mode: str, lanes: int) -> torch.Tensor:
    out = torch.zeros((lanes,), dtype=torch.bool)
    if mode == "ALL":
        out.fill_(True)
        return out
    if mode == "ALLF":
        return out
    if mode.startswith("VL") and mode[2:].isdigit():
        count = min(max(int(mode[2:]), 0), lanes)
        if count > 0:
            out[:count] = True
        return out
    if mode == "H":
        out[: lanes // 2] = True
        return out
    if mode == "Q":
        out[: lanes // 4] = True
        return out
    if mode == "M3":
        out[::3] = True
        return out
    if mode == "M4":
        out[::4] = True
        return out
    raise ValueError(f"Unsupported mask mode in test: {mode}")


def _run_micro_datacopygather(
    dst_dtype: DataTypeValue,
    index_dtype: DataTypeValue,
    src_row: torch.Tensor,
    index_row: torch.Tensor,
    mask_mode=MaskType.ALL,
) -> torch.Tensor:
    with _GlobalContextGuard():
        vec = _DummyVec()
        runtime = VecMicroRuntime(vec)
        runtime.reset()

        src = Tensor(dst_dtype, [1, int(src_row.numel())], Position.UB, name="src")
        dst = Reg(dst_dtype, name="dst")
        index = Reg(index_dtype, name="index")
        mask = MaskReg(dst_dtype, init_mode=mask_mode, name="mask")

        vec.buffer_views[src.name] = src_row.view(1, -1).clone().contiguous()
        runtime.reg_values[index.name] = index_row.view(-1).clone().contiguous()

        inst = Instruction(
            "micro_datacopygather",
            dst=dst,
            src=src,
            index=index,
            mask=mask,
        )
        handled = runtime.handle_inst(inst)
        if not handled:
            raise AssertionError("micro_datacopygather instruction was not handled")
        out = runtime.reg_values.get(dst.name)
        if out is None:
            raise AssertionError("micro_datacopygather did not produce destination register value")
        return out.clone()


def _run_micro_datacopyscatter(
    dst_dtype: DataTypeValue,
    index_dtype: DataTypeValue,
    dst_base: torch.Tensor,
    src_row: torch.Tensor,
    index_row: torch.Tensor,
    mask_mode=MaskType.ALL,
) -> torch.Tensor:
    with _GlobalContextGuard():
        vec = _DummyVec()
        runtime = VecMicroRuntime(vec)
        runtime.reset()

        dst = Tensor(dst_dtype, [1, int(dst_base.numel())], Position.UB, name="dst")
        src = Reg(dst_dtype, name="src")
        index = Reg(index_dtype, name="index")
        mask = MaskReg(dst_dtype, init_mode=mask_mode, name="mask")

        vec.buffer_views[dst.name] = dst_base.view(1, -1).clone().contiguous()
        runtime.reg_values[src.name] = src_row.view(-1).clone().contiguous()
        runtime.reg_values[index.name] = index_row.view(-1).clone().contiguous()

        inst = Instruction(
            "micro_datacopyscatter",
            dst=dst,
            src=src,
            index=index,
            mask=mask,
        )
        handled = runtime.handle_inst(inst)
        if not handled:
            raise AssertionError("micro_datacopyscatter instruction was not handled")
        out = vec.buffer_views.get(dst.name)
        if not isinstance(out, torch.Tensor):
            raise AssertionError("micro_datacopyscatter did not produce destination tensor value")
        return out.view(-1).clone()


def _run_micro_gather(
    dtype: DataTypeValue,
    index_dtype: DataTypeValue,
    src_row: torch.Tensor,
    index_row: torch.Tensor,
    alias_dst_src: bool = False,
) -> torch.Tensor:
    with _GlobalContextGuard():
        vec = _DummyVec()
        runtime = VecMicroRuntime(vec)
        runtime.reset()

        src = Reg(dtype, name="src")
        if alias_dst_src:
            dst = src
        else:
            dst = Reg(dtype, name="dst")
        index = Reg(index_dtype, name="index")

        runtime.reg_values[src.name] = src_row.view(-1).clone().contiguous()
        runtime.reg_values[index.name] = index_row.view(-1).clone().contiguous()

        inst = Instruction(
            "micro_gather",
            dst=dst,
            src=src,
            index=index,
        )
        handled = runtime.handle_inst(inst)
        if not handled:
            raise AssertionError("micro_gather instruction was not handled")
        out = runtime.reg_values.get(dst.name)
        if out is None:
            raise AssertionError("micro_gather did not produce destination register value")
        return out.clone()


def _run_micro_gathermask(
    dtype: DataTypeValue,
    src_row: torch.Tensor,
    mask_mode=MaskType.ALL,
    alias_dst_src: bool = False,
) -> torch.Tensor:
    with _GlobalContextGuard():
        vec = _DummyVec()
        runtime = VecMicroRuntime(vec)
        runtime.reset()

        src = Reg(dtype, name="src")
        if alias_dst_src:
            dst = src
        else:
            dst = Reg(dtype, name="dst")
        mask = MaskReg(dtype, init_mode=mask_mode, name="mask")

        runtime.reg_values[src.name] = src_row.view(-1).clone().contiguous()

        inst = Instruction(
            "micro_gathermask",
            dst=dst,
            src=src,
            mask=mask,
        )
        handled = runtime.handle_inst(inst)
        if not handled:
            raise AssertionError("micro_gathermask instruction was not handled")
        out = runtime.reg_values.get(dst.name)
        if out is None:
            raise AssertionError("micro_gathermask did not produce destination register value")
        return out.clone()


def test_micro_datacopygather_basic() -> None:
    _require_dtype_supported(DT.uint16)
    lanes = _lane_count(DT.half)
    src_numel = 512

    src_row = torch.arange(src_numel, dtype=torch.float16)
    index_base = (torch.arange(lanes, dtype=torch.int64) * 3) % src_numel
    index_row = index_base.to(dtype=_DummyVec._to_torch_dtype(DT.uint16))

    actual = _run_micro_datacopygather(DT.half, DT.uint16, src_row, index_row)
    expected = src_row[index_base].to(torch.float16)
    _assert_equal(actual, expected, "micro_datacopygather basic")


def test_micro_datacopygather_mask_is_elementwise() -> None:
    _require_dtype_supported(DT.uint16)
    lanes = _lane_count(DT.half)
    src_numel = 64

    src_row = (torch.arange(src_numel, dtype=torch.float32) * 0.5).to(torch.float16)
    index_base = torch.full((lanes,), 7, dtype=torch.int64)
    index_row = index_base.to(dtype=_DummyVec._to_torch_dtype(DT.uint16))

    actual = _run_micro_datacopygather(
        DT.half,
        DT.uint16,
        src_row,
        index_row,
        mask_mode=MaskType.LOWEST1,
    )
    expected = torch.zeros((lanes,), dtype=torch.float16)
    expected[0] = src_row[7]
    _assert_equal(actual, expected, "micro_datacopygather mask elementwise")


def test_micro_datacopygather_index_out_of_range_raises() -> None:
    _require_dtype_supported(DT.uint16)
    lanes = _lane_count(DT.half)
    src_numel = 32

    src_row = torch.arange(src_numel, dtype=torch.float16)
    index_base = torch.zeros((lanes,), dtype=torch.int64)
    index_base[0] = src_numel
    index_row = index_base.to(dtype=_DummyVec._to_torch_dtype(DT.uint16))

    with pytest.raises(ValueError, match="index out of range"):
        _run_micro_datacopygather(
            DT.half,
            DT.uint16,
            src_row,
            index_row,
            mask_mode=MaskType.LOWEST1,
        )


def test_micro_datacopygather_index_lane_mismatch_raises() -> None:
    dst_lanes = _lane_count(DT.half)
    index_lanes = _lane_count(DT.int)
    assert dst_lanes != index_lanes

    src_row = torch.arange(64, dtype=torch.float16)
    index_row = torch.arange(index_lanes, dtype=torch.int32)

    with pytest.raises(ValueError, match="index lane count mismatch"):
        _run_micro_datacopygather(DT.half, DT.int, src_row, index_row)


def test_micro_datacopygather_non_integer_index_raises() -> None:
    lanes = _lane_count(DT.half)
    src_row = torch.arange(64, dtype=torch.float16)
    index_row = torch.arange(lanes, dtype=torch.float16)

    with pytest.raises(TypeError, match="must have integer dtype"):
        _run_micro_datacopygather(DT.half, DT.half, src_row, index_row)


def test_micro_datacopyscatter_basic() -> None:
    _require_dtype_supported(DT.uint16)
    lanes = _lane_count(DT.half)
    dst_len = lanes + 17

    dst_base = (torch.arange(dst_len, dtype=torch.float32) * 0.25).to(torch.float16)
    src_row = (torch.arange(lanes, dtype=torch.float32) + 5.0).to(torch.float16)
    index_base = torch.arange(lanes, dtype=torch.int64)
    index_row = index_base.to(dtype=_DummyVec._to_torch_dtype(DT.uint16))

    actual = _run_micro_datacopyscatter(DT.half, DT.uint16, dst_base, src_row, index_row)
    expected = dst_base.clone()
    expected[index_base] = src_row
    _assert_equal(actual, expected, "micro_datacopyscatter basic")


def test_micro_datacopyscatter_mask_is_elementwise() -> None:
    _require_dtype_supported(DT.uint16)
    lanes = _lane_count(DT.half)

    dst_base = torch.full((64,), -2.0, dtype=torch.float16)
    src_row = (torch.arange(lanes, dtype=torch.float32) + 9.0).to(torch.float16)
    index_base = torch.full((lanes,), 7, dtype=torch.int64)
    index_row = index_base.to(dtype=_DummyVec._to_torch_dtype(DT.uint16))

    actual = _run_micro_datacopyscatter(
        DT.half,
        DT.uint16,
        dst_base,
        src_row,
        index_row,
        mask_mode=MaskType.LOWEST1,
    )
    expected = dst_base.clone()
    expected[7] = src_row[0]
    _assert_equal(actual, expected, "micro_datacopyscatter mask elementwise")


def test_micro_datacopyscatter_duplicate_indices_last_lane_wins() -> None:
    _require_dtype_supported(DT.uint16)
    lanes = _lane_count(DT.half)

    dst_base = torch.zeros((16,), dtype=torch.float16)
    src_row = torch.zeros((lanes,), dtype=torch.float16)
    src_row[:4] = torch.tensor([1.0, 2.0, 3.0, 4.0], dtype=torch.float16)
    index_base = torch.zeros((lanes,), dtype=torch.int64)
    index_base[:4] = 3
    index_row = index_base.to(dtype=_DummyVec._to_torch_dtype(DT.uint16))

    actual = _run_micro_datacopyscatter(
        DT.half,
        DT.uint16,
        dst_base,
        src_row,
        index_row,
        mask_mode=MaskType.LOWEST4,
    )
    expected = dst_base.clone()
    expected[3] = 4.0
    _assert_equal(actual, expected, "micro_datacopyscatter duplicate indices")


def test_micro_datacopyscatter_index_out_of_range_raises() -> None:
    _require_dtype_supported(DT.uint16)
    lanes = _lane_count(DT.half)
    dst_len = 32

    dst_base = torch.zeros((dst_len,), dtype=torch.float16)
    src_row = torch.arange(lanes, dtype=torch.float16)
    index_base = torch.zeros((lanes,), dtype=torch.int64)
    index_base[0] = dst_len
    index_row = index_base.to(dtype=_DummyVec._to_torch_dtype(DT.uint16))

    with pytest.raises(ValueError, match="index out of range"):
        _run_micro_datacopyscatter(
            DT.half,
            DT.uint16,
            dst_base,
            src_row,
            index_row,
            mask_mode=MaskType.LOWEST1,
        )


def test_micro_datacopyscatter_index_lane_mismatch_raises() -> None:
    src_lanes = _lane_count(DT.half)
    index_lanes = _lane_count(DT.int)
    assert src_lanes != index_lanes

    dst_base = torch.zeros((64,), dtype=torch.float16)
    src_row = torch.arange(src_lanes, dtype=torch.float16)
    index_row = torch.arange(index_lanes, dtype=torch.int32)

    with pytest.raises(ValueError, match="index lane count mismatch"):
        _run_micro_datacopyscatter(DT.half, DT.int, dst_base, src_row, index_row)


def test_micro_datacopyscatter_non_integer_index_raises() -> None:
    lanes = _lane_count(DT.half)
    dst_base = torch.zeros((64,), dtype=torch.float16)
    src_row = torch.arange(lanes, dtype=torch.float16)
    index_row = torch.arange(lanes, dtype=torch.float16)

    with pytest.raises(TypeError, match="must have integer dtype"):
        _run_micro_datacopyscatter(DT.half, DT.half, dst_base, src_row, index_row)


def test_micro_gather_basic() -> None:
    _require_dtype_supported(DT.uint16)
    lanes = _lane_count(DT.half)

    src_row = (torch.arange(lanes, dtype=torch.float32) * 0.25 + 1.0).to(torch.float16)
    index_base = torch.arange(lanes - 1, -1, -1, dtype=torch.int64)
    index_row = index_base.to(dtype=_DummyVec._to_torch_dtype(DT.uint16))

    actual = _run_micro_gather(DT.half, DT.uint16, src_row, index_row)
    expected = src_row[index_base]
    _assert_equal(actual, expected, "micro_gather basic")


def test_micro_gather_duplicate_indices() -> None:
    _require_dtype_supported(DT.uint16)
    lanes = _lane_count(DT.half)

    src_row = (torch.arange(lanes, dtype=torch.float32) + 3.0).to(torch.float16)
    index_base = torch.full((lanes,), 11, dtype=torch.int64)
    index_row = index_base.to(dtype=_DummyVec._to_torch_dtype(DT.uint16))

    actual = _run_micro_gather(DT.half, DT.uint16, src_row, index_row)
    expected = torch.full((lanes,), src_row[11].item(), dtype=torch.float16)
    _assert_equal(actual, expected, "micro_gather duplicate indices")


def test_micro_gather_alias_dst_src_snapshot_semantics() -> None:
    _require_dtype_supported(DT.uint16)
    lanes = _lane_count(DT.half)

    src_row = torch.arange(lanes, dtype=torch.float16)
    index_base = torch.empty((lanes,), dtype=torch.int64)
    index_base[:-1] = torch.arange(1, lanes, dtype=torch.int64)
    index_base[-1] = 0
    index_row = index_base.to(dtype=_DummyVec._to_torch_dtype(DT.uint16))

    actual = _run_micro_gather(DT.half, DT.uint16, src_row, index_row, alias_dst_src=True)
    expected = src_row[index_base]
    _assert_equal(actual, expected, "micro_gather alias")


def test_micro_gather_index_out_of_range_raises() -> None:
    _require_dtype_supported(DT.uint16)
    lanes = _lane_count(DT.half)

    src_row = torch.arange(lanes, dtype=torch.float16)
    index_base = torch.zeros((lanes,), dtype=torch.int64)
    index_base[0] = lanes
    index_row = index_base.to(dtype=_DummyVec._to_torch_dtype(DT.uint16))

    with pytest.raises(ValueError, match="index out of range"):
        _run_micro_gather(DT.half, DT.uint16, src_row, index_row)


def test_micro_gather_index_lane_mismatch_raises() -> None:
    src_lanes = _lane_count(DT.half)
    index_lanes = _lane_count(DT.int)
    assert src_lanes != index_lanes

    src_row = torch.arange(src_lanes, dtype=torch.float16)
    index_row = torch.arange(index_lanes, dtype=torch.int32)

    with pytest.raises(ValueError, match="lane count mismatch"):
        _run_micro_gather(DT.half, DT.int, src_row, index_row)


def test_micro_gather_non_integer_index_raises() -> None:
    lanes = _lane_count(DT.half)
    src_row = torch.arange(lanes, dtype=torch.float16)
    index_row = torch.arange(lanes, dtype=torch.float16)

    with pytest.raises(TypeError, match="must have integer dtype"):
        _run_micro_gather(DT.half, DT.half, src_row, index_row)


def test_micro_gather_dtype_mismatch_raises() -> None:
    with _GlobalContextGuard():
        vec = _DummyVec()
        runtime = VecMicroRuntime(vec)
        runtime.reset()

        dst = Reg(DT.int16, name="dst")
        src = Reg(DT.half, name="src")
        index = Reg(DT.int16, name="index")

        runtime.reg_values[src.name] = torch.arange(_lane_count(DT.half), dtype=torch.float16)
        runtime.reg_values[index.name] = torch.zeros((_lane_count(DT.half),), dtype=torch.int16)

        with pytest.raises(TypeError, match="matching dst/src dtypes"):
            runtime.handle_inst(Instruction("micro_gather", dst=dst, src=src, index=index))


def test_micro_gathermask_basic_compaction() -> None:
    lanes = _lane_count(DT.half)
    src_row = (torch.arange(lanes, dtype=torch.float32) + 1.0).to(torch.float16)
    actual = _run_micro_gathermask(DT.half, src_row, mask_mode=MaskType.LOWEST4)
    expected = torch.zeros((lanes,), dtype=torch.float16)
    expected[:4] = src_row[:4]
    _assert_equal(actual, expected, "micro_gathermask basic")


def test_micro_gathermask_multi3_compaction() -> None:
    lanes = _lane_count(DT.half)
    src_row = (torch.arange(lanes, dtype=torch.float32) * 0.25).to(torch.float16)
    actual = _run_micro_gathermask(DT.half, src_row, mask_mode=MaskType.MULTI3)
    bits = _mask_mode_bits(str(MaskType.MULTI3), lanes)
    selected = src_row[bits]
    expected = torch.zeros((lanes,), dtype=torch.float16)
    expected[: int(selected.numel())] = selected
    _assert_equal(actual, expected, "micro_gathermask M3")


def test_micro_gathermask_all_and_none() -> None:
    lanes = _lane_count(DT.half)
    src_row = torch.arange(lanes, dtype=torch.float16)

    actual_all = _run_micro_gathermask(DT.half, src_row, mask_mode=MaskType.ALL)
    _assert_equal(actual_all, src_row, "micro_gathermask ALL")

    actual_none = _run_micro_gathermask(DT.half, src_row, mask_mode=MaskType.NONE)
    expected_none = torch.zeros((lanes,), dtype=torch.float16)
    _assert_equal(actual_none, expected_none, "micro_gathermask NONE")


def test_micro_gathermask_alias_dst_src_snapshot_semantics() -> None:
    lanes = _lane_count(DT.half)
    src_row = (torch.arange(lanes, dtype=torch.float32) + 7.0).to(torch.float16)
    actual = _run_micro_gathermask(
        DT.half,
        src_row,
        mask_mode=MaskType.MULTI4,
        alias_dst_src=True,
    )
    bits = _mask_mode_bits(str(MaskType.MULTI4), lanes)
    selected = src_row[bits]
    expected = torch.zeros((lanes,), dtype=torch.float16)
    expected[: int(selected.numel())] = selected
    _assert_equal(actual, expected, "micro_gathermask alias")


def test_micro_gathermask_dtype_mismatch_raises() -> None:
    with _GlobalContextGuard():
        vec = _DummyVec()
        runtime = VecMicroRuntime(vec)
        runtime.reset()

        dst = Reg(DT.int16, name="dst")
        src = Reg(DT.half, name="src")
        mask = MaskReg(DT.int16, init_mode=MaskType.ALL, name="mask")

        runtime.reg_values[src.name] = torch.arange(_lane_count(DT.half), dtype=torch.float16)

        with pytest.raises(TypeError, match="matching dst/src dtypes"):
            runtime.handle_inst(Instruction("micro_gathermask", dst=dst, src=src, mask=mask))
